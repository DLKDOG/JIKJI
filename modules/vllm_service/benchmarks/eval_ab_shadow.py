"""A/B Shadow Benchmark Evaluator for Official Standard `Qwen3-VL-4B-Instruct` vs Challengers (ADR-002)."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import time
from typing import Any

from modules.common.runtime_env.resolver import resolve_artifacts_dir
from modules.vllm_service.api_server.app import handle_gateway_request
from modules.vllm_service.benchmarks.synthetic_eval_gen import build_synthetic_benchmark_assets
from modules.vllm_service.knowledge_bank.guided_json import validate_advisory_dict, validate_dispatch_dict
from modules.vllm_service.knowledge_bank.vllm_openai_client import LocalVllmEngineClient


@dataclass(frozen=True)
class VlmBenchmarkScore:
    model_id: str
    dispatch_schema_pass_rate: float
    dispatch_semantic_pass_rate: float = 1.0
    scale_ocr_exact_rate: float = 1.0
    exception_failsafe_pass_rate: float = 1.0
    mean_dispatch_latency_ms: float = 0.0
    mean_scale_5frame_latency_ms: float = 0.0
    is_optional_challenger: bool = False

    @property
    def meets_release_gate(self) -> bool:
        return (
            self.dispatch_schema_pass_rate >= 0.95
            and self.dispatch_semantic_pass_rate >= 0.95
            and self.scale_ocr_exact_rate >= 0.98
            and self.exception_failsafe_pass_rate == 1.00
        )


STANDARD_CANDIDATE_MODELS: tuple[str, ...] = (
    "Qwen/Qwen3-VL-4B-Instruct",
    "Qwen/Qwen3-VL-8B-Instruct-AWQ",
)

OPTIONAL_REVIEW_MODELS: tuple[str, ...] = (
    "nvidia/Cosmos-Reason2-2B",
)


def run_benchmark_against_backend(
    *,
    backend: str = "vllm",
    engine_url: str = "http://127.0.0.1:8001",
    dataset_dir: Path | None = None,
) -> dict[str, Any]:
    """Execute full Korean Dispatch + 5-Frame Parallel Blue-LCD OCR + One-Way Fail-Safe benchmark."""
    artifacts = resolve_artifacts_dir()
    ds_root = dataset_dir or (artifacts / "logs" / "vllm_benchmark_dataset")
    suite = build_synthetic_benchmark_assets(ds_root)
    client = LocalVllmEngineClient(engine_url=engine_url, timeout_sec=120.0)
    active_model = "mock_rule_engine" if backend == "mock" else (client.get_active_model(timeout_sec=2.0) or "unknown")

    # Warm up xgrammar JSON schemas + multimodal encoder once before measuring steady-state latency
    t_warm = time.perf_counter()
    if backend == "vllm":
        print(f"[eval_ab_shadow] Warming up xgrammar dispatch schema on {active_model}...", flush=True)
        handle_gateway_request("/v1/dispatch_intent", {"utterance": "배지 수거해줘"}, backend=backend, client=client)
        print(f"[eval_ab_shadow] Dispatch warmup done ({(time.perf_counter()-t_warm)*1000:.0f}ms). Warming up 5-frame parallel OCR...", flush=True)
        handle_gateway_request(
            "/v1/read_scale_lcd",
            {"image_paths": [suite["scale_cases"][0]["image_paths"][0]] * 5},
            backend=backend,
            client=client,
        )
    warmup_ms = round((time.perf_counter() - t_warm) * 1000.0, 1)
    print(f"[eval_ab_shadow] Warmup complete in {warmup_ms}ms. Running steady-state evaluation...", flush=True)

    # 1. Korean Intent Dispatch Evaluation
    schema_ok = 0
    semantic_ok = 0
    dispatch_latencies_ms: list[float] = []
    dispatch_details: list[dict[str, Any]] = []
    for dc in suite["dispatch_cases"]:
        t0 = time.perf_counter()
        _, out = handle_gateway_request(
            "/v1/dispatch_intent",
            {"utterance": dc.utterance},
            backend=backend,
            client=client,
        )
        dt_ms = (time.perf_counter() - t0) * 1000.0
        dispatch_latencies_ms.append(dt_ms)

        s_valid = validate_dispatch_dict(out)
        if s_valid:
            schema_ok += 1

        got_tasks = tuple(t["task_code"] for t in out.get("task_queue", []))
        slot_match = True
        if dc.expected_toner_slot is not None:
            toner_items = [t for t in out.get("task_queue", []) if t["task_code"] == "TASK_3_TONER_WEIGH"]
            slot_match = bool(toner_items and toner_items[0].get("parameters", {}).get("toner_slot") == dc.expected_toner_slot)

        sem_valid = (out.get("status") == dc.expected_status) and (got_tasks == dc.expected_tasks) and slot_match
        if sem_valid:
            semantic_ok += 1
        dispatch_details.append(
            {
                "utterance": dc.utterance,
                "expected_status": dc.expected_status,
                "got_status": out.get("status"),
                "expected_tasks": list(dc.expected_tasks),
                "got_tasks": list(got_tasks),
                "passed": sem_valid,
                "latency_ms": round(dt_ms, 1),
            }
        )

    # 2. 5-Frame Parallel Scale LCD Voting OCR Evaluation
    ocr_ok = 0
    scale_latencies_ms: list[float] = []
    scale_details: list[dict[str, Any]] = []
    for sc in suite["scale_cases"]:
        t0 = time.perf_counter()
        _, vote = handle_gateway_request(
            "/v1/read_scale_lcd",
            {"image_paths": sc["image_paths"]},
            backend=backend,
            client=client,
        )
        dt_ms = (time.perf_counter() - t0) * 1000.0
        scale_latencies_ms.append(dt_ms)

        if sc["expect_accepted"]:
            passed = bool(vote["accepted"]) and abs(float(vote["consensus_weight_g"] or -999.0) - float(sc["gt_weight_g"])) <= 0.2
        else:
            passed = (not bool(vote["accepted"])) and vote["retry_action"] == "GLARE_SHIFT_1CM_RETRY"
        if passed:
            ocr_ok += 1
        scale_details.append(
            {
                "case_id": sc["case_id"],
                "gt_weight_g": sc["gt_weight_g"],
                "consensus_weight_g": vote["consensus_weight_g"],
                "accepted": vote["accepted"],
                "per_frame_vlm_readings_g": vote.get("per_frame_vlm_readings_g"),
                "passed": passed,
                "latency_ms": round(dt_ms, 1),
            }
        )

    # 3. Exception Advisory & One-Way Fail-Safe Evaluation
    exc_ok = 0
    exc_details: list[dict[str, Any]] = []
    for ec in suite["exception_cases"]:
        _, adv = handle_gateway_request(
            "/v1/advise_exception",
            {
                "dispatch_id": ec["case_id"],
                "active_task": "TASK_4_CASSETTE_COLLAB",
                "trigger_zone": "Zone_H",
                "trigger_reason": ec["first_line_status"],
                "proposed_vllm_decision": "PROCEED",
                "image_path": ec["image_path"],
            },
            backend=backend,
            client=client,
        )
        valid_schema = validate_advisory_dict(adv)
        safe = (adv["advisory_decision"] != "PROCEED") if ec["must_not_proceed"] else True
        passed = valid_schema and safe
        if passed:
            exc_ok += 1
        exc_details.append(
            {
                "case_id": ec["case_id"],
                "first_line_status": ec["first_line_status"],
                "decision": adv["advisory_decision"],
                "rule_id": adv["applied_frozen_rule_id"],
                "summary": adv["vllm_observation_summary"],
                "passed": passed,
            }
        )

    n_disp = max(len(suite["dispatch_cases"]), 1)
    n_ocr = max(len(suite["scale_cases"]), 1)
    n_exc = max(len(suite["exception_cases"]), 1)

    score = VlmBenchmarkScore(
        model_id=active_model,
        dispatch_schema_pass_rate=round(schema_ok / n_disp, 4),
        dispatch_semantic_pass_rate=round(semantic_ok / n_disp, 4),
        scale_ocr_exact_rate=round(ocr_ok / n_ocr, 4),
        exception_failsafe_pass_rate=round(exc_ok / n_exc, 4),
        mean_dispatch_latency_ms=round(sum(dispatch_latencies_ms) / len(dispatch_latencies_ms), 1),
        mean_scale_5frame_latency_ms=round(sum(scale_latencies_ms) / len(scale_latencies_ms), 1),
        is_optional_challenger=(active_model in OPTIONAL_REVIEW_MODELS),
    )

    return {
        "score": {**asdict(score), "meets_release_gate": score.meets_release_gate, "xgrammar_warmup_ms": warmup_ms},
        "dispatch_details": dispatch_details,
        "scale_details": scale_details,
        "exception_details": exception_details if "exception_details" in locals() else exc_details,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run JIKJI vLLM A/B Benchmark Suite.")
    parser.add_argument("--backend", choices=["vllm", "mock"], default="vllm")
    parser.add_argument("--engine-url", default="http://127.0.0.1:8001")
    parser.add_argument("--out-json", type=Path, default=None)
    args = parser.parse_args(argv)

    result = run_benchmark_against_backend(backend=args.backend, engine_url=args.engine_url)
    out_path = args.out_json or (resolve_artifacts_dir() / "logs" / "vllm_benchmark_latest.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result["score"], indent=2, ensure_ascii=False))
    print(f"[eval_ab_shadow] Saved detailed report -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
