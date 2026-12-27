"""DGX Spark & Jetson AGX Orin Parity Checker (`0.5~2.5s` latency & `0ms` 50Hz loop interference)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HostParityAuditResult:
    host_id: str
    p95_vllm_latency_sec: float
    max_50hz_control_dt_ms: float
    swap_used_mb: int

    @property
    def passed(self) -> bool:
        # 50Hz period is 20ms; zero-interference contract requires <= 25ms max jitter and 0MB swap
        return self.p95_vllm_latency_sec <= 2.5 and self.max_50hz_control_dt_ms <= 25.0 and self.swap_used_mb == 0
