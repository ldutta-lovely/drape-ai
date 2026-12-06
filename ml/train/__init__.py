"""Phase 3 Stage B training, temperature-scaling calibration, and slice-fairness package."""

from train.calibration import (
    CalibrationReport,
    HeadCalibrationMetrics,
    apply_temperatures_to_logits,
    fit_temperature_scaling,
    load_calibration_report,
    save_calibration_report,
)
from train.dataset import (
    HEAD_TAXONOMIES,
    IGNORE_INDEX,
    GarmentDatasetSplit,
    GarmentSample,
    compute_head_class_weights,
    create_torch_dataset,
    load_garment_samples,
    split_samples_grouped_stratified,
)
from train.pseudo_label import (
    discover_garment_items,
    pseudo_label_directory,
    pseudo_label_directory_async,
)
from train.quality_trainer import (
    DualViewTrainConfig,
    DualViewTrainResult,
    train_dual_view_quality_model,
)
from train.ranker_trainer import RankerTrainConfig, train_outfit_ranker
from train.reporting import (
    PromotionGateConfig,
    PromotionGateResult,
    check_promotion_gate,
    evaluate_model_on_samples,
)
from train.trainer import (
    StageBTrainConfig,
    StageBTrainResult,
    train_fast_pass_model,
)

__all__ = [
    "HEAD_TAXONOMIES",
    "IGNORE_INDEX",
    "CalibrationReport",
    "DualViewTrainConfig",
    "DualViewTrainResult",
    "GarmentDatasetSplit",
    "GarmentSample",
    "HeadCalibrationMetrics",
    "PromotionGateConfig",
    "PromotionGateResult",
    "RankerTrainConfig",
    "StageBTrainConfig",
    "StageBTrainResult",
    "apply_temperatures_to_logits",
    "check_promotion_gate",
    "compute_head_class_weights",
    "create_torch_dataset",
    "discover_garment_items",
    "evaluate_model_on_samples",
    "fit_temperature_scaling",
    "load_calibration_report",
    "load_garment_samples",
    "pseudo_label_directory",
    "pseudo_label_directory_async",
    "save_calibration_report",
    "split_samples_grouped_stratified",
    "train_dual_view_quality_model",
    "train_fast_pass_model",
    "train_outfit_ranker",
]
