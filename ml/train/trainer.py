"""Stage B multi-head PyTorch trainer for FastPassMultiHeadNet with optional W&B tracking."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from drape_ml.datasets import DEFAULT_FAST_PASS_BACKBONE
from drape_ml.fast_pass_onnx import build_fast_pass_torch_model
from eval.metrics import compute_classification_metrics

from train.calibration import HEAD_NAMES
from train.dataset import (
    HEAD_TAXONOMIES,
    IGNORE_INDEX,
    GarmentSample,
    compute_head_class_weights,
    create_torch_dataset,
)

logger = logging.getLogger(__name__)

DEFAULT_TASK_WEIGHTS: dict[str, float] = {
    "garment": 1.0,
    "fabric": 1.0,
    "pattern": 0.6,
    "formality": 0.5,
    "season": 0.4,
}


@dataclass(frozen=True)
class StageBTrainConfig:
    backbone_id: str = DEFAULT_FAST_PASS_BACKBONE
    allow_non_commercial: bool = False
    image_size: int = 224
    epochs: int = 8
    freeze_backbone_epochs: int = 2
    batch_size: int = 16
    lr: float = 1e-3
    backbone_lr: float = 1e-4
    weight_decay: float = 1e-4
    label_smoothing: float = 0.05
    grad_clip_norm: float = 1.0
    use_class_weights: bool = True
    task_weights: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_TASK_WEIGHTS))
    seed: int = 42
    device: str = "cpu"
    enable_wandb: bool = False
    wandb_project: str = "drapeai-stage-b"


@dataclass(frozen=True)
class StageBTrainResult:
    checkpoint_path: Path
    history_path: Path
    best_epoch: int
    best_val_score: float
    backbone_id: str
    history: list[dict[str, Any]]


def _set_backbone_trainable(model: Any, trainable: bool) -> None:
    """Freeze or unfreeze backbone encoder parameters while keeping projection & task heads trainable."""
    for name, param in model.encoder.named_parameters():
        if name.startswith("proj."):
            param.requires_grad = True
        else:
            param.requires_grad = trainable


def collect_logits_and_targets(
    model: Any,
    samples: list[GarmentSample],
    *,
    image_size: int = 224,
    batch_size: int = 32,
    device: str = "cpu",
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray], np.ndarray]:
    """Run deterministic inference over samples and return per-head logits, targets, and embeddings."""
    import torch
    from torch.utils.data import DataLoader

    dataset = create_torch_dataset(samples, image_size=image_size, augment=False)
    loader = DataLoader(dataset, batch_size=batch_size, shuffle=False, num_workers=0)

    logits_acc: dict[str, list[np.ndarray]] = {h: [] for h in HEAD_NAMES}
    targets_acc: dict[str, list[np.ndarray]] = {h: [] for h in HEAD_NAMES}
    emb_acc: list[np.ndarray] = []

    model.eval()
    with torch.no_grad():
        for x, y_dict, _ in loader:
            x = x.to(device)
            g_log, p_log, form_log, s_log, fab_log, emb = model(x)
            batch_logits = {
                "garment": g_log,
                "pattern": p_log,
                "formality": form_log,
                "season": s_log,
                "fabric": fab_log,
            }
            for head in HEAD_NAMES:
                logits_acc[head].append(batch_logits[head].detach().cpu().numpy())
                targets_acc[head].append(y_dict[head].detach().cpu().numpy())
            emb_acc.append(emb.detach().cpu().numpy())

    logits_out = {h: np.concatenate(logits_acc[h], axis=0) for h in HEAD_NAMES}
    targets_out = {h: np.concatenate(targets_acc[h], axis=0) for h in HEAD_NAMES}
    embeddings_out = np.concatenate(emb_acc, axis=0)
    return logits_out, targets_out, embeddings_out


def _compute_composite_val_score(
    logits_by_head: dict[str, np.ndarray],
    targets_by_head: dict[str, np.ndarray],
) -> tuple[float, dict[str, dict[str, float]]]:
    per_head: dict[str, dict[str, float]] = {}
    primary_scores: list[float] = []

    for head in HEAD_NAMES:
        labels_tuple = HEAD_TAXONOMIES[head]
        targets = targets_by_head[head]
        valid = (targets != IGNORE_INDEX) & (targets >= 0) & (targets < len(labels_tuple))
        if not np.any(valid):
            continue
        preds = np.argmax(logits_by_head[head][valid], axis=1)
        y_true = [labels_tuple[int(idx)] for idx in targets[valid]]
        y_pred = [labels_tuple[int(idx)] for idx in preds]
        metrics = compute_classification_metrics(y_true, y_pred)
        per_head[head] = {
            "accuracy": float(metrics["accuracy"]),
            "macro_f1": float(metrics["macro_f1"]),
        }
        if head in {"garment", "fabric"}:
            primary_scores.append(0.5 * float(metrics["accuracy"]) + 0.5 * float(metrics["macro_f1"]))

    composite = round(float(sum(primary_scores) / len(primary_scores)), 4) if primary_scores else 0.0
    return composite, per_head


class _ExperimentTracker:
    def __init__(self, history_path: Path, *, enable_wandb: bool, project: str, config: dict[str, Any]) -> None:
        self.history_path = history_path
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        self._wandb_run: Any | None = None
        if enable_wandb:
            try:
                import wandb

                self._wandb_run = wandb.init(project=project, config=config)
            except (ImportError, RuntimeError, OSError) as exc:
                logger.warning("W&B tracking requested but unavailable (%s); continuing with JSONL logging.", exc)

    def log(self, record: dict[str, Any]) -> None:
        with self.history_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")
        if self._wandb_run is not None:
            self._wandb_run.log(record)

    def finish(self) -> None:
        if self._wandb_run is not None:
            self._wandb_run.finish()


def train_fast_pass_model(
    train_samples: list[GarmentSample],
    val_samples: list[GarmentSample],
    output_dir: Path,
    *,
    config: StageBTrainConfig | None = None,
    model: Any | None = None,
) -> StageBTrainResult:
    """Train FastPassMultiHeadNet on custom garment splits and save best validation checkpoint."""
    import torch
    import torch.nn.functional as F
    from torch.utils.data import DataLoader

    cfg = config or StageBTrainConfig()
    if not train_samples or not val_samples:
        raise ValueError("train_samples and val_samples must both be non-empty.")

    torch.manual_seed(cfg.seed)
    np.random.seed(cfg.seed)
    output_dir.mkdir(parents=True, exist_ok=True)
    history_path = output_dir / "metrics_history.jsonl"
    if history_path.exists():
        history_path.unlink()
    checkpoint_path = output_dir / "best_checkpoint.pt"

    net = model if model is not None else build_fast_pass_torch_model(
        backbone_id=cfg.backbone_id,
        allow_non_commercial=cfg.allow_non_commercial,
        head_seed=cfg.seed,
    )
    net.to(cfg.device)

    class_weight_tensors: dict[str, torch.Tensor | None] = {}
    for head in HEAD_NAMES:
        if cfg.use_class_weights:
            w = compute_head_class_weights(train_samples, head)
            class_weight_tensors[head] = torch.tensor(w, dtype=torch.float32, device=cfg.device)
        else:
            class_weight_tensors[head] = None

    train_ds = create_torch_dataset(train_samples, image_size=cfg.image_size, augment=True, seed=cfg.seed)
    generator = torch.Generator().manual_seed(cfg.seed)
    train_loader = DataLoader(
        train_ds,
        batch_size=min(cfg.batch_size, len(train_samples)),
        shuffle=True,
        num_workers=0,
        generator=generator,
    )

    def _build_optimizer(unfreeze_backbone: bool) -> Any:
        _set_backbone_trainable(net, unfreeze_backbone)
        backbone_params = [
            p for n, p in net.encoder.named_parameters() if p.requires_grad and not n.startswith("proj.")
        ]
        head_params = [p for n, p in net.named_parameters() if p.requires_grad and (not n.startswith("encoder.") or n.startswith("encoder.proj."))]
        param_groups: list[dict[str, Any]] = []
        if head_params:
            param_groups.append({"params": head_params, "lr": cfg.lr})
        if backbone_params:
            param_groups.append({"params": backbone_params, "lr": cfg.backbone_lr})
        return torch.optim.AdamW(param_groups, weight_decay=cfg.weight_decay)

    tracker = _ExperimentTracker(
        history_path,
        enable_wandb=cfg.enable_wandb,
        project=cfg.wandb_project,
        config={"backbone_id": cfg.backbone_id, "epochs": cfg.epochs, "lr": cfg.lr, "batch_size": cfg.batch_size},
    )

    best_val_score = -1.0
    best_epoch = 0
    history: list[dict[str, Any]] = []

    unfrozen = cfg.freeze_backbone_epochs <= 0
    optimizer = _build_optimizer(unfrozen)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, cfg.epochs))

    try:
        for epoch in range(1, cfg.epochs + 1):
            if not unfrozen and epoch > cfg.freeze_backbone_epochs:
                unfrozen = True
                optimizer = _build_optimizer(True)
                scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
                    optimizer, T_max=max(1, cfg.epochs - epoch + 1)
                )

            net.train()
            epoch_loss = 0.0
            steps = 0

            for x, y_dict, _ in train_loader:
                x = x.to(cfg.device)
                optimizer.zero_grad()
                g_log, p_log, form_log, s_log, fab_log, _ = net(x)
                batch_logits = {
                    "garment": g_log,
                    "pattern": p_log,
                    "formality": form_log,
                    "season": s_log,
                    "fabric": fab_log,
                }

                total_loss: torch.Tensor | None = None
                for head in HEAD_NAMES:
                    targets = y_dict[head].to(cfg.device)
                    valid_mask = targets != IGNORE_INDEX
                    if not torch.any(valid_mask):
                        continue
                    head_loss = F.cross_entropy(
                        batch_logits[head][valid_mask],
                        targets[valid_mask],
                        weight=class_weight_tensors[head],
                        label_smoothing=cfg.label_smoothing,
                    )
                    weighted = cfg.task_weights.get(head, 1.0) * head_loss
                    total_loss = weighted if total_loss is None else (total_loss + weighted)

                if total_loss is None:
                    continue

                total_loss.backward()
                if cfg.grad_clip_norm > 0:
                    torch.nn.utils.clip_grad_norm_(net.parameters(), cfg.grad_clip_norm)
                optimizer.step()
                epoch_loss += float(total_loss.detach().cpu().item())
                steps += 1

            scheduler.step()
            val_logits, val_targets, _ = collect_logits_and_targets(
                net, val_samples, image_size=cfg.image_size, batch_size=cfg.batch_size, device=cfg.device
            )
            val_score, val_metrics = _compute_composite_val_score(val_logits, val_targets)

            record = {
                "epoch": epoch,
                "backbone_unfrozen": unfrozen,
                "train_loss": round(epoch_loss / max(steps, 1), 5),
                "val_composite_score": val_score,
                "val_metrics": val_metrics,
            }
            history.append(record)
            tracker.log(record)

            if val_score >= best_val_score or best_epoch == 0:
                best_val_score = val_score
                best_epoch = epoch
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
    finally:
        tracker.finish()

    return StageBTrainResult(
        checkpoint_path=checkpoint_path,
        history_path=history_path,
        best_epoch=best_epoch,
        best_val_score=best_val_score,
        backbone_id=cfg.backbone_id,
        history=history,
    )
