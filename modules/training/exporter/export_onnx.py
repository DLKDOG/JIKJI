"""PyTorch -> Standard ONNX Exporter & Numerical Parity Gate (`max_abs_diff < 1e-3`)."""
from __future__ import annotations

from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class ParityCheckReport:
    model_stem: str
    max_abs_diff: float
    tolerance: float
    passed: bool


def verify_numerical_parity(
    reference_outputs: np.ndarray,
    onnx_outputs: np.ndarray,
    *,
    model_stem: str,
    tolerance: float = 1e-3,
) -> ParityCheckReport:
    """Verify ONNX export matches PyTorch reference outputs within `< 1e-3` maximum absolute error."""
    ref = np.asarray(reference_outputs, dtype=np.float64)
    cand = np.asarray(onnx_outputs, dtype=np.float64)
    if ref.shape != cand.shape:
        raise ValueError(f"Shape mismatch during ONNX parity check: ref={ref.shape} vs onnx={cand.shape}")
    max_diff = float(np.max(np.abs(ref - cand))) if ref.size > 0 else 0.0
    return ParityCheckReport(
        model_stem=model_stem,
        max_abs_diff=max_diff,
        tolerance=float(tolerance),
        passed=max_diff < float(tolerance),
    )


@dataclass(frozen=True)
class K3DeprojectionGateReport:
    """3D Base-frame deprojection accuracy gate report (`<= 3.0 mm` target, `ADR-009` Q12)."""

    evaluated_points: int
    mean_error_mm: float
    p95_error_mm: float
    max_error_mm: float
    threshold_mm: float
    passed: bool


def evaluate_k3_3d_deprojection_gate(
    predicted_base_points_m: np.ndarray,
    gt_base_points_m: np.ndarray,
    *,
    threshold_mm: float = 3.0,
) -> K3DeprojectionGateReport:
    """Evaluate 3D Euclidean error [mm] between predicted `K=3` deprojected points and ground-truth `landmarks_base_m`."""
    pred = np.asarray(predicted_base_points_m, dtype=np.float64).reshape(-1, 3)
    gt = np.asarray(gt_base_points_m, dtype=np.float64).reshape(-1, 3)
    if pred.shape != gt.shape or pred.shape[0] == 0:
        raise ValueError(f"Expected non-empty matching (N, 3) point arrays, got {pred.shape} vs {gt.shape}")
    errs_mm = np.linalg.norm(pred - gt, axis=1) * 1000.0
    p95_mm = float(np.percentile(errs_mm, 95))
    return K3DeprojectionGateReport(
        evaluated_points=int(pred.shape[0]),
        mean_error_mm=round(float(np.mean(errs_mm)), 3),
        p95_error_mm=round(p95_mm, 3),
        max_error_mm=round(float(np.max(errs_mm)), 3),
        threshold_mm=float(threshold_mm),
        passed=p95_mm <= float(threshold_mm),
    )
