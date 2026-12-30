"""Tier-2 ROS 2 Runtime Node (`30~50Hz`) wrapping `modules.robot_runtime` (ADR-002 + ADR-007 Level 3).

Responsibilities:
  1. Symlink-resolving `PROJECT_ROOT` bootstrap so `ros2 run` / `ros2 launch` works from any working directory
     with zero `--break-system-packages` global Python mutation.
  2. Sole authoritative issuer/verifier (SSOT) of `Task 4` `s2_latch_token` via `Task4DualGateMachine`.
  3. Pre-contact Level 3 Visual Grounding & Tighten-Only Parameterizer latch + Active Backoff Re-Parameterization
     (`<= 2` retries) + real `Task 3-C` Scale 5-Frame VLM-OCR (`<= 2` `1cm` glare-shift retries).
  4. Serves `/jikji/tier1/dispatch_task` (Action) and `/jikji/mission_control/operator_confirm` (Service),
     and streams `10Hz` `/jikji/mission_control/status_stream` (`MissionStatus`) + `/perception/scale_reading`.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import threading
import time
from typing import Any
import numpy as np

# Symlink-aware PROJECT_ROOT bootstrap (`.../team6_JIKJI/modules/robot_runtime/ros2/jikji_runtime_ros/jikji_runtime_ros/runtime_node.py`)
_THIS_FILE = Path(__file__).resolve()
_CANDIDATE_ROOT = _THIS_FILE.parents[5]
if (_CANDIDATE_ROOT / "modules" / "common").is_dir() and str(_CANDIDATE_ROOT) not in sys.path:
    sys.path.insert(0, str(_CANDIDATE_ROOT))

from modules.common.contracts.ontology import load_workcell_ontology  # noqa: E402
from modules.common.contracts.skill_specs import get_subskill_spec  # noqa: E402
from modules.common.contracts.tier1_schemas import (  # noqa: E402
    GroundingAndTuningResponse,
    SceneSafetyStatus,
    SkillRuntimeTuning,
    classify_toner_remaining,
    estimate_toner_remaining_pct,
)
from modules.common.runtime_env.resolver import RuntimeContext, load_runtime_config  # noqa: E402
from modules.common.workcell.zones import TARGET_DEVICE, CoreTaskCode, FrontMutexRegion  # noqa: E402
from modules.robot_runtime.fsm_verifiers.front_zone_mutex import FrontZoneMutex  # noqa: E402
from modules.robot_runtime.fsm_verifiers.task_fsm import (  # noqa: E402
    TASK_SUBSKILL_CHAINS,
    Task4CollabState,
    Task4DualGateMachine,
)
from modules.robot_runtime.macro_motions.macro_executor import MacroMotionExecutor  # noqa: E402
from modules.robot_runtime.micro_skills.skill_runner import MicroSkillRunner  # noqa: E402
from modules.robot_runtime.micro_skills.trt_engine_loader import TrtSubSkillLoader  # noqa: E402
from modules.robot_runtime.perception.detectors.trt_student import TrtDualStudentDetector  # noqa: E402
from modules.robot_runtime.perception.dual_tier_grounder import DualTierVisualGrounder  # noqa: E402
from modules.robot_runtime.ports_and_adapters.hardware_sim.isaacsim_adapter import IsaacSimTwinAdapter  # noqa: E402
from modules.robot_runtime.ports_and_adapters.supervisor_port import (  # noqa: E402
    StandaloneCliPort,
    SupervisorPort,
    create_supervisor_port,
)
from modules.robot_runtime.safety.force_human_guard import HardwareSafetyWrapper  # noqa: E402


class Tier2RuntimeCoordinator:
    """Thread-safe Tier-2 execution coordinator usable both standalone and inside `rclpy` node."""

    def __init__(
        self,
        ctx: RuntimeContext | None = None,
        *,
        supervisor_port: SupervisorPort | None = None,
    ) -> None:
        self.ctx = ctx or load_runtime_config()
        self._lock = threading.RLock()
        self.supervisor_port: SupervisorPort = supervisor_port or StandaloneCliPort()
        self.safety = HardwareSafetyWrapper()
        self.front_mutex = FrontZoneMutex()
        self.macro = MacroMotionExecutor(self.safety, self.front_mutex, sleep_on_settle=False)
        self.trt_loader = TrtSubSkillLoader(self.ctx)
        self.skill_runner = MicroSkillRunner(self.safety)
        self.sim_arm = IsaacSimTwinAdapter(self.ctx.config)

        gp = self.ctx.config.get("grounding_policy", {})
        self.max_active_retries = int(gp.get("max_active_retries", 2))
        self.visual_grounder = DualTierVisualGrounder(
            TrtDualStudentDetector(),
            mode=str(gp.get("mode", "hybrid")),
            yolo_min_confidence=float(gp.get("yolo_min_confidence", 0.65)),
            anchor_envelope_radius_m=float(gp.get("anchor_envelope_radius_mm", 30.0)) / 1000.0,
            patch_radius_px=int(gp.get("depth_patch_radius_px", 3)),
            foreground_quantile=float(gp.get("depth_foreground_quantile", 0.30)),
        )

        debounce = float(self.ctx.config.get("zones", {}).get("Zone_H", {}).get("clear_debounce_sec", 2.0))
        self.task4_gate = Task4DualGateMachine(clear_debounce_sec=debounce)
        self.zone_h_status: SceneSafetyStatus = SceneSafetyStatus.CLEAR
        self.cassette_has_paper: bool = True
        self.active_task: str = "IDLE"
        self.active_subskill: str = "NONE"
        self.last_grounding_tuning: dict[str, Any] | None = None

    def set_zone_h_status(self, status: SceneSafetyStatus, *, cassette_has_paper: bool | None = None) -> None:
        with self._lock:
            self.zone_h_status = status
            self.safety.layer3.update_scene_status(status)
            if cassette_has_paper is not None:
                self.cassette_has_paper = bool(cassette_has_paper)
            self.task4_gate.tick_safety_and_gate(
                dt_sec=0.0,
                zone_h_status=self.zone_h_status,
                cassette_has_paper=self.cassette_has_paper,
            )

    def tick_10hz(self, dt_sec: float = 0.10) -> dict[str, Any]:
        with self._lock:
            self.task4_gate.tick_safety_and_gate(
                dt_sec=dt_sec,
                zone_h_status=self.zone_h_status,
                cassette_has_paper=self.cassette_has_paper,
            )
            return self.status_snapshot()

    def handle_operator_confirm(self, s2_latch_token: str, confirmed: bool = True) -> tuple[bool, str]:
        """Authoritative `Task 4` confirmation check against `Task4DualGateMachine` SSOT."""
        with self._lock:
            if not confirmed:
                return False, "OPERATOR_CONFIRM_FALSE"
            accepted = self.task4_gate.receive_operator_confirm(s2_latch_token, self.zone_h_status)
            if accepted:
                return True, "ACCEPTED_BY_RUNTIME_SSOT_AWAITING_2S_CLEAR"
            return False, f"REJECTED_BY_RUNTIME_SSOT (state={self.task4_gate.state.value}, zone_h={self.zone_h_status.value})"

    def status_snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "host": self.ctx.host,
                "mode": self.ctx.mode,
                "supervisor_port": self.supervisor_port.port_name,
                "grounding_mode": self.visual_grounder.mode.value,
                "active_task": self.active_task,
                "active_subskill": self.active_subskill,
                "front_mutex_owner": self.front_mutex.active_region.value if self.front_mutex.active_region else "UNLOCKED",
                "safety_state": self.zone_h_status.value,
                "s2_latch_token": self.task4_gate.s2_latch_token,
                "task4_state": self.task4_gate.state.value,
                "continuous_clear_sec": round(self.task4_gate.continuous_clear_sec, 2),
                "pose_zyz": self.sim_arm.get_pose(),
                "last_grounding_tuning": self.last_grounding_tuning,
            }

    def _latch_pre_contact_level3(
        self,
        *,
        dispatch_id: str,
        subskill_id: str,
        target_hint: str = "",
        retry_attempt: int,
        failure_context: str,
        roi_image_path: str | None,
        image_b64: str | None,
    ) -> GroundingAndTuningResponse:
        with self._lock:
            first_status = self.zone_h_status
        l3_resp = self.supervisor_port.request_grounding_and_tuning(
            dispatch_id=dispatch_id,
            subskill_id=subskill_id,
            target_hint=target_hint,
            camera_role="d405_gripper",
            retry_attempt=retry_attempt,
            failure_context=failure_context,
            first_line_status=first_status,
            roi_image_path=roi_image_path,
            image_b64=image_b64,
        )
        with self._lock:
            self.last_grounding_tuning = l3_resp.to_dict()
        return l3_resp

    def _execute_scale_ocr_with_glare_retries(
        self,
        *,
        dispatch_id: str,
        slot: str,
        params: dict[str, Any],
    ) -> tuple[bool, dict[str, Any] | None]:
        """Execute `Task 3-C` 5-frame scale VLM-OCR with up to 2 `+1cm` glare-shift retries (`ADR-007`)."""
        primary_paths = params.get("scale_image_paths")
        primary_b64 = params.get("scale_images_b64")
        retry_paths = params.get("retry_scale_image_paths")
        retry_b64 = params.get("retry_scale_images_b64")
        raw_readings = params.get("scale_frame_readings_g")

        refs = self.ctx.config.get("toner_inventory_policy", {}).get("reference_weights_g", {}).get(
            slot, {"empty_g": 395.0, "full_g": 448.0}
        )
        has_live_inputs = bool(primary_paths or primary_b64 or raw_readings)
        if not has_live_inputs:
            default_g = float(
                self.ctx.config.get("toner_inventory_policy", {}).get("measured_current_g", {}).get(slot, 442.9)
            )
            measured_g = float(params.get("simulated_weight_g", default_g))
            pct = estimate_toner_remaining_pct(measured_g, refs["empty_g"], refs["full_g"])
            return True, {
                "toner_slot": slot,
                "vision_ocr_weight_g": measured_g,
                "raw_frame_readings_g": [round(measured_g - 0.1, 1), measured_g, round(measured_g + 0.1, 1), measured_g, measured_g],
                "estimated_remaining_pct": pct,
                "decision": classify_toner_remaining(pct).value,
                "glare_retries_used": 0,
                "engine_backend": "simulated_nominal",
            }

        for attempt in range(3):  # Initial read + up to 2 `+1cm` glare-shift retries
            cur_paths = (retry_paths if (attempt >= 1 and retry_paths) else primary_paths)
            cur_b64 = (retry_b64 if (attempt >= 1 and retry_b64) else primary_b64)
            vote = self.supervisor_port.request_scale_lcd_ocr(
                dispatch_id=dispatch_id,
                toner_slot=slot,
                image_paths=cur_paths,
                images_b64=cur_b64,
                frame_readings_g=raw_readings,
            )
            if vote.get("accepted") and vote.get("consensus_weight_g") is not None:
                measured_g = round(float(vote["consensus_weight_g"]), 1)
                pct = estimate_toner_remaining_pct(measured_g, refs["empty_g"], refs["full_g"])
                frames = [float(x) for x in (vote.get("raw_frame_readings_g") or [measured_g] * 5)]
                return True, {
                    "toner_slot": slot,
                    "vision_ocr_weight_g": measured_g,
                    "raw_frame_readings_g": frames,
                    "estimated_remaining_pct": pct,
                    "decision": classify_toner_remaining(pct).value,
                    "glare_retries_used": attempt,
                    "engine_backend": str(vote.get("engine_backend", "vllm_ocr")),
                }

            if attempt < 2 and vote.get("retry_action") == "GLARE_SHIFT_1CM_RETRY":
                with self._lock:
                    cur_pose = self.sim_arm.get_pose()
                    shifted_pose = list(cur_pose)
                    shifted_pose[1] = round(float(cur_pose[1]) + 0.010, 5)  # +10mm (+1cm) lateral glare shift
                    safe_shift = self.safety.validate_macro_waypoint(cur_pose, shifted_pose)
                    self.sim_arm.move_macro_sync(safe_shift)
                continue
            break

        return False, None

    def execute_single_task_sim(
        self,
        task_code: CoreTaskCode,
        parameters: dict[str, Any] | None = None,
        *,
        dispatch_id: str = "disp_sim",
        auto_wait_task4_timeout_s: float = 0.0,
    ) -> dict[str, Any]:
        """Execute a Core Task through Macro delivery + Level 3 Latch/Retry + Micro safety filter + FrontZoneMutex."""
        params = dict(parameters or {})
        with self._lock:
            self.active_task = task_code.value

        if task_code == CoreTaskCode.TASK_4_CASSETTE_COLLAB:
            with self._lock:
                deliv = self.macro.move_to_anchor("OBS_ZONE_H_STAGE", self.sim_arm.get_pose(), task_owner=task_code.value)
                self.sim_arm.move_macro_sync(deliv["delivered_pose"])
                tok = self.task4_gate.enter_s2_waiting()
            if auto_wait_task4_timeout_s > 0.0:
                deadline = time.monotonic() + auto_wait_task4_timeout_s
                while time.monotonic() < deadline:
                    snap = self.tick_10hz(0.10)
                    if snap["task4_state"] == Task4CollabState.S4_REDOCK_SUBSKILL_4B.value:
                        break
                    time.sleep(0.10)
            with self._lock:
                if self.task4_gate.state != Task4CollabState.S4_REDOCK_SUBSKILL_4B:
                    return {
                        "success": False,
                        "awaiting_operator_confirm": True,
                        "s2_latch_token": tok,
                        "summary": f"Waiting in {self.task4_gate.state.value} (token={tok})",
                    }

        subskill_images: dict[str, str] = dict(params.get("subskill_image_paths") or {})
        subskill_b64: dict[str, str] = dict(params.get("subskill_images_b64") or {})
        force_schedule_map: dict[str, list[float]] = dict(params.get("simulated_force_attempts_n") or {})
        enable_l3 = bool(params.get("enable_level3_grounding", False)) or (
            self.supervisor_port.port_name != "standalone_cli"
        ) or bool(subskill_images or subskill_b64 or force_schedule_map)

        subskills = TASK_SUBSKILL_CHAINS[task_code]
        subskill_telemetry: list[dict[str, Any]] = []
        slot_for_hint = str(params.get("toner_slot", "K"))
        ont = load_workcell_ontology()

        for sid in subskills:
            spec = get_subskill_spec(sid)
            sid_hint = str(params.get("target_hint") or ont.resolve_subskill_part(sid, slot_for_hint).canonical_id)
            with self._lock:
                self.active_subskill = sid
                deliv = self.macro.move_to_anchor(spec.anchor_pose_id, self.sim_arm.get_pose(), task_owner=task_code.value)
                anchor_pose = list(deliv["delivered_pose"])
                self.sim_arm.move_macro_sync(anchor_pose)
                engine = self.trt_loader.load(sid)

            forces_for_sid = list(force_schedule_map.get(sid) or [0.0])
            failure_ctx = str(params.get("initial_failure_context", ""))
            sid_succeeded = False

            for attempt in range(self.max_active_retries + 1):
                latched_tuning: SkillRuntimeTuning | None = None
                if enable_l3 or attempt >= 1:
                    l3_resp = self._latch_pre_contact_level3(
                        dispatch_id=dispatch_id,
                        subskill_id=sid,
                        target_hint=sid_hint,
                        retry_attempt=attempt,
                        failure_context=failure_ctx,
                        roi_image_path=subskill_images.get(sid) or params.get("roi_image_path"),
                        image_b64=subskill_b64.get(sid) or params.get("image_b64"),
                    )
                    if l3_resp.status == "BLOCKED_HUMAN_PRESENT":
                        return {
                            "success": False,
                            "summary": f"HOLD on {sid}: Level 3 blocked due to 1st-line HUMAN_PRESENT",
                            "subskill_telemetry": subskill_telemetry,
                        }
                    latched_tuning = l3_resp.runtime_tuning

                ext_force_n = float(forces_for_sid[min(attempt, len(forces_for_sid) - 1)])
                with self._lock:
                    if latched_tuning is not None:
                        tuned_entry = self.safety.apply_pre_contact_tuning_pose(anchor_pose, latched_tuning)
                        self.sim_arm.move_macro_sync(tuned_entry)
                    obs = np.zeros(spec.low_dim_obs_size, dtype=np.float32)
                    step_res = self.skill_runner.step_once(
                        engine,
                        self.sim_arm.get_pose(),
                        obs,
                        external_force_n=ext_force_n,
                        runtime_tuning=latched_tuning,
                    )
                    safe_cmd = step_res["safe_command"]
                    self.sim_arm.stream_micro_step(safe_cmd["command_pose_zyz"])

                subskill_telemetry.append(
                    {
                        "subskill_id": sid,
                        "attempt": attempt,
                        "status": safe_cmd["status"],
                        "applied_speed_scale": safe_cmd["applied_speed_scale"],
                        "applied_force_limit_scale": safe_cmd["applied_force_limit_scale"],
                        "used_paper_edge_assist": step_res["used_paper_edge_assist"],
                    }
                )

                if safe_cmd["status"] == "OK":
                    sid_succeeded = True
                    break

                # Active Backoff (`10mm TCP -Z` already applied by `filter_micro_step`) -> Re-parameterize on settled backoff!
                failure_ctx = (
                    f"{safe_cmd['status']} (measured_force_n={ext_force_n}, "
                    f"limit_n={safe_cmd['force_limit_n']}, right_lip_contact)"
                )

            if not sid_succeeded:
                return {
                    "success": False,
                    "summary": f"HOLD_RETRY_EXHAUSTED on {sid} after {self.max_active_retries} active Level 3 retries",
                    "subskill_telemetry": subskill_telemetry,
                }

        scale_event: dict[str, Any] | None = None
        if task_code == CoreTaskCode.TASK_3_TONER_WEIGH:
            slot = str(params.get("toner_slot", "K"))
            ocr_ok, scale_event = self._execute_scale_ocr_with_glare_retries(
                dispatch_id=dispatch_id,
                slot=slot,
                params=params,
            )
            if not ocr_ok:
                return {
                    "success": False,
                    "summary": f"HOLD_SCALE_OCR_MANUAL_CONFIRM on slot {slot} after 2 glare-shift retries",
                    "scale_reading": None,
                    "subskill_telemetry": subskill_telemetry,
                }

        with self._lock:
            if self.front_mutex.active_region is not None:
                self.front_mutex.release(FrontMutexRegion(self.front_mutex.active_region), physical_restored_verified=True)
            if task_code == CoreTaskCode.TASK_4_CASSETTE_COLLAB:
                self.task4_gate.state = Task4CollabState.S5_DONE
            home = list(self.ctx.config["home_pose"])
            self.sim_arm.move_macro_sync(home)
            self.active_subskill = "NONE"
            self.active_task = "IDLE"

        return {
            "success": True,
            "summary": f"{task_code.value} completed ({len(subskills)} subskills verified)",
            "scale_reading": scale_event,
            "subskill_telemetry": subskill_telemetry,
        }


def main(args: list[str] | None = None) -> None:
    import rclpy
    from rclpy.action import ActionServer
    from rclpy.callback_groups import ReentrantCallbackGroup
    from rclpy.executors import MultiThreadedExecutor
    from rclpy.node import Node
    from jikji_interfaces.action import DispatchTask
    from jikji_interfaces.msg import MissionStatus, ScaleReading
    from jikji_interfaces.srv import OperatorConfirm

    ctx = load_runtime_config()
    rclpy.init(args=args)
    node = Node("jikji_runtime_node")
    cb_group = ReentrantCallbackGroup()

    sup_mode = os.environ.get("JIKJI_SUPERVISOR_MODE", "control_tower_ros")
    sup_port = create_supervisor_port(
        sup_mode,
        vllm_url=ctx.vllm_url,
        ros_node=node,
        callback_group=cb_group,
    )
    coordinator = Tier2RuntimeCoordinator(ctx=ctx, supervisor_port=sup_port)

    status_pub = node.create_publisher(MissionStatus, "/jikji/mission_control/status_stream", 10)
    scale_pub = node.create_publisher(ScaleReading, "/perception/scale_reading", 10)

    def _on_timer_10hz() -> None:
        snap = coordinator.tick_10hz(0.10)
        msg = MissionStatus()
        msg.stamp = node.get_clock().now().to_msg()
        msg.active_task = snap["active_task"]
        msg.active_subskill = snap["active_subskill"]
        msg.front_mutex_owner = snap["front_mutex_owner"]
        msg.safety_state = snap["safety_state"]
        msg.payload_json = json.dumps(snap, ensure_ascii=False)
        status_pub.publish(msg)

    def _on_operator_confirm(req: OperatorConfirm.Request, res: OperatorConfirm.Response) -> OperatorConfirm.Response:
        ok, reason = coordinator.handle_operator_confirm(req.s2_latch_token, req.operator_refill_confirmed)
        res.accepted = ok
        res.reason = reason
        return res

    def _execute_dispatch_cb(goal_handle: Any) -> DispatchTask.Result:
        req = goal_handle.request
        payload = json.loads(req.dispatch_json) if req.dispatch_json else {}
        queue = payload.get("task_queue") or []
        summaries: list[str] = []
        all_ok = True
        for idx, item in enumerate(queue):
            tc = CoreTaskCode(item["task_code"])
            fb = DispatchTask.Feedback()
            fb.active_subskill = TASK_SUBSKILL_CHAINS[tc][0]
            fb.ps_stage = tc.value
            fb.progress_ratio = float(idx) / max(len(queue), 1)
            goal_handle.publish_feedback(fb)

            wait_s = 15.0 if tc == CoreTaskCode.TASK_4_CASSETTE_COLLAB else 0.0
            out = coordinator.execute_single_task_sim(
                tc,
                item.get("parameters"),
                dispatch_id=req.dispatch_id or "disp_ros2",
                auto_wait_task4_timeout_s=wait_s,
            )
            summaries.append(out["summary"])
            if out.get("scale_reading"):
                sr = out["scale_reading"]
                smsg = ScaleReading()
                smsg.stamp = node.get_clock().now().to_msg()
                smsg.dispatch_id = req.dispatch_id
                smsg.printer_type = TARGET_DEVICE
                smsg.workcell_zone = "Zone_L"
                smsg.toner_slot = sr["toner_slot"]
                smsg.single_arm_level_ok = True
                smsg.raw_frame_readings_g = [float(x) for x in sr["raw_frame_readings_g"][:5]]
                smsg.vision_ocr_weight_g = float(sr["vision_ocr_weight_g"])
                smsg.estimated_remaining_pct = float(sr["estimated_remaining_pct"])
                smsg.decision = sr["decision"]
                scale_pub.publish(smsg)
            if not out["success"]:
                all_ok = False
                break

        goal_handle.succeed()
        result = DispatchTask.Result()
        result.success = all_ok
        result.final_verifier_summary = "; ".join(summaries) if summaries else "EMPTY_QUEUE"
        result.completed_at_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
        return result

    node.create_timer(0.10, _on_timer_10hz, callback_group=cb_group)
    node.create_service(OperatorConfirm, "/jikji/mission_control/operator_confirm", _on_operator_confirm, callback_group=cb_group)
    ActionServer(node, DispatchTask, "/jikji/tier1/dispatch_task", _execute_dispatch_cb, callback_group=cb_group)

    node.get_logger().info(
        f"JIKJI Runtime ROS 2 node active (host={coordinator.ctx.host}, mode={coordinator.ctx.mode}, "
        f"supervisor={sup_port.port_name}, grounding={coordinator.visual_grounder.mode.value}, root={_CANDIDATE_ROOT})"
    )
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
