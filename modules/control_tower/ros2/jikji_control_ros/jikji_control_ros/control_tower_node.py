"""Tier-1 Control Tower ROS 2 Single-Window Bridge (`ADR-002 Gates 4-A & 4-B`).

Can run either embedded in a background thread inside `MissionControlApp` (recommended single-process mode)
or standalone via `ros2 run jikji_control_ros control_tower_node`.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import threading
from typing import Any, Callable

# Symlink-aware PROJECT_ROOT bootstrap (`.../team6_JIKJI/modules/control_tower/ros2/jikji_control_ros/jikji_control_ros/control_tower_node.py`)
_THIS_FILE = Path(__file__).resolve()
_CANDIDATE_ROOT = _THIS_FILE.parents[5]
if (_CANDIDATE_ROOT / "modules" / "common").is_dir() and str(_CANDIDATE_ROOT) not in sys.path:
    sys.path.insert(0, str(_CANDIDATE_ROOT))

from modules.common.contracts.tier1_schemas import DispatchPayload, SceneSafetyStatus  # noqa: E402
from modules.common.runtime_env.resolver import load_runtime_config  # noqa: E402
from modules.common.workcell.zones import ZoneId  # noqa: E402
from modules.control_tower.orchestrator.vllm_client import VllmHttpClient  # noqa: E402
from modules.control_tower.toner_db.remaining_calc import build_toner_weight_record  # noqa: E402
from modules.control_tower.toner_db.repository import TonerWeightRepository  # noqa: E402

DISPATCH_ACTION_TOPIC = "/jikji/tier1/dispatch_task"
EXCEPTION_ADVISORY_SRV = "/jikji/tier1/exception_advisory"
OPERATOR_CONFIRM_SRV = "/jikji/mission_control/operator_confirm"
STATUS_STREAM_TOPIC = "/jikji/mission_control/status_stream"
SCALE_READING_TOPIC = "/perception/scale_reading"


class EmbeddedControlTowerRosBridge:
    """In-process background `rclpy` bridge linking Web UI + Toner DB + vLLM Client to Tier-2 `runtime_node`."""

    def __init__(
        self,
        *,
        vllm_client: VllmHttpClient,
        toner_repo: TonerWeightRepository,
        on_runtime_status: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.vllm_client = vllm_client
        self.toner_repo = toner_repo
        self.on_runtime_status = on_runtime_status
        self.node: Any = None
        self._executor: Any = None
        self._thread: threading.Thread | None = None
        self._dispatch_ac: Any = None
        self._confirm_cli: Any = None
        self._started = False

    @property
    def is_active(self) -> bool:
        return self._started and self.node is not None

    def start_in_background(self) -> bool:
        try:
            import rclpy
            from rclpy.action import ActionClient
            from rclpy.callback_groups import ReentrantCallbackGroup
            from rclpy.executors import MultiThreadedExecutor
            from jikji_interfaces.action import DispatchTask
            from jikji_interfaces.msg import MissionStatus, ScaleReading
            from jikji_interfaces.srv import ExceptionAdvisory, OperatorConfirm
        except ImportError:
            return False

        if not rclpy.ok():
            rclpy.init()

        self.node = rclpy.create_node("jikji_control_tower_node")
        cbg = ReentrantCallbackGroup()

        def _on_status(msg: MissionStatus) -> None:
            try:
                snap = json.loads(msg.payload_json) if msg.payload_json else {}
            except json.JSONDecodeError:
                snap = {}
            snap.setdefault("active_task", msg.active_task)
            snap.setdefault("active_subskill", msg.active_subskill)
            snap.setdefault("front_mutex_owner", msg.front_mutex_owner)
            snap.setdefault("safety_state", msg.safety_state)
            if self.on_runtime_status is not None:
                self.on_runtime_status(snap)

        def _on_scale(msg: ScaleReading) -> None:
            rec = build_toner_weight_record(
                dispatch_id=msg.dispatch_id or "disp_ros2",
                toner_slot=msg.toner_slot or "K",
                vision_ocr_weight_g=float(msg.vision_ocr_weight_g),
                raw_frame_readings_g=[float(x) for x in msg.raw_frame_readings_g],
                voted_frames_valid=len(msg.raw_frame_readings_g),
            )
            self.toner_repo.append_record(rec)

        def _on_exception_srv(req: ExceptionAdvisory.Request, res: ExceptionAdvisory.Response) -> ExceptionAdvisory.Response:
            adv = self.vllm_client.request_advisory(
                dispatch_id=req.dispatch_id,
                active_task=req.active_task,
                trigger_zone=ZoneId(req.trigger_zone or "Zone_H"),
                first_line_status=SceneSafetyStatus(req.trigger_reason or "UNKNOWN_OBJECT_PRESENT"),
                roi_image_path=req.roi_image_path or None,
            )
            res.advisory_decision = adv.advisory_decision.value
            res.recommended_fsm_action = adv.recommended_fsm_action
            res.operator_ui_message = adv.operator_ui_message
            res.applied_frozen_rule_id = adv.applied_frozen_rule_id
            return res

        self.node.create_subscription(MissionStatus, STATUS_STREAM_TOPIC, _on_status, 10, callback_group=cbg)
        self.node.create_subscription(ScaleReading, SCALE_READING_TOPIC, _on_scale, 10, callback_group=cbg)
        self.node.create_service(ExceptionAdvisory, EXCEPTION_ADVISORY_SRV, _on_exception_srv, callback_group=cbg)
        self._dispatch_ac = ActionClient(self.node, DispatchTask, DISPATCH_ACTION_TOPIC, callback_group=cbg)
        self._confirm_cli = self.node.create_client(OperatorConfirm, OPERATOR_CONFIRM_SRV, callback_group=cbg)

        self._executor = MultiThreadedExecutor(num_threads=2)
        self._executor.add_node(self.node)
        self._started = True
        self._thread = threading.Thread(target=self._executor.spin, daemon=True)
        self._thread.start()
        return True

    def send_dispatch_async(self, payload: DispatchPayload) -> tuple[bool, str]:
        if not self.is_active or self._dispatch_ac is None:
            return False, "ROS2_RUNTIME_OFFLINE_QUEUED_LOCALLY"
        from jikji_interfaces.action import DispatchTask

        if not self._dispatch_ac.wait_for_server(timeout_sec=0.8):
            return False, "RUNTIME_ACTION_SERVER_UNREACHABLE"
        goal = DispatchTask.Goal()
        goal.dispatch_id = payload.dispatch_id
        goal.command_mode = payload.command_mode.value
        goal.dispatch_json = json.dumps(payload.to_dict(), ensure_ascii=False)
        self._dispatch_ac.send_goal_async(goal)
        return True, "DISPATCHED_TO_TIER2_RUNTIME"

    def forward_operator_confirm_sync(self, task_id: str, s2_latch_token: str, timeout_sec: float = 1.5) -> tuple[bool, str]:
        if not self.is_active or self._confirm_cli is None:
            return True, "ACCEPTED_STANDALONE_NO_ROS2_SERVER"
        from jikji_interfaces.srv import OperatorConfirm

        if not self._confirm_cli.wait_for_service(timeout_sec=0.6):
            return False, "RUNTIME_OPERATOR_CONFIRM_SERVICE_UNREACHABLE"
        req = OperatorConfirm.Request()
        req.task_id = task_id
        req.s2_latch_token = s2_latch_token
        req.operator_refill_confirmed = True
        req.confirmed_at_stamp = self.node.get_clock().now().to_msg()

        done_evt = threading.Event()
        holder: dict[str, Any] = {}

        def _done_cb(fut: Any) -> None:
            try:
                holder["res"] = fut.result()
            except Exception as exc:  # noqa: BLE001
                holder["err"] = str(exc)
            finally:
                done_evt.set()

        fut = self._confirm_cli.call_async(req)
        fut.add_done_callback(_done_cb)
        if not done_evt.wait(timeout=timeout_sec):
            return False, "RUNTIME_CONFIRM_TIMEOUT"
        if "err" in holder:
            return False, holder["err"]
        res = holder["res"]
        return bool(res.accepted), str(res.reason)

    def stop(self) -> None:
        self._started = False
        if self._executor is not None:
            try:
                self._executor.shutdown(timeout_sec=1.0)
            except Exception:  # noqa: BLE001
                pass
            self._executor = None
        if self.node is not None:
            try:
                self.node.destroy_node()
            except Exception:  # noqa: BLE001
                pass
            self.node = None
        try:
            import rclpy

            if rclpy.ok():
                rclpy.shutdown()
        except Exception:  # noqa: BLE001
            pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None


def main(args: list[str] | None = None) -> None:
    import time as _time

    ctx = load_runtime_config()
    repo = TonerWeightRepository()
    vllm = VllmHttpClient(endpoint_url=ctx.vllm_url)
    bridge = EmbeddedControlTowerRosBridge(vllm_client=vllm, toner_repo=repo)
    if not bridge.start_in_background():
        raise RuntimeError("rclpy / jikji_interfaces not available; source ~/ros2_ws/install/setup.bash first.")
    bridge.node.get_logger().info(
        f"JIKJI Control Tower ROS 2 bridge active (host={ctx.host}, vllm={ctx.vllm_url}, root={_CANDIDATE_ROOT})"
    )
    try:
        while True:
            _time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        bridge.stop()


if __name__ == "__main__":
    main()
