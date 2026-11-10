"""End-to-end verification script against a live DrapeAI FastAPI server.

Creates a sample garment JPEG with synthetic GPS EXIF metadata, runs the full
auth -> consent -> scan (FAST <3s) -> EXIF verification -> DEEP SSE stream ->
outfit explanation -> data export -> delete account flow, and prints evidence.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import tempfile
import time
from fractions import Fraction
from pathlib import Path

import httpx
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[2]


def create_sample_garment_image_with_exif(out_path: Path | None = None) -> bytes:
    """Create a sample indigo handloom kurta garment image with synthetic GPS EXIF."""
    img = Image.new("RGB", (360, 520), (242, 238, 230))  # Neutral ivory background
    draw = ImageDraw.Draw(img)

    # Kurta torso & sleeves silhouette in indigo
    indigo = (36, 56, 108)
    gold_border = (196, 152, 68)
    draw.polygon([(110, 80), (250, 80), (290, 210), (255, 225), (240, 165), (240, 450), (120, 450), (120, 165), (105, 225), (70, 210)], fill=indigo)
    # Mandarin collar & placket
    draw.rectangle([168, 80, 192, 195], fill=(28, 42, 86), outline=gold_border, width=2)
    # Subtle woven slub & border lines
    for y in range(100, 445, 16):
        draw.line([(125, y), (235, y)], fill=(46, 68, 126), width=1)
    draw.rectangle([120, 434, 240, 446], fill=gold_border)

    exif = Image.Exif()
    exif[0x010F] = "DrapeAI-TestCam"
    exif[0x0110] = "Pixel-E2E"
    exif[0x8825] = {
        1: "N",
        2: (Fraction(22, 1), Fraction(34, 1), Fraction(21, 1)),
        3: "E",
        4: (Fraction(88, 1), Fraction(21, 1), Fraction(50, 1)),
    }

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92, exif=exif.tobytes())
    raw = buf.getvalue()
    if out_path is not None:
        out_path.write_bytes(raw)
    return raw


def run_verification(base_url: str, sample_save_path: Path | None = None) -> int:
    sample_bytes = create_sample_garment_image_with_exif(sample_save_path)
    with Image.open(io.BytesIO(sample_bytes)) as orig:
        assert 0x8825 in orig.getexif(), "Expected synthetic GPS EXIF on input sample"

    with httpx.Client(base_url=base_url, timeout=30.0) as client:
        # 1. Health check
        health = client.get("/v1/health")
        health.raise_for_status()
        print("1. Health:", json.dumps(health.json()))

        # 2. Dev JWT
        tok = client.post("/v1/auth/dev-token", json={"email": "e2e@drapeai.app", "display_name": "Ananya"})
        tok.raise_for_status()
        token = tok.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        print("2. Auth token issued for user_id:", tok.json()["user_id"])

        # 3. Record DPDP/GDPR consent
        consent = client.post(
            "/v1/users/me/consent",
            headers=headers,
            json={"essential_processing": True, "ml_training_opt_in": False, "analytics_opt_in": False},
        )
        consent.raise_for_status()
        print("3. Consent saved (ml_training_opt_in=False)")

        # 4. Upload scan (FAST pass)
        t0 = time.perf_counter()
        scan_resp = client.post(
            "/v1/scans",
            headers={**headers, "Idempotency-Key": "e2e-verify-001"},
            files={"primary_image": ("indigo_kurta.jpg", sample_bytes, "image/jpeg")},
            data={"occasion": "festive", "season": "summer", "weather": "warm 31C", "notes": "indigo khadi kurta"},
        )
        fast_wall_ms = round((time.perf_counter() - t0) * 1000, 1)
        scan_resp.raise_for_status()
        fast_data = scan_resp.json()
        scan_id = fast_data["scan_id"]
        print(f"4. FAST pass response in {fast_wall_ms} ms (server total_fast_response={fast_data['timings_ms']['total_fast_response']} ms):")
        print("   Fast Result:", json.dumps(fast_data["fast_result"], indent=2))
        assert fast_wall_ms < 3000, f"FAST pass exceeded 3s: {fast_wall_ms}ms"

        # 5. Verify EXIF & GPS stripped from private signed image URL
        signed_url = fast_data["image_urls"]["primary"]
        dl = client.get(signed_url)
        dl.raise_for_status()
        with Image.open(io.BytesIO(dl.content)) as stored_img:
            assert len(stored_img.getexif()) == 0, "EXIF was not stripped!"
        print("5. Private signed image verified: 0 EXIF/GPS tags remaining.")

        # 6. Receive DEEP pass completion via SSE
        completed = None
        with client.stream("GET", f"/v1/scans/{scan_id}/events", headers=headers) as sse:
            sse.raise_for_status()
            for line in sse.iter_lines():
                if line.startswith("data: "):
                    ev = json.loads(line[6:])
                    if ev["status"] == "completed":
                        completed = ev
                        break
                    if ev["status"] == "failed":
                        raise RuntimeError(f"DEEP scan failed: {ev.get('error_message')}")

        assert completed is not None, "Did not receive completed scan event"
        print("6. DEEP pass completed via SSE! Timings:", json.dumps(completed["timings_ms"]))
        print("   Fabric Estimate:", json.dumps(completed["deep_result"]["fabric"], indent=2))
        print("   Overall Quality:", completed["deep_result"]["quality"]["overall_score"], "/ 5.0",
              "(conf:", completed["deep_result"]["quality"]["confidence"], ")")
        print("   Top Outfit Recommendation:", json.dumps(completed["outfits"][0], indent=2))

        # 7. Phase 2: Save to wardrobe, generate outfits from owned items, feedback & builder
        garment1_id = completed["garment_id"]
        save1 = client.post("/v1/wardrobes/garments", headers=headers, json={"garment_id": garment1_id, "notes": "Indigo khadi kurta"})
        save1.raise_for_status()

        trousers_bytes = create_sample_garment_image_with_exif()
        scan2 = client.post(
            "/v1/scans",
            headers=headers,
            files={"primary_image": ("cream_trousers.jpg", trousers_bytes, "image/jpeg")},
            data={"occasion": "smart_casual", "season": "summer", "notes": "linen trousers", "save_to_wardrobe": "true"},
        )
        scan2.raise_for_status()
        scan2_id = scan2.json()["scan_id"]
        garment2_id = scan2.json()["garment_id"]

        for _ in range(40):
            s2 = client.get(f"/v1/scans/{scan2_id}", headers=headers)
            s2.raise_for_status()
            if s2.json()["status"] == "completed":
                break
            time.sleep(0.1)

        wardrobe_list = client.get("/v1/wardrobes/garments", headers=headers)
        wardrobe_list.raise_for_status()
        assert wardrobe_list.json()["total"] == 2

        own_outfits = client.post(
            "/v1/outfits/from-wardrobe",
            headers=headers,
            json={"anchor_garment_id": garment1_id, "occasion": "smart_casual", "season": "summer"},
        )
        own_outfits.raise_for_status()
        assert own_outfits.json()["total"] >= 1
        own_outfit_id = own_outfits.json()["items"][0]["id"]
        print("7. Outfits from owned wardrobe generated:", own_outfits.json()["items"][0]["title"])

        fb = client.post(f"/v1/outfits/{own_outfit_id}/feedback", headers=headers, json={"action": "wear"})
        fb.raise_for_status()

        built = client.post(
            "/v1/outfits/build",
            headers=headers,
            json={"garment_ids": [garment1_id, garment2_id], "title": "E2E Custom Kurta Look"},
        )
        built.raise_for_status()
        print("8. Custom Outfit Builder scored:", built.json()["score"], "-", built.json()["title"])

        # 9. Export & Delete Account cleanup
        exp = client.get("/v1/users/me/export", headers=headers)
        exp.raise_for_status()
        assert len(exp.json()["scans"]) == 2

        deleted = client.delete("/v1/users/me", headers=headers)
        deleted.raise_for_status()
        print("9. Account purge verified:", json.dumps(deleted.json()))

    print("\nALL END-TO-END CHECKS PASSED.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="", help="Existing server base URL (if omitted, starts ephemeral uvicorn).")
    parser.add_argument("--save-sample", default="", help="Optional path to save sample garment JPEG.")
    parser.add_argument("--embedder", choices=["stub", "hf", "auto"], default="stub")
    args = parser.parse_args()

    sample_path = Path(args.save_sample) if args.save_sample else None

    if args.url:
        return run_verification(args.url.rstrip("/"), sample_path)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        env = os.environ.copy()
        env.update(
            {
                "ENVIRONMENT": "development",
                "ALLOW_DEV_AUTH": "true",
                "AUTH_PROVIDER": "dev",
                "LLM_PROVIDER": "mock",
                "OCR_BACKEND": "stub",
                "EMBEDDER_BACKEND": args.embedder,
                "STORAGE_BACKEND": "local",
                "LOCAL_STORAGE_DIR": str(tmp / "storage"),
                "DATABASE_URL": f"sqlite+aiosqlite:///{(tmp / 'e2e.db').as_posix()}",
                "TASK_EXECUTION_MODE": "local_async",
                "LOG_LEVEL": "INFO",
            }
        )
        port = 8099
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(REPO_ROOT / "backend"),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            base_url = f"http://127.0.0.1:{port}"
            for _ in range(40):
                try:
                    if httpx.get(f"{base_url}/v1/health", timeout=1.0).status_code == 200:
                        break
                except Exception:
                    time.sleep(0.25)
            else:
                raise RuntimeError("Uvicorn failed to start within timeout")

            return run_verification(base_url, sample_path)
        finally:
            proc.terminate()
            try:
                out, _ = proc.communicate(timeout=5)
                print("\n--- Ephemeral Server Logs ---")
                print(out)
            except Exception:
                proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
