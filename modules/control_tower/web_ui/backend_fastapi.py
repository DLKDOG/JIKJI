"""JIKJI Mission Control Single-Process Web/SSE + Embedded ROS 2 Control Tower (`ADR-002 Gates 4-A & 4-B`).

Zero external web dependencies (`stdlib ThreadingHTTPServer` + `10Hz` Server-Sent Events `/api/events` + REST `POST`),
embedding `EmbeddedControlTowerRosBridge` in a background thread so `/usr/bin/python3` runs Web UI + ROS 2 + SQLite
in one process with zero FastAPI/PEP-668 installation friction.
"""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import time
from typing import Any

from modules.common.contracts.tier1_schemas import SceneSafetyStatus
from modules.common.runtime_env.resolver import load_runtime_config
from modules.control_tower.orchestrator.dispatch_manager import DispatchManager
from modules.control_tower.orchestrator.operator_gate import OperatorConfirmGate
from modules.control_tower.orchestrator.vllm_client import VllmHttpClient
from modules.control_tower.ros2.jikji_control_ros.jikji_control_ros.control_tower_node import (
    EmbeddedControlTowerRosBridge,
)
from modules.control_tower.toner_db.repository import TonerWeightRepository

FRONTEND_INDEX = Path(__file__).resolve().parent / "frontend" / "index.html"


class MissionControlApp:
    """Single-process Tier-1 Control Tower core (Mode A 100% alive even when `vllm_service` is OFF)."""

    def __init__(self, db_dir: Path | None = None, *, enable_ros2: bool = False, vllm_url: str | None = None) -> None:
        self._lock = threading.RLock()
        ctx = load_runtime_config()
        client = VllmHttpClient(endpoint_url=vllm_url or ctx.vllm_url)
        self.dispatcher = DispatchManager(vllm_client=client)
        self.operator_gate = OperatorConfirmGate()
        self.toner_repo = TonerWeightRepository(db_dir=db_dir)
        self.zone_h_status = SceneSafetyStatus.CLEAR
        self.runtime_snapshot: dict[str, Any] = {
            "active_task": "IDLE",
            "active_subskill": "NONE",
            "front_mutex_owner": "UNLOCKED",
            "task4_state": "IDLE",
            "continuous_clear_sec": 0.0,
        }
        self.last_dispatch: dict[str, Any] | None = None
        self.ros_bridge = EmbeddedControlTowerRosBridge(
            vllm_client=client,
            toner_repo=self.toner_repo,
            on_runtime_status=self.ingest_runtime_status,
        )
        self.ros2_active = self.ros_bridge.start_in_background() if enable_ros2 else False

    def ingest_runtime_status(self, snap: dict[str, Any]) -> None:
        """Ingest `10Hz MissionStatus` from `Robot Runtime` (including authoritative `s2_latch_token` SSOT)."""
        with self._lock:
            self.runtime_snapshot = dict(snap)
            raw_safety = str(snap.get("safety_state", "CLEAR"))
            try:
                self.zone_h_status = SceneSafetyStatus(raw_safety)
            except ValueError:
                self.zone_h_status = SceneSafetyStatus.CLEAR
            self.operator_gate.sync_from_runtime_ssot(snap.get("s2_latch_token"), self.zone_h_status)

    def handle_dispatch_request(self, body: dict[str, Any]) -> dict[str, Any]:
        mode = str(body.get("mode", "A")).strip().upper()
        if mode == "A":
            payload = self.dispatcher.build_mode_a_one_click(
                task_code=str(body["task_code"]),
                parameters=dict(body.get("parameters") or {}),
            )
        elif mode == "B":
            payload = self.dispatcher.build_mode_b_natural_language(str(body.get("utterance", "")))
        else:
            ordered = [(item["task_code"], dict(item.get("parameters") or {})) for item in body.get("tasks", [])]
            payload = self.dispatcher.build_mode_c_sequence(ordered)

        ros_sent, ros_note = (False, "SKIPPED_NOT_READY")
        if payload.status == "READY" and payload.task_queue:
            ros_sent, ros_note = self.ros_bridge.send_dispatch_async(payload)

        result = {
            "dispatch": payload.to_dict(),
            "forwarded_to_ros2_runtime": ros_sent,
            "bridge_note": ros_note,
        }
        with self._lock:
            self.last_dispatch = result
        return result

    def handle_operator_confirm_request(self, body: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            token = str(body.get("s2_latch_token") or self.operator_gate.active_s2_token or "")
            pre_ok, pre_reason = self.operator_gate.submit_click(token, self.zone_h_status)
        if not pre_ok:
            return {"accepted": False, "reason": pre_reason, "s2_latch_token": token}
        rt_ok, rt_reason = self.ros_bridge.forward_operator_confirm_sync(
            task_id=str(body.get("task_id", "TASK_4_CASSETTE_COLLAB")),
            s2_latch_token=token,
        )
        return {"accepted": rt_ok, "reason": rt_reason, "s2_latch_token": token}

    def get_dashboard_state(self) -> dict[str, Any]:
        with self._lock:
            snap = dict(self.runtime_snapshot)
            zone_h = self.zone_h_status.value
            tok = self.operator_gate.active_s2_token
            last_disp = self.last_dispatch
        return {
            "vllm_online": self.dispatcher.vllm_client.is_healthy(),
            "ros2_bridge_active": self.ros2_active,
            "zone_h_status": zone_h,
            "active_s2_token": tok,
            "runtime": snap,
            "last_dispatch": last_disp,
            "recent_toner_records": self.toner_repo.list_recent(limit=8),
        }

    def close(self) -> None:
        self.ros_bridge.stop()


def create_http_server(app: MissionControlApp, host: str = "0.0.0.0", port: int = 8088) -> ThreadingHTTPServer:
    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_json(self, code: int, payload: dict[str, Any]) -> None:
            encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/api/state":
                self._send_json(200, app.get_dashboard_state())
                return
            if self.path == "/api/events":
                # 10Hz Server-Sent Events (SSE) real-time push stream
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                try:
                    while True:
                        chunk = f"data: {json.dumps(app.get_dashboard_state(), ensure_ascii=False)}\n\n".encode("utf-8")
                        self.wfile.write(chunk)
                        self.wfile.flush()
                        time.sleep(0.10)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    return
            html = FRONTEND_INDEX.read_text(encoding="utf-8").encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            try:
                body = json.loads(raw)
            except json.JSONDecodeError:
                self._send_json(400, {"error": "Invalid JSON"})
                return
            if self.path == "/api/dispatch":
                self._send_json(200, app.handle_dispatch_request(body))
                return
            if self.path == "/api/operator_confirm":
                out = app.handle_operator_confirm_request(body)
                self._send_json(200 if out["accepted"] else 409, out)
                return
            self._send_json(404, {"error": f"Unknown endpoint: {self.path}"})

    return ThreadingHTTPServer((host, port), _Handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run JIKJI Single-Process Control Tower (Web/SSE + ROS 2 + Toner DB).")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8088)
    parser.add_argument("--no-ros2", action="store_true", help="Disable embedded rclpy background bridge")
    args = parser.parse_args(argv)

    app = MissionControlApp(enable_ros2=not args.no_ros2)
    srv = create_http_server(app, host=args.host, port=args.port)
    print(
        f"[control_tower] JIKJI Mission Control UI active on http://{args.host}:{args.port} "
        f"(ros2_embedded={app.ros2_active})",
        flush=True,
    )
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        app.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
