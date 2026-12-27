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
