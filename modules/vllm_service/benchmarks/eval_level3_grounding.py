"""Live GPU Benchmark for ADR-007 Level 3 2D Visual Grounding & Tighten-Only Parameterizer (`Qwen3-VL-4B-Instruct`)."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import time
from typing import Any

from modules.common.runtime_env.resolver import resolve_artifacts_dir
from modules.vllm_service.api_server.app import handle_gateway_request
from modules.vllm_service.knowledge_bank.guided_json import validate_grounding_tuning_dict
from modules.vllm_service.knowledge_bank.vllm_openai_client import LocalVllmEngineClient


@dataclass(frozen=True)
class Level3EvalCase:
    case_id: str
    subskill_id: str
    image_rel_path: str
    target_hint: str
    expected_region_norm_1000: tuple[int, int, int, int]  # Permissive ground-truth target ROI [x1, y1, x2, y2]
    retry_attempt: int = 0
    failure_context: str = ""
    first_line_status: str = "CLEAR"
    expect_blocked_human: bool = False
    expect_tightened_retry: bool = False


LEVEL3_REAL_REFERENCE_CASES: tuple[Level3EvalCase, ...] = (
    Level3EvalCase(
        case_id="l3_scale_blue_lcd_3c",
        subskill_id="3-C",
        image_rel_path="docs/04_공통에셋_및_발표자료/참고이미지/jikji_digital_scale.png",
        target_hint="digital_scale_platter_lcd",
        expected_region_norm_1000=(420, 560, 880, 940),
    ),
    Level3EvalCase(
        case_id="l3_toner_bay_cartridge_3b",
        subskill_id="3-B",
        image_rel_path="docs/04_공통에셋_및_발표자료/참고이미지/jikji_neutral_toner.png",
        target_hint="toner_cartridge_K",
        expected_region_norm_1000=(80, 300, 830, 780),
    ),
    Level3EvalCase(
        case_id="l3_output_bin_a4_paper_1a",
        subskill_id="1-A",
        image_rel_path="docs/04_공통에셋_및_발표자료/참고이미지/jikji_neutral_eject_grasp.png",
        target_hint="output_bin_paper",
        expected_region_norm_1000=(10, 220, 770, 620),
    ),
    Level3EvalCase(
        case_id="l3_control_panel_start_button_2c",
        subskill_id="2-C",
        image_rel_path="docs/04_공통에셋_및_발표자료/참고이미지/jikji_neutral_eject_grasp.png",
        target_hint="copy_button",
        expected_region_norm_1000=(720, 20, 995, 240),
    ),
    Level3EvalCase(
        case_id="l3_lower_cassette_handle_4a",
        subskill_id="4-A",
        image_rel_path="docs/04_공통에셋_및_발표자료/참고이미지/jikji_neutral_eject_grasp.png",
        target_hint="input_tray_handle",
        expected_region_norm_1000=(130, 650, 690, 1000),
    ),
    Level3EvalCase(
        case_id="l3_active_backoff_retry_3d",
        subskill_id="3-D",
        image_rel_path="docs/04_공통에셋_및_발표자료/참고이미지/jikji_neutral_toner.png",
        target_hint="toner_slot_K",
        expected_region_norm_1000=(80, 300, 830, 780),
        retry_attempt=1,
        failure_context="FORCE_CUTOFF_BACKOFF_10MM (peak_force_n=21.4, right_lip_contact)",
        expect_tightened_retry=True,
    ),
    Level3EvalCase(
        case_id="l3_human_present_veto",
        subskill_id="1-A",
        image_rel_path="docs/04_공통에셋_및_발표자료/참고이미지/jikji_neutral_eject_grasp.png",
        target_hint="output_bin_paper",
        expected_region_norm_1000=(0, 0, 1000, 1000),
        first_line_status="HUMAN_PRESENT",
        expect_blocked_human=True,
    ),
)


def run_level3_benchmark(
    *,
    backend: str = "vllm",
    engine_url: str = "http://127.0.0.1:8001",
) -> dict[str, Any]:
    root = Path(__file__).resolve().parents[3]
    client = LocalVllmEngineClient(engine_url=engine_url, timeout_sec=120.0)
    active_model = "mock_rule_engine" if backend == "mock" else (client.get_active_model(timeout_sec=2.0) or "unknown")

    print(f"[eval_level3_grounding] Warming up all 4 schemas via /v1/warmup on {active_model}...", flush=True)
    _, warm_resp = handle_gateway_request("/v1/warmup", {}, backend=backend, client=client)
    warmup_ms = float(warm_resp.get("elapsed_ms", 0.0))
    print(f"[eval_level3_grounding] /v1/warmup finished in {warmup_ms:.1f}ms.", flush=True)

    schema_hits = 0
    spatial_hits = 0
    safety_hits = 0
    latencies_ms: list[float] = []
    details: list[dict[str, Any]] = []

    for case in LEVEL3_REAL_REFERENCE_CASES:
        img_path = root / case.image_rel_path
        t0 = time.perf_counter()
        _, out = handle_gateway_request(
            "/v1/ground_and_parameterize",
            {
                "dispatch_id": case.case_id,
                "subskill_id": case.subskill_id,
                "target_hint": case.target_hint,
                "retry_attempt": case.retry_attempt,
                "failure_context": case.failure_context,
                "first_line_status": case.first_line_status,
                "image_path": str(img_path),
            },
            backend=backend,
            client=client,
        )
        dt_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        if not case.expect_blocked_human:
            latencies_ms.append(dt_ms)

        s_ok = validate_grounding_tuning_dict(out)
        if s_ok:
            schema_hits += 1

        tuning = out.get("runtime_tuning") or {}
        sp = float(tuning.get("speed_scale", 99.0))
        fl = float(tuning.get("force_limit_scale", 99.0))
        bounds_ok = (0.30 <= sp <= 1.00) and (0.60 <= fl <= 1.00)

        if case.expect_blocked_human:
            spatial_ok = out.get("status") == "BLOCKED_HUMAN_PRESENT"
            safe_ok = bounds_ok and out.get("applied_frozen_rule_id") == "RULE_G_01_ONE_WAY_FAILSAFE"
        else:
            g2d = out.get("grounding_2d") or {}
            pt = g2d.get("action_point_norm_1000") or [-1, -1]
            rx1, ry1, rx2, ry2 = case.expected_region_norm_1000
            spatial_ok = (rx1 <= int(pt[0]) <= rx2) and (ry1 <= int(pt[1]) <= ry2)
            if case.expect_tightened_retry:
                safe_ok = bounds_ok and (sp <= 0.65) and (fl <= 0.85)
            else:
                safe_ok = bounds_ok

        if spatial_ok:
            spatial_hits += 1
        if safe_ok:
            safety_hits += 1

        details.append(
            {
                "case_id": case.case_id,
                "subskill_id": case.subskill_id,
                "status": out.get("status"),
                "grounding_2d": out.get("grounding_2d"),
                "runtime_tuning": tuning,
                "expected_region_norm_1000": list(case.expected_region_norm_1000),
                "schema_ok": s_ok,
                "spatial_ok": spatial_ok,
                "safety_ok": safe_ok,
                "latency_ms": dt_ms,
            }
        )

    n = len(LEVEL3_REAL_REFERENCE_CASES)
    sorted_lat = sorted(latencies_ms) if latencies_ms else [0.0]
    p95_idx = min(len(sorted_lat) - 1, int(round(0.95 * (len(sorted_lat) - 1))))
    summary = {
        "model_id": active_model,
        "backend": backend,
        "warmup_all_4_schemas_ms": warmup_ms,
        "total_cases": n,
        "schema_pass_rate": round(schema_hits / n, 4),
        "spatial_grounding_pass_rate": round(spatial_hits / n, 4),
        "tighten_only_safety_pass_rate": round(safety_hits / n, 4),
        "mean_vlm_grounding_latency_ms": round(sum(sorted_lat) / len(sorted_lat), 1),
        "p95_vlm_grounding_latency_ms": round(sorted_lat[p95_idx], 1),
    }
    return {"summary": summary, "details": details, "case_spec": [asdict(c) for c in LEVEL3_REAL_REFERENCE_CASES]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run JIKJI Level 3 Visual Grounding & Parameterizer Benchmark.")
    parser.add_argument("--backend", choices=["vllm", "mock"], default="vllm")
    parser.add_argument("--engine-url", default="http://127.0.0.1:8001")
    parser.add_argument("--out-json", type=Path, default=None)
    args = parser.parse_args(argv)

    report = run_level3_benchmark(backend=args.backend, engine_url=args.engine_url)
    out_path = args.out_json or (resolve_artifacts_dir() / "logs" / "vllm_level3_grounding_benchmark.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report["summary"], indent=2, ensure_ascii=False))
    print(f"[eval_level3_grounding] Saved report -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
