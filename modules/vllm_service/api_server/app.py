"""Zero-ROS-Dependency HTTP Inference Gateway (`/health`, `/v1/dispatch_intent`, `/v1/advise_exception`, `/v1/read_scale_lcd`)."""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from typing import Any

from modules.vllm_service.capabilities.exception_advisor import advise_visual_exception
from modules.vllm_service.capabilities.intent_dispatcher import parse_korean_intent_to_dispatch
from modules.vllm_service.capabilities.scale_voting_ocr import vote_scale_lcd_readings
from modules.vllm_service.knowledge_bank.frozen_rules_loader import load_frozen_rules_bank


def handle_gateway_request(route: str, payload: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    """Pure function router enabling fast unit/integration tests without opening network sockets."""
    data = payload or {}
    if route == "/health":
        bank = load_frozen_rules_bank()
        return 200, {
            "status": "ok",
            "standard_model": "Qwen/Qwen3-VL-4B-Instruct",
            "one_way_failsafe_loaded": bank.has_one_way_failsafe_rule,
        }
    if route == "/v1/dispatch_intent":
        disp = parse_korean_intent_to_dispatch(
            utterance=str(data.get("utterance", "")),
            dispatch_id=data.get("dispatch_id"),
        )
        return 200, disp.to_dict()
    if route == "/v1/advise_exception":
        adv = advise_visual_exception(
            dispatch_id=str(data.get("dispatch_id", "disp_unknown")),
            active_task=str(data.get("active_task", "UNKNOWN")),
            trigger_zone=str(data.get("trigger_zone", "Zone_H")),
            first_line_status=str(data.get("trigger_reason", "UNKNOWN_OBJECT_PRESENT")),
            proposed_vllm_decision=str(data.get("proposed_vllm_decision", "WAIT")),
        )
        return 200, adv.to_dict()
    if route == "/v1/read_scale_lcd":
        readings = list(data.get("frame_readings_g") or [])
        vote = vote_scale_lcd_readings(readings)
        return 200, vote.to_dict()
    return 404, {"error": f"Unknown route: {route}"}


class _VllmGatewayHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        code, resp = handle_gateway_request(self.path)
        self._send_json(code, resp)

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
        code, resp = handle_gateway_request(self.path, json.loads(raw))
        self._send_json(code, resp)

    def _send_json(self, code: int, body: dict[str, Any]) -> None:
        encoded = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run JIKJI vLLM HTTP Gateway.")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)

    srv = HTTPServer((args.host, args.port), _VllmGatewayHandler)
    print(f"[vllm_service] HTTP Gateway listening on http://{args.host}:{args.port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
