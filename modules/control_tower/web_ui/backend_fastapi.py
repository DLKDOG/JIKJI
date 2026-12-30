"""JIKJI Mission Control Single-Process Web/SSE + Embedded ROS 2 Control Tower (`ADR-002`, `ADR-007`, `ADR-008`).

Zero external web dependencies (`stdlib ThreadingHTTPServer` + `10Hz` Server-Sent Events `/api/events` + REST `POST`),
including `Gate 7` unspecified toner color confirmation with configurable auto-proceed (`Y -> M -> C -> K`) timer.
"""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import time
from typing import Any

from modules.common.contracts.ontology import load_workcell_ontology
from modules.common.contracts.tier1_schemas import (
    CommandMode,
    DispatchPayload,
    SceneSafetyStatus,
    TaskQueueItem,
)
from modules.common.runtime_env.resolver import load_runtime_config
from modules.common.workcell.zones import CoreTaskCode, TARGET_DEVICE, TARGET_DEVICE_DISPLAY_NAME
from modules.control_tower.orchestrator.dispatch_manager import DispatchManager
from modules.control_tower.orchestrator.operator_gate import OperatorConfirmGate
from modules.control_tower.orchestrator.vllm_client import VllmHttpClient
from modules.control_tower.ros2.jikji_control_ros.jikji_control_ros.control_tower_node import (
    EmbeddedControlTowerRosBridge,
)
from modules.control_tower.toner_db.repository import TonerWeightRepository

FRONTEND_INDEX = Path(__file__).resolve().parent / "frontend" / "index.html"


class MissionControlApp:
    """Single-process Tier-1 Control Tower core (`HP Color Laser MFP 179 series`)."""

    def __init__(
        self,
        db_dir: Path | None = None,
        *,
        enable_ros2: bool = False,
        vllm_url: str | None = None,
        unspec_toner_timeout_sec: float | None = None,
    ) -> None:
        self._lock = threading.RLock()
        ctx = load_runtime_config()
        ont = load_workcell_ontology()
        self.ontology = ont
        self.unspec_toner_timeout_sec = (
            float(unspec_toner_timeout_sec)
            if unspec_toner_timeout_sec is not None
            else float(ont.unspec_confirm_timeout_sec)
        )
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
        self.last_grounding_tuning: dict[str, Any] | None = None
        self._pending_toner_confirm: dict[str, Any] | None = None
        self._pending_toner_timer: threading.Timer | None = None

        self.ros_bridge = EmbeddedControlTowerRosBridge(
            vllm_client=client,
            toner_repo=self.toner_repo,
            on_runtime_status=self.ingest_runtime_status,
            on_grounding_tuning=self.ingest_grounding_tuning,
        )
        self.ros2_active = self.ros_bridge.start_in_background() if enable_ros2 else False

    def _cancel_pending_toner_timer_locked(self) -> None:
        if self._pending_toner_timer is not None:
            self._pending_toner_timer.cancel()
            self._pending_toner_timer = None

    def _build_ready_toner_payload(
        self,
        dispatch_id: str,
        slots: list[str],
        source_utterance: str,
    ) -> DispatchPayload:
        items = [
            TaskQueueItem(task_code=CoreTaskCode.TASK_3_TONER_WEIGH, parameters={"toner_slot": s})
            for s in slots
        ]
        mode = CommandMode.MULTI_JOB_SEQUENCE if len(items) > 1 else CommandMode.NATURAL_LANGUAGE_ROUTED
        return DispatchPayload(
            dispatch_id=dispatch_id,
            command_mode=mode,
            task_queue=items,
            source_utterance=source_utterance,
            status="READY",
        )

    def _on_unspec_toner_timeout(self, dispatch_id: str) -> None:
        """ADR-008 Gate 7: If operator gives no slot answer within timeout, auto-measure all 4 toners in Y->M->C->K order."""
        with self._lock:
            pending = self._pending_toner_confirm
            if pending is None or pending.get("dispatch_id") != dispatch_id:
                return
            slots = list(pending["auto_order"])
            utterance = str(pending.get("source_utterance", "AUTO_YMCK_TIMEOUT"))
            self._pending_toner_confirm = None
            self._pending_toner_timer = None

        payload = self._build_ready_toner_payload(dispatch_id, slots, utterance)
        ros_sent, ros_note = self.ros_bridge.send_dispatch_async(payload)
        with self._lock:
            self.last_dispatch = {
                "dispatch": payload.to_dict(),
                "forwarded_to_ros2_runtime": ros_sent,
                "bridge_note": ros_note,
                "auto_triggered_ymck_after_timeout": True,
            }

    def handle_toner_slot_confirm_request(self, body: dict[str, Any]) -> dict[str, Any]:
        choice = str(body.get("choice", "ALL_YMCK")).strip().upper()
        with self._lock:
            pending = self._pending_toner_confirm
            if pending is None:
                return {"accepted": False, "reason": "NO_PENDING_TONER_CONFIRM"}
            did = str(pending["dispatch_id"])
            utterance = str(pending.get("source_utterance", ""))
            auto_order = list(pending["auto_order"])
            self._cancel_pending_toner_timer_locked()
            self._pending_toner_confirm = None

        if choice == "CANCEL":
            res = {"accepted": True, "choice": "CANCEL", "dispatch_id": did, "status": "CANCELLED_BY_OPERATOR"}
            with self._lock:
                self.last_dispatch = res
            return res

        slots = auto_order if choice in ("ALL", "ALL_YMCK") else ([choice] if choice in ("Y", "M", "C", "K") else auto_order)
        payload = self._build_ready_toner_payload(did, slots, utterance)
        ros_sent, ros_note = self.ros_bridge.send_dispatch_async(payload)
        out = {
            "accepted": True,
            "choice": choice,
            "selected_slots": slots,
            "dispatch": payload.to_dict(),
            "forwarded_to_ros2_runtime": ros_sent,
            "bridge_note": ros_note,
        }
        with self._lock:
            self.last_dispatch = out
        return out

    def ingest_runtime_status(self, snap: dict[str, Any]) -> None:
        """Ingest `10Hz MissionStatus` from `Robot Runtime` (including authoritative `s2_latch_token` SSOT)."""
        with self._lock:
            self.runtime_snapshot = dict(snap)
            if isinstance(snap.get("last_grounding_tuning"), dict):
                self.last_grounding_tuning = dict(snap["last_grounding_tuning"])
            raw_safety = str(snap.get("safety_state", "CLEAR"))
            try:
                self.zone_h_status = SceneSafetyStatus(raw_safety)
            except ValueError:
                self.zone_h_status = SceneSafetyStatus.CLEAR
            self.operator_gate.sync_from_runtime_ssot(snap.get("s2_latch_token"), self.zone_h_status)

    def ingest_grounding_tuning(self, l3_dict: dict[str, Any]) -> None:
        with self._lock:
            self.last_grounding_tuning = dict(l3_dict)

    def handle_grounding_preview_request(self, body: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            first_status = self.zone_h_status
        l3 = self.dispatcher.vllm_client.request_grounding_and_tuning(
            dispatch_id=str(body.get("dispatch_id", "disp_preview")),
            subskill_id=str(body.get("subskill_id", "3-D")),
            target_hint=str(body.get("target_hint", "")),
            camera_role=str(body.get("camera_role", "d405_gripper")),
            retry_attempt=int(body.get("retry_attempt", 0)),
            failure_context=str(body.get("failure_context", "")),
            first_line_status=first_status,
            roi_image_path=body.get("roi_image_path") or body.get("image_path"),
            image_b64=body.get("image_b64"),
        )
        out = l3.to_dict()
        self.ingest_grounding_tuning(out)
        return out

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

        if payload.status == "PENDING_TONER_SLOT_CONFIRM":
            order_list = list(self.ontology.canonical_full_toner_order)
            now = time.monotonic()
            with self._lock:
                self._cancel_pending_toner_timer_locked()
                self._pending_toner_confirm = {
                    "dispatch_id": payload.dispatch_id,
                    "source_utterance": payload.source_utterance,
                    "auto_order": order_list,
                    "timeout_sec": self.unspec_toner_timeout_sec,
                    "deadline_monotonic": now + self.unspec_toner_timeout_sec,
                    "prompt_ko": (
                        f"특정 토너 색상이 지정되지 않았습니다. 색상을 선택하거나 응답하지 않으면 "
                        f"{self.unspec_toner_timeout_sec:.0f}초 후 {' → '.join(order_list)} 순서로 4색 전체를 측정합니다."
                    ),
                }
                timer = threading.Timer(self.unspec_toner_timeout_sec, self._on_unspec_toner_timeout, args=(payload.dispatch_id,))
                timer.daemon = True
                self._pending_toner_timer = timer
                timer.start()

            result = {
                "dispatch": payload.to_dict(),
                "forwarded_to_ros2_runtime": False,
                "awaiting_toner_slot_confirm": True,
                "auto_ymck_timeout_sec": self.unspec_toner_timeout_sec,
                "auto_order": order_list,
                "bridge_note": "AWAITING_TONER_SLOT_CONFIRM_OR_AUTO_YMCK",
            }
            with self._lock:
                self.last_dispatch = result
            return result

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
            last_l3 = self.last_grounding_tuning
            pending_view: dict[str, Any] | None = None
            if self._pending_toner_confirm is not None:
                rem = max(0.0, float(self._pending_toner_confirm["deadline_monotonic"]) - time.monotonic())
                pending_view = {
                    "dispatch_id": self._pending_toner_confirm["dispatch_id"],
                    "auto_order": self._pending_toner_confirm["auto_order"],
                    "remaining_sec": round(rem, 1),
                    "prompt_ko": self._pending_toner_confirm["prompt_ko"],
                }
        return {
            "target_device": TARGET_DEVICE,
            "target_device_display_name": TARGET_DEVICE_DISPLAY_NAME,
            "vllm_online": self.dispatcher.vllm_client.is_healthy(),
            "ros2_bridge_active": self.ros2_active,
            "zone_h_status": zone_h,
            "active_s2_token": tok,
            "pending_toner_confirm": pending_view,
            "runtime": snap,
            "last_dispatch": last_disp,
            "last_grounding_tuning": last_l3,
            "recent_toner_records": self.toner_repo.list_recent(limit=8),
        }

    def close(self) -> None:
        with self._lock:
            self._cancel_pending_toner_timer_locked()
            self._pending_toner_confirm = None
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
            if self.path == "/api/toner_slot_confirm":
                out = app.handle_toner_slot_confirm_request(body)
                self._send_json(200 if out.get("accepted") else 409, out)
                return
            if self.path == "/api/ground_preview":
                self._send_json(200, app.handle_grounding_preview_request(body))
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
        f"(device={TARGET_DEVICE_DISPLAY_NAME}, ros2_embedded={app.ros2_active})",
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
