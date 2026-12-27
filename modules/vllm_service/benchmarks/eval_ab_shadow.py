"""A/B Shadow Benchmark Evaluator for Standard `Qwen3-VL` (`>=95%` JSON, `>=98%` Scale OCR) & `[Option] Qwen4`."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class VlmBenchmarkScore:
    model_id: str
    dispatch_schema_pass_rate: float
    scale_ocr_exact_rate: float
    exception_failsafe_pass_rate: float
    is_optional_challenger: bool = False

    @property
    def meets_release_gate(self) -> bool:
        return (
            self.dispatch_schema_pass_rate >= 0.95
            and self.scale_ocr_exact_rate >= 0.98
            and self.exception_failsafe_pass_rate == 1.00
        )


STANDARD_CANDIDATE_MODELS: tuple[str, ...] = (
    "Qwen/Qwen3-VL-4B-Instruct",
    "Qwen/Qwen3-VL-8B-Instruct-AWQ",
)

OPTIONAL_REVIEW_MODELS: tuple[str, ...] = (
    "Qwen/Qwen4-35B-A3B",
    "nvidia/Cosmos-Reason2-2B",
)
