"""Image validation, decompression-bomb protection, and EXIF/GPS stripping."""

from __future__ import annotations

import io
from dataclasses import dataclass

from fastapi import status
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.exceptions import DrapeAIError
from app.core.security import sha256_bytes

# Cap decoded pixels (~40MP) to prevent decompression bomb DoS.
Image.MAX_IMAGE_PIXELS = 40_000_000

ALLOWED_PIL_FORMATS: dict[str, tuple[str, str]] = {
    "JPEG": ("image/jpeg", "jpg"),
    "PNG": ("image/png", "png"),
    "WEBP": ("image/webp", "webp"),
}


@dataclass(frozen=True)
class SanitizedImage:
    data: bytes
    mime_type: str
    extension: str
    sha256: str
    width: int
    height: int


def sanitize_and_strip_image(raw_bytes: bytes, max_bytes: int, field_name: str = "image") -> SanitizedImage:
    """Validate format/size and re-encode image without any EXIF, GPS, XMP, or IPTC metadata."""
    if not raw_bytes:
        raise DrapeAIError("EMPTY_IMAGE", f"Uploaded {field_name} is empty.", status.HTTP_400_BAD_REQUEST)
    if len(raw_bytes) > max_bytes:
        raise DrapeAIError(
            "IMAGE_TOO_LARGE",
            f"Uploaded {field_name} exceeds maximum allowed size of {max_bytes} bytes.",
            status.HTTP_413_CONTENT_TOO_LARGE,
        )

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt = (img.format or "").upper()
            if fmt not in ALLOWED_PIL_FORMATS:
                raise DrapeAIError(
                    "UNSUPPORTED_IMAGE_TYPE",
                    f"Unsupported {field_name} format '{fmt or 'unknown'}'. Allowed: JPEG, PNG, WEBP.",
                    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                )
            mime_type, ext = ALLOWED_PIL_FORMATS[fmt]

            # Apply orientation before stripping EXIF so rotated phone photos stay upright.
            transposed = ImageOps.exif_transpose(img)
            if fmt == "JPEG" and transposed.mode not in ("RGB", "L"):
                clean = transposed.convert("RGB")
            elif fmt in {"PNG", "WEBP"} and transposed.mode not in ("RGB", "RGBA", "L"):
                clean = transposed.convert("RGBA")
            else:
                clean = transposed.copy()

            # Build a fresh image from raw pixel data so zero EXIF/info chunks carry over.
            stripped = Image.new(clean.mode, clean.size)
            pixels = clean.get_flattened_data() if hasattr(clean, "get_flattened_data") else clean.getdata()
            stripped.putdata(list(pixels))

            out_buf = io.BytesIO()
            save_kwargs: dict = {"format": fmt}
            if fmt == "JPEG":
                save_kwargs.update({"quality": 92, "optimize": True})
            elif fmt == "WEBP":
                save_kwargs.update({"quality": 90})
            stripped.save(out_buf, **save_kwargs)

            final_bytes = out_buf.getvalue()
            width, height = stripped.size
    except DrapeAIError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise DrapeAIError(
            "INVALID_IMAGE",
            f"Could not decode {field_name} as a valid image: {exc}",
            status.HTTP_400_BAD_REQUEST,
        ) from exc

    return SanitizedImage(
        data=final_bytes,
        mime_type=mime_type,
        extension=ext,
        sha256=sha256_bytes(final_bytes),
        width=width,
        height=height,
    )
