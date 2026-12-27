"""DGX Spark & Jetson AGX Orin Parity Checker (`0.5~2.5s` latency & `0ms` 50Hz loop interference)."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import threading
import time

from modules.common.runtime_env.resolver import load_runtime_config
from modules.vllm_service.api_server.app import handle_gateway_request
from modules.vllm_service.knowledge_bank.vllm_openai_client import LocalVllmEngineClient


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


def read_linux_swap_used_mb() -> int:
    meminfo = Path("/proc/meminfo")
    if not meminfo.exists():
        return 0
    vals: dict[str, int] = {}
    for line in meminfo.read_text(encoding="utf-8").splitlines():
        if line.startswith(("SwapTotal:", "SwapFree:")):
            parts = line.split()
            vals[parts[0].rstrip(":")] = int(parts[1])
    used_kb = max(0, vals.get("SwapTotal", 0) - vals.get("SwapFree", 0))
    return used_kb // 1024


def measure_concurrent_50hz_jitter_and_vllm_latency(
    *,
    backend: str = "vllm",
    engine_url: str = "http://127.0.0.1:8001",
    num_queries: int = 5,
) -> HostParityAuditResult:
    """Run a 50Hz (`20ms`) real-time ticker thread concurrently with VLM HTTP inference requests."""
    ctx = load_runtime_config()
    client = LocalVllmEngineClient(engine_url=engine_url, timeout_sec=30.0)
    stop_evt = threading.Event()
    observed_dts_ms: list[float] = []

    def _control_loop_50hz() -> None:
        period_s = 0.020
        prev = time.perf_counter()
        next_wake = prev + period_s
        while not stop_evt.is_set():
            now = time.perf_counter()
            sleep_dur = next_wake - now
            if sleep_dur > 0:
                time.sleep(sleep_dur)
            t_tick = time.perf_counter()
            observed_dts_ms.append((t_tick - prev) * 1000.0)
            prev = t_tick
            next_wake += period_s

    worker = threading.Thread(target=_control_loop_50hz, daemon=True)
    worker.start()

    latencies_s: list[float] = []
    prompts = (
        "배지 출력물 수거해줘",
        "시안 토너 무게 측정해줘",
        "ADF 복사하고 마젠타 토너 무게도 확인해줘",
        "하단 급지함 용지 보충 준비해줘",
        "평판 스캐너로 책 스캔해줘",
    )
    try:
        for i in range(max(1, num_queries)):
            t0 = time.perf_counter()
            handle_gateway_request(
                "/v1/dispatch_intent",
                {"utterance": prompts[i % len(prompts)]},
                backend=backend,
                client=client,
            )
            latencies_s.append(time.perf_counter() - t0)
    finally:
        stop_evt.set()
        worker.join(timeout=1.0)

    lat_sorted = sorted(latencies_s)
    p95_idx = min(len(lat_sorted) - 1, int(round(0.95 * (len(lat_sorted) - 1))))
    p95_lat = round(lat_sorted[p95_idx], 4)
    # Trim first warm-up tick
    steady_dts = observed_dts_ms[2:] if len(observed_dts_ms) > 3 else observed_dts_ms
    max_dt_ms = round(max(steady_dts) if steady_dts else 20.0, 2)
    return HostParityAuditResult(
        host_id=ctx.host,
        p95_vllm_latency_sec=p95_lat,
        max_50hz_control_dt_ms=max_dt_ms,
        swap_used_mb=read_linux_swap_used_mb(),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Zero-Interference 50Hz Loop & vLLM Latency Parity.")
    parser.add_argument("--backend", choices=["vllm", "mock"], default="vllm")
    parser.add_argument("--engine-url", default="http://127.0.0.1:8001")
    args = parser.parse_args(argv)

    res = measure_concurrent_50hz_jitter_and_vllm_latency(backend=args.backend, engine_url=args.engine_url)
    print(json.dumps({**asdict(res), "passed": res.passed}, indent=2))
    return 0 if res.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
