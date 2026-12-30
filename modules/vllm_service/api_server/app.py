"""Zero-ROS-Dependency Multi-Threaded HTTP Inference Gateway (`:8000` -> internal `:8001` `vllm serve`)."""
from __future__ import annotations

import argparse
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import tempfile
import time
from typing import Any
import numpy as np

from modules.common.io_png import write_rgb8_png
from modules.vllm_service.capabilities.exception_advisor import advise_visual_exception
from modules.vllm_service.capabilities.grounding_parameterizer import ground_and_parameterize_subskill
from modules.vllm_service.capabilities.intent_dispatcher import dispatch_korean_intent
from modules.vllm_service.capabilities.scale_voting_ocr import read_and_vote_scale_lcd
from modules.vllm_service.knowledge_bank.frozen_rules_loader import load_frozen_rules_bank
from modules.vllm_service.knowledge_bank.vllm_openai_client import (
    LocalVllmEngineClient,
    resolve_vllm_engine_url,
)


def _make_warmup_png_b64() -> str:
    """Create a tiny 64x64 synthetic RGB PNG in base64 (4 Qwen3-VL patches) to pre-warm ViT + xgrammar FSMs."""
    arr = np.full((64, 64, 3), 210, dtype=np.uint8)
    arr[16:48, 16:48] = np.array([30, 120, 230], dtype=np.uint8)
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "warmup.png"
        write_rgb8_png(p, arr)
        return base64.b64encode(p.read_bytes()).decode("ascii")


def warmup_all_guided_schemas(
    *,
    backend: str | None = None,
    client: LocalVllmEngineClient | None = None,
) -> dict[str, Any]:
    """Pre-compile all 4 `xgrammar` JSON schemas and warm up ViT multimodal pipeline (`ADR-007 Gate 4`)."""
    t0 = time.perf_counter()
    mode_cfg = (backend or os.environ.get("JIKJI_VLLM_BACKEND", "auto")).strip().lower()
    eng = client or LocalVllmEngineClient()
    engine_online = False if mode_cfg == "mock" else eng.is_online()
    warmup_b64 = _make_warmup_png_b64()

    dispatch_korean_intent("배지 트레이 인쇄물 수거해 줘", dispatch_id="warmup_disp", backend=mode_cfg, client=eng)
    ground_and_parameterize_subskill(
        dispatch_id="warmup_l3",
        subskill_id="3-D",
        target_hint="toner_cartridge_handle",
        image_b64=warmup_b64,
        backend=mode_cfg,
        client=eng,
    )
    read_and_vote_scale_lcd(
        images_b64=[warmup_b64],
        frame_readings_g=[442.0, 442.0, 442.0, 442.0, 442.0],
        max_parallel_frames=1,
        backend=mode_cfg,
        client=eng,
    )
    advise_visual_exception(
        dispatch_id="warmup_adv",
        active_task="TASK_4_CASSETTE_COLLAB",
        trigger_zone="Zone_H",
        first_line_status="CLEAR",
        image_b64=warmup_b64,
        backend=mode_cfg,
        client=eng,
    )

    return {
        "status": "warmed_up",
        "backend_mode": mode_cfg,
        "engine_warmed": engine_online,
        "warmed_schemas": [
            "jikji_dispatch_v1",
            "jikji_grounding_tuning_v1",
            "jikji_scale_ocr_frame_v1",
            "jikji_advisory_v1",
        ],
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }


def handle_gateway_request(
    route: str,
    payload: dict[str, Any] | None = None,
    *,
    backend: str | None = None,
    client: LocalVllmEngineClient | None = None,
) -> tuple[int, dict[str, Any]]:
    """Pure function router enabling both multi-threaded HTTP serving and fast in-memory tests."""
    data = payload or {}
    mode_cfg = (backend or os.environ.get("JIKJI_VLLM_BACKEND", "auto")).strip().lower()
    eng = client or LocalVllmEngineClient()

    if route == "/health":
        bank = load_frozen_rules_bank()
        active_model = None if mode_cfg == "mock" else eng.get_active_model(timeout_sec=0.8)
        return 200, {
            "status": "ok",
            "standard_model": "Qwen/Qwen3-VL-4B-Instruct",
            "active_engine_model": active_model,
            "engine_online": active_model is not None,
            "engine_url": eng.engine_url,
            "backend_mode": mode_cfg,
            "level3_grounding_enabled": True,
            "one_way_failsafe_loaded": bank.has_one_way_failsafe_rule,
        }
    if route == "/v1/warmup":
        return 200, warmup_all_guided_schemas(backend=mode_cfg, client=eng)
    if route == "/v1/dispatch_intent":
        disp = dispatch_korean_intent(
            utterance=str(data.get("utterance", "")),
            dispatch_id=data.get("dispatch_id"),
            backend=mode_cfg,
            client=eng,
        )
        return 200, disp.to_dict()
    if route == "/v1/ground_and_parameterize":
        img_path = data.get("image_path") or data.get("roi_image_path")
        resp = ground_and_parameterize_subskill(
            dispatch_id=str(data.get("dispatch_id", "disp_l3")),
            subskill_id=str(data.get("subskill_id", "3-D")),
            target_hint=str(data.get("target_hint", "")),
            camera_role=str(data.get("camera_role", "d405_gripper")),
            retry_attempt=int(data.get("retry_attempt", 0)),
            failure_context=str(data.get("failure_context", "")),
            first_line_status=str(data.get("first_line_status", "CLEAR")),
            image_b64=data.get("image_b64"),
            image_path=img_path,
            backend=mode_cfg,
            client=eng,
        )
        return 200, resp.to_dict()
    if route == "/v1/advise_exception":
        img_path = data.get("image_path") or data.get("roi_image_path")
        adv = advise_visual_exception(
            dispatch_id=str(data.get("dispatch_id", "disp_unknown")),
            active_task=str(data.get("active_task", "UNKNOWN")),
            trigger_zone=str(data.get("trigger_zone", "Zone_H")),
            first_line_status=str(data.get("trigger_reason", "UNKNOWN_OBJECT_PRESENT")),
            proposed_vllm_decision=str(data.get("proposed_vllm_decision", "WAIT")),
            image_b64=data.get("image_b64"),
            image_path=img_path,
            backend=mode_cfg,
            client=eng,
        )
        return 200, adv.to_dict()
    if route == "/v1/read_scale_lcd":
        vote_dict = read_and_vote_scale_lcd(
            images_b64=data.get("images_b64"),
            image_paths=data.get("image_paths"),
            frame_readings_g=data.get("frame_readings_g"),
            backend=mode_cfg,
            client=eng,
        )
        return 200, vote_dict
    return 404, {"error": f"Unknown route: {route}"}


class _VllmGatewayHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        return  # Keep 50Hz/benchmark stdout clean

    def do_GET(self) -> None:  # noqa: N802
        code, resp = handle_gateway_request(self.path)
        self._send_json(code, resp)

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            self._send_json(400, {"error": "Invalid JSON request body"})
            return
        code, resp = handle_gateway_request(self.path, parsed)
        self._send_json(code, resp)

    def _send_json(self, code: int, body: dict[str, Any]) -> None:
        encoded = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run JIKJI Multi-Threaded vLLM HTTP Gateway (:8000).")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--engine-url", default=None, help="Internal vllm serve URL (default: http://127.0.0.1:8001)")
    parser.add_argument("--backend", choices=["auto", "vllm", "mock"], default=None)
    args = parser.parse_args(argv)

    if args.engine_url:
        os.environ["JIKJI_VLLM_ENGINE_URL"] = args.engine_url
    if args.backend:
        os.environ["JIKJI_VLLM_BACKEND"] = args.backend

    srv = ThreadingHTTPServer((args.host, args.port), _VllmGatewayHandler)
    print(
        f"[vllm_service] ThreadingHTTPServer Gateway listening on http://{args.host}:{args.port} "
        f"(engine={resolve_vllm_engine_url()}, backend={os.environ.get('JIKJI_VLLM_BACKEND', 'auto')})",
        flush=True,
    )
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
