"""[Safety Layer 2] `1mm` SE(3) SLERP workspace interpolation & `T_link6_tcp (19.8cm)` inverse-mapped `8mm` sphere clearance guard."""
from __future__ import annotations

import math
from typing import Any, Sequence
import numpy as np

from modules.common.math3d.transforms import pose_zyz_to_se3, rpy_rad_to_matrix, se3_interpolate, se3_inverse
from modules.common.workcell.collision_spec import DEFAULT_LINK6_SPHERES, min_sphere_plane_clearance_m


class WorkspaceViolationError(RuntimeError):
    """Raised when a proposed robot motion violates workspace boundaries or 8mm camera sphere clearance."""


def build_link6_to_tcp_se3(pose_flange_xyzrpy_m_rad: Sequence[float] = (0.0, 0.0, 0.198, 0.0, 0.0, 0.0)) -> np.ndarray:
    t = np.eye(4, dtype=np.float64)
    t[:3, :3] = rpy_rad_to_matrix(
        float(pose_flange_xyzrpy_m_rad[3]),
        float(pose_flange_xyzrpy_m_rad[4]),
        float(pose_flange_xyzrpy_m_rad[5]),
    )
    t[:3, 3] = [
        float(pose_flange_xyzrpy_m_rad[0]),
        float(pose_flange_xyzrpy_m_rad[1]),
        float(pose_flange_xyzrpy_m_rad[2]),
    ]
    return t


class WorkspaceAndSphereGuard:
    def __init__(
        self,
        safety_cfg: dict[str, Any] | None = None,
        workspace_cfg: dict[str, Any] | None = None,
        tcp_flange_xyzrpy_m_rad: Sequence[float] = (0.0, 0.0, 0.198, 0.0, 0.0, 0.0),
    ) -> None:
        ws = workspace_cfg or {"x": [-0.20, 0.90], "y": [-0.70, 0.70], "z": [-0.015, 0.75], "table_top_z": 0.0}
        sf = safety_cfg or {}
        self.x_bounds = (float(ws["x"][0]), float(ws["x"][1]))
        self.y_bounds = (float(ws["y"][0]), float(ws["y"][1]))
        self.z_bounds = (float(ws["z"][0]), float(ws["z"][1]))
        self.table_top_z = float(ws.get("table_top_z", 0.0))
        self.interp_step_m = float(sf.get("interp_step_m", 0.001))
        self.min_flange_radius_m = float(sf.get("min_flange_radius_m", 0.180))
        self.flange_keepout_z_max_m = float(sf.get("flange_keepout_z_max_m", 0.120))
        self.min_sphere_clearance_m = float(sf.get("min_sphere_clearance_cutoff_m", 0.008))
        # ADR-002 Gate 5-A: Exact Link-6 <- TCP inverse rigid-body offset (-0.198m along tool Z)
        self.t_link6_tcp = build_link6_to_tcp_se3(tcp_flange_xyzrpy_m_rad)
        self.t_tcp_link6 = se3_inverse(self.t_link6_tcp)

    def tcp_se3_to_link6_se3(self, t_base_tcp: np.ndarray) -> np.ndarray:
        """Compute `T_base_link6 = T_base_tcp @ inv(T_link6_tcp)` so Link-6 spheres sit at true wrist location."""
        return np.asarray(t_base_tcp, dtype=np.float64) @ self.t_tcp_link6

    def check_tcp_and_flange_se3(self, t_base_tcp: np.ndarray) -> np.ndarray:
        """Validate TCP workspace box AND actual Link-6 flange base-cylinder keepout; return `t_base_link6`."""
        x, y, z = float(t_base_tcp[0, 3]), float(t_base_tcp[1, 3]), float(t_base_tcp[2, 3])
        if not (self.x_bounds[0] <= x <= self.x_bounds[1]):
            raise WorkspaceViolationError(f"TCP X={x:.4f}m outside workspace {self.x_bounds}")
        if not (self.y_bounds[0] <= y <= self.y_bounds[1]):
            raise WorkspaceViolationError(f"TCP Y={y:.4f}m outside workspace {self.y_bounds}")
        if not (self.z_bounds[0] <= z <= self.z_bounds[1]):
            raise WorkspaceViolationError(f"TCP Z={z:.4f}m outside workspace {self.z_bounds}")

        t_base_link6 = self.tcp_se3_to_link6_se3(t_base_tcp)
        fx, fy, fz = float(t_base_link6[0, 3]), float(t_base_link6[1, 3]), float(t_base_link6[2, 3])
        if fz <= self.flange_keepout_z_max_m and math.hypot(fx, fy) < self.min_flange_radius_m:
            raise WorkspaceViolationError(
                f"Flange base cylinder keepout violated: r_flange={math.hypot(fx, fy):.3f}m < "
                f"{self.min_flange_radius_m}m at z_flange={fz:.3f}m"
            )
        return t_base_link6

    def check_point(self, pose_zyz: Sequence[float]) -> None:
        self.check_tcp_and_flange_se3(pose_zyz_to_se3(pose_zyz))

    def check_segment_1mm(
        self,
        start_pose_zyz: Sequence[float],
        end_pose_zyz: Sequence[float],
        *,
        keepout_planes: Sequence[tuple[Sequence[float], float]] = (),
    ) -> None:
        t0 = pose_zyz_to_se3(start_pose_zyz)
        t1 = pose_zyz_to_se3(end_pose_zyz)
        dist = float(np.linalg.norm(t1[:3, 3] - t0[:3, 3]))
        n_steps = max(1, math.ceil(dist / max(self.interp_step_m, 1e-4)))
        for idx in range(1, n_steps + 1):
            alpha = idx / n_steps
            t_tcp_interp = se3_interpolate(t0, t1, alpha)
            t_link6_interp = self.check_tcp_and_flange_se3(t_tcp_interp)
            if keepout_planes:
                for normal, d_m in keepout_planes:
                    clearance = min_sphere_plane_clearance_m(t_link6_interp, normal, d_m, DEFAULT_LINK6_SPHERES)
                    if clearance < self.min_sphere_clearance_m:
                        raise WorkspaceViolationError(
                            f"D455f/D405 Link-6 sphere clearance {clearance*1000:.1f}mm < "
                            f"{self.min_sphere_clearance_m*1000:.1f}mm cutoff!"
                        )
