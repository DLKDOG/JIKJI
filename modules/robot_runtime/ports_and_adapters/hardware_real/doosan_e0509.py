"""Doosan E0509 ROS 2 Jazzy Native `dsr_msgs2` Service Adapter (`[m, deg]` <-> `[mm, deg]`)."""
from __future__ import annotations

import logging
from typing import Any, Sequence

log = logging.getLogger(__name__)

DR_BASE = 0
DR_MV_MOD_ABS = 0
DR_QSTOP = 1
ROBOT_MODE_AUTONOMOUS = 1


def pose_m_to_mm(pose_m_zyz_deg: Sequence[float]) -> list[float]:
    return [
        float(pose_m_zyz_deg[0]) * 1000.0,
        float(pose_m_zyz_deg[1]) * 1000.0,
        float(pose_m_zyz_deg[2]) * 1000.0,
        float(pose_m_zyz_deg[3]),
        float(pose_m_zyz_deg[4]),
        float(pose_m_zyz_deg[5]),
    ]


def pose_mm_to_m(pose_mm_zyz_deg: Sequence[float]) -> list[float]:
    return [
        float(pose_mm_zyz_deg[0]) / 1000.0,
        float(pose_mm_zyz_deg[1]) / 1000.0,
        float(pose_mm_zyz_deg[2]) / 1000.0,
        float(pose_mm_zyz_deg[3]),
        float(pose_mm_zyz_deg[4]),
        float(pose_mm_zyz_deg[5]),
    ]


class DoosanE0509Adapter:
    """Direct `rclpy` client for `/{namespace}/dsr_controller2/...` on ROS 2 Jazzy."""

    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.rc = cfg.get("robot", {})
        self.node = None
        self.rclpy = None
        self._cli: dict[str, Any] = {}
        self._srv_types: dict[str, Any] = {}
        self._vel_scale = float(self.rc.get("vel_scale", 1.0))
        self._acc_ratio = float(self.rc.get("acc_ratio", 2.0))
        self._rot_vel = float(self.rc.get("rot_vel_degps", 45.0))

    def connect(self, autonomous: bool = True) -> None:
        import rclpy
        from dsr_msgs2.srv import GetCurrentPosx, MoveLine, MoveStop, ServoOff, SetRobotMode

        self.rclpy = rclpy
        if not rclpy.ok():
            rclpy.init()
        ns = self.rc.get("namespace", "dsr01")
        self._srv_types = {
            "GetCurrentPosx": GetCurrentPosx,
            "MoveLine": MoveLine,
            "MoveStop": MoveStop,
            "ServoOff": ServoOff,
            "SetRobotMode": SetRobotMode,
        }
        self.node = rclpy.create_node("jikji_doosan_e0509_adapter")
        pfx = f"/{ns}/dsr_controller2"
        self._cli = {
            "posx": self.node.create_client(GetCurrentPosx, f"{pfx}/aux_control/get_current_posx"),
            "movel": self.node.create_client(MoveLine, f"{pfx}/motion/move_line"),
            "stop": self.node.create_client(MoveStop, f"{pfx}/motion/move_stop"),
            "servo_off": self.node.create_client(ServoOff, f"{pfx}/system/servo_off"),
            "set_mode": self.node.create_client(SetRobotMode, f"{pfx}/system/set_robot_mode"),
        }
        if autonomous:
            req = SetRobotMode.Request()
            req.robot_mode = ROBOT_MODE_AUTONOMOUS
            self._call("set_mode", req, timeout_sec=5.0)

    def _call(self, key: str, req: Any, timeout_sec: float = 30.0) -> Any:
        cli = self._cli[key]
        if not cli.wait_for_service(timeout_sec=3.0):
            raise RuntimeError(f"Doosan service unavailable: {cli.srv_name}")
        fut = cli.call_async(req)
        self.rclpy.spin_until_future_complete(self.node, fut, timeout_sec=timeout_sec)
        if not fut.done():
            raise TimeoutError(f"Doosan service timed out ({timeout_sec}s): {cli.srv_name}")
        return fut.result()

    def get_pose(self) -> list[float]:
        req = self._srv_types["GetCurrentPosx"].Request()
        req.ref = DR_BASE
        res = self._call("posx", req, timeout_sec=3.0)
        return pose_mm_to_m(res.task_pos_info[0].data[:6])

    def move_to(self, pose_m_zyz_deg: Sequence[float], speed_mps: float = 0.10) -> bool:
        v_mmps = max(float(speed_mps) * self._vel_scale * 1000.0, 1.0)
        req = self._srv_types["MoveLine"].Request()
        req.pos = pose_m_to_mm(pose_m_zyz_deg)
        req.vel = [v_mmps, self._rot_vel]
        req.acc = [v_mmps * self._acc_ratio, self._rot_vel * self._acc_ratio]
        req.time = 0.0
        req.radius = 0.0
        req.ref = DR_BASE
        req.mode = DR_MV_MOD_ABS
        req.blend_type = 0
        req.sync_type = 0
        res = self._call("movel", req, timeout_sec=45.0)
        return bool(res and res.success)

    def stop(self) -> None:
        if self.node is not None and "stop" in self._cli:
            req = self._srv_types["MoveStop"].Request()
            req.stop_mode = DR_QSTOP
            self._call("stop", req, timeout_sec=3.0)

    def close(self) -> None:
        if self.node is not None:
            self.node.destroy_node()
            self.node = None
