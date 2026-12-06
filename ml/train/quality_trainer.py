"""Stage B trainer for DualViewTextileQualityNet (primary + macro fabric & 8-axis quality)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from drape_ml.datasets import DEFAULT_FAST_PASS_BACKBONE
from drape_ml.quality_model import (
    build_dual_view_torch_model,
    compute_micro_texture_stats,
    export_dual_view_to_onnx,
    extract_center_macro_crop_bytes,
    load_dual_view_checkpoint,
)
from drape_ml.taxonomy import FABRIC_TYPES, QUALITY_DIMENSIONS
from eval.metrics import compute_classification_metrics, compute_quality_metrics
from PIL import Image

from train.dataset import (
    IGNORE_INDEX,
    GarmentSample,
    compute_head_class_weights,
    preprocess_pil_image,
)


@dataclass(frozen=True)
class DualViewTrainConfig:
    backbone_id: str = DEFAULT_FAST_PASS_BACKBONE
    allow_non_commercial: bool = False
    image_size: int = 224
    epochs: int = 8
    freeze_backbone_epochs: int = 2
    batch_size: int = 12
    lr: float = 1e-3
    backbone_lr: float = 1e-4
    weight_decay: float = 1e-4
    fabric_loss_weight: float = 1.0
    quality_loss_weight: float = 1.0
    uncertainty_loss_weight: float = 0.25
    grad_clip_norm: float = 1.0
    use_class_weights: bool = True
    seed: int = 42
    device: str = "cpu"


@dataclass(frozen=True)
class DualViewTrainResult:
    checkpoint_path: Path
    history_path: Path
    onnx_path: Path | None
    best_epoch: int
    best_val_score: float
    val_fabric_accuracy: float
    val_quality_mae: float
    per_axis_val_metrics: dict[str, dict[str, Any]]


def _create_dual_view_torch_dataset(
    samples: list[GarmentSample],
    *,
    image_size: int = 224,
    augment: bool = False,
    seed: int = 42,
) -> Any:
    import torch
    from torch.utils.data import Dataset

    class _DualViewDataset(Dataset):
        def __init__(self) -> None:
            self.samples = samples
            self.rng = np.random.default_rng(seed)

        def __len__(self) -> int:
            return len(self.samples)

        def __getitem__(
            self, idx: int
        ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
            s = self.samples[idx]
            prim_bytes = s.image_path.read_bytes()
            has_macro = s.macro_image_path is not None
            macro_bytes = s.macro_image_path.read_bytes() if s.macro_image_path else extract_center_macro_crop_bytes(prim_bytes)

            with Image.open(s.image_path) as p_img:
                p_chw = preprocess_pil_image(p_img, image_size=image_size, augment=augment, rng=self.rng)
            with Image.open(s.macro_image_path) if s.macro_image_path else Image.open(s.image_path) as m_img:
                if not has_macro:
                    w, h = m_img.size
                    m_img = m_img.crop((int(w * 0.25), int(h * 0.25), max(int(w * 0.25) + 1, int(w * 0.75)), max(int(h * 0.25) + 1, int(h * 0.75))))
                m_chw = preprocess_pil_image(m_img, image_size=image_size, augment=augment, rng=self.rng)

            micro = compute_micro_texture_stats(macro_bytes)
            fab_target = int(s.targets.get("fabric", IGNORE_INDEX))

            q_vals = np.zeros(len(QUALITY_DIMENSIONS), dtype=np.float32)
            q_mask = np.zeros(len(QUALITY_DIMENSIONS), dtype=np.float32)
            for i, axis in enumerate(QUALITY_DIMENSIONS):
                if axis in s.quality_scores:
                    q_vals[i] = float(np.clip(s.quality_scores[axis], 1.0, 5.0))
                    q_mask[i] = 1.0

            return (
                torch.from_numpy(p_chw),
                torch.from_numpy(m_chw),
                torch.tensor([1.0 if has_macro else 0.0], dtype=torch.float32),
                torch.from_numpy(micro),
                torch.tensor(fab_target, dtype=torch.long),
                torch.from_numpy(q_vals),
                torch.from_numpy(q_mask),
            )

    return _DualViewDataset()


def _evaluate_dual_view(
    model: Any,
    samples: list[GarmentSample],
    *,
    image_size: int,
    batch_size: int,
    device: str,
) -> tuple[float, float, float, dict[str, dict[str, Any]]]:
    import torch
    from torch.utils.data import DataLoader

    ds = _create_dual_view_torch_dataset(samples, image_size=image_size, augment=False)
    loader = DataLoader(ds, batch_size=batch_size, shuffle=False, num_workers=0)

    fab_true: list[str] = []
    fab_pred: list[str] = []
    q_preds_all: list[np.ndarray] = []
    q_trues_all: list[np.ndarray] = []
    q_masks_all: list[np.ndarray] = []

    model.eval()
    with torch.no_grad():
        for p_x, m_x, has_m, micro, fab_y, q_y, q_mask in loader:
            f_log, q_scores, _ = model(p_x.to(device), m_x.to(device), has_m.to(device), micro.to(device))
            preds = torch.argmax(f_log, dim=1).cpu().numpy()
            fab_np = fab_y.numpy()
            for p_idx, t_idx in zip(preds, fab_np, strict=True):
                if t_idx != IGNORE_INDEX and 0 <= t_idx < len(FABRIC_TYPES):
                    fab_true.append(FABRIC_TYPES[int(t_idx)])
                    fab_pred.append(FABRIC_TYPES[int(p_idx)])
            q_preds_all.append(q_scores.cpu().numpy())
            q_trues_all.append(q_y.numpy())
            q_masks_all.append(q_mask.numpy())

    fab_metrics = compute_classification_metrics(fab_true, fab_pred)
    fab_acc = float(fab_metrics["accuracy"])

    qp = np.concatenate(q_preds_all, axis=0)
    qt = np.concatenate(q_trues_all, axis=0)
    qm = np.concatenate(q_masks_all, axis=0) > 0.5

    per_axis: dict[str, dict[str, Any]] = {}
    maes: list[float] = []
    for idx, axis in enumerate(QUALITY_DIMENSIONS):
        valid = qm[:, idx]
        if not np.any(valid):
            continue
        metrics = compute_quality_metrics(qt[valid, idx].tolist(), qp[valid, idx].tolist())
        per_axis[axis] = metrics
        maes.append(float(metrics["mae"]))

    mean_mae = round(sum(maes) / len(maes), 4) if maes else 0.0
    # Composite higher-is-better score combining fabric accuracy and quality closeness
    composite = round(fab_acc + max(0.0, 1.0 - mean_mae / 2.0), 4)
    return composite, fab_acc, mean_mae, per_axis


def train_dual_view_quality_model(
    train_samples: list[GarmentSample],
    val_samples: list[GarmentSample],
    output_dir: Path,
    *,
    config: DualViewTrainConfig | None = None,
    export_onnx: bool = True,
) -> DualViewTrainResult:
    """Train DualViewTextileQualityNet and optionally export ONNX."""
    import torch
    import torch.nn.functional as F
    from torch.utils.data import DataLoader

    cfg = config or DualViewTrainConfig()
    if not train_samples or not val_samples:
        raise ValueError("train_samples and val_samples must both be non-empty.")

    torch.manual_seed(cfg.seed)
    np.random.seed(cfg.seed)
    output_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = output_dir / "dual_view_best.pt"
    history_path = output_dir / "quality_history.jsonl"
    if history_path.exists():
        history_path.unlink()

    net = build_dual_view_torch_model(
        backbone_id=cfg.backbone_id,
        allow_non_commercial=cfg.allow_non_commercial,
        seed=cfg.seed,
    )
    net.to(cfg.device)

    class_weights_t = None
    if cfg.use_class_weights:
        w = compute_head_class_weights(train_samples, "fabric")
        class_weights_t = torch.tensor(w, dtype=torch.float32, device=cfg.device)

    train_ds = _create_dual_view_torch_dataset(train_samples, image_size=cfg.image_size, augment=True, seed=cfg.seed)
    train_loader = DataLoader(
        train_ds,
        batch_size=min(cfg.batch_size, len(train_samples)),
        shuffle=True,
        num_workers=0,
        generator=torch.Generator().manual_seed(cfg.seed),
    )

    def _build_optimizer(unfreeze_backbone: bool) -> Any:
        for name, param in net.encoder.named_parameters():
            param.requires_grad = unfreeze_backbone or name.startswith("proj.")
        bb_params = [p for n, p in net.encoder.named_parameters() if p.requires_grad and not n.startswith("proj.")]
        hd_params = [p for n, p in net.named_parameters() if p.requires_grad and (not n.startswith("encoder.") or n.startswith("encoder.proj."))]
        groups: list[dict[str, Any]] = []
        if hd_params:
            groups.append({"params": hd_params, "lr": cfg.lr})
        if bb_params:
            groups.append({"params": bb_params, "lr": cfg.backbone_lr})
        return torch.optim.AdamW(groups, weight_decay=cfg.weight_decay)

    unfrozen = cfg.freeze_backbone_epochs <= 0
    optimizer = _build_optimizer(unfrozen)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, cfg.epochs))

    best_score = -1.0
    best_epoch = 0
    best_fab_acc = 0.0
    best_mae = 0.0
    best_per_axis: dict[str, dict[str, Any]] = {}

    for epoch in range(1, cfg.epochs + 1):
        if not unfrozen and epoch > cfg.freeze_backbone_epochs:
            unfrozen = True
            optimizer = _build_optimizer(True)
            scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, cfg.epochs - epoch + 1))

        net.train()
        total_loss_acc = 0.0
        steps = 0
        for p_x, m_x, has_m, micro, fab_y, q_y, q_mask in train_loader:
            p_x, m_x = p_x.to(cfg.device), m_x.to(cfg.device)
            has_m, micro = has_m.to(cfg.device), micro.to(cfg.device)
            fab_y, q_y, q_mask = fab_y.to(cfg.device), q_y.to(cfg.device), q_mask.to(cfg.device)

            optimizer.zero_grad()
            f_log, q_scores, q_confs = net(p_x, m_x, has_m, micro)

            loss = torch.tensor(0.0, device=cfg.device)
            valid_fab = fab_y != IGNORE_INDEX
            if torch.any(valid_fab):
                loss = loss + cfg.fabric_loss_weight * F.cross_entropy(
                    f_log[valid_fab], fab_y[valid_fab], weight=class_weights_t
                )

            if torch.any(q_mask > 0.5):
                per_elem_q = F.smooth_l1_loss(q_scores, q_y, reduction="none") * q_mask
                loss = loss + cfg.quality_loss_weight * (per_elem_q.sum() / q_mask.sum().clamp_min(1.0))

                target_conf = torch.exp(-torch.abs(q_scores.detach() - q_y) / 1.5).clamp(0.45, 0.95)
                per_elem_c = F.mse_loss(q_confs, target_conf, reduction="none") * q_mask
                loss = loss + cfg.uncertainty_loss_weight * (per_elem_c.sum() / q_mask.sum().clamp_min(1.0))

            loss.backward()
            if cfg.grad_clip_norm > 0:
                torch.nn.utils.clip_grad_norm_(net.parameters(), cfg.grad_clip_norm)
            optimizer.step()
            total_loss_acc += float(loss.detach().cpu().item())
            steps += 1

        scheduler.step()
        val_score, fab_acc, val_mae, per_axis = _evaluate_dual_view(
            net, val_samples, image_size=cfg.image_size, batch_size=cfg.batch_size, device=cfg.device
        )
        with history_path.open("a", encoding="utf-8") as fh:
            fh.write(
                json.dumps(
                    {
                        "epoch": epoch,
                        "train_loss": round(total_loss_acc / max(steps, 1), 5),
                        "val_composite_score": val_score,
                        "val_fabric_accuracy": fab_acc,
                        "val_quality_mae": val_mae,
                    }
                )
                + "\n"
            )

        if val_score >= best_score or best_epoch == 0:
            best_score = val_score
            best_epoch = epoch
            best_fab_acc = fab_acc
            best_mae = val_mae
            best_per_axis = per_axis
            torch.save(
                {
                    "backbone_id": cfg.backbone_id,
                    "allow_non_commercial": cfg.allow_non_commercial,
                    "epoch": epoch,
                    "val_composite_score": val_score,
                    "model_state_dict": {k: v.detach().cpu() for k, v in net.state_dict().items()},
                },
                checkpoint_path,
            )

    onnx_out: Path | None = None
    if export_onnx:
        best_net, _ = load_dual_view_checkpoint(checkpoint_path, allow_non_commercial=cfg.allow_non_commercial)
        onnx_out, _ = export_dual_view_to_onnx(
            output_dir / "dual_view_quality.onnx",
            backbone_id=cfg.backbone_id,
            allow_non_commercial=cfg.allow_non_commercial,
            image_size=cfg.image_size,
            model=best_net,
        )

    return DualViewTrainResult(
        checkpoint_path=checkpoint_path,
        history_path=history_path,
        onnx_path=onnx_out,
        best_epoch=best_epoch,
        best_val_score=best_score,
        val_fabric_accuracy=best_fab_acc,
        val_quality_mae=best_mae,
        per_axis_val_metrics=best_per_axis,
    )
