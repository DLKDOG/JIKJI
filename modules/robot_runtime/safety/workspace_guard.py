"""[Safety Layer 2] `1mm` segment workspace interpolation & `8mm` Link-6 camera sphere clearance guard."""
from __future__ import annotations

import math
from typing import Any, Sequence
import numpy as np

from modules.common.math3d.transforms import pose_zyz_to_se3
from modules.common.workcell.collision_spec import DEFAULT_LINK6_SPHERES, min_sphere_plane_clearance_m


class WorkspaceViolationError(RuntimeError):
    """Raised when a proposed robot motion violates workspace boundaries or 8mm camera sphere clearance."""


class WorkspaceAndSphereGuard:
    def __init__(self, safety_cfg: dict[str, Any] | None = None, workspace_cfg: dict[str, Any] | None = None) -> None:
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

    def check_point(self, pose_zyz: Sequence[float]) -> None:
        x, y, z = float(pose_zyz[0]), float(pose_zyz[1]), float(pose_zyz[2])
        if not (self.x_bounds[0] <= x <= self.x_bounds[1]):
            raise WorkspaceViolationError(f"X={x:.4f}m outside workspace {self.x_bounds}")
        if not (self.y_bounds[0] <= y <= self.y_bounds[1]):
            raise WorkspaceViolationError(f"Y={y:.4f}m outside workspace {self.y_bounds}")
        if not (self.z_bounds[0] <= z <= self.z_bounds[1]):
            raise WorkspaceViolationError(f"Z={z:.4f}m outside workspace {self.z_bounds}")
        if z <= self.flange_keepout_z_max_m and math.hypot(x, y) < self.min_flange_radius_m:
            raise WorkspaceViolationError(
                f"Base cylinder keepout violated: r={math.hypot(x, y):.3f}m < {self.min_flange_radius_m}m at z={z:.3f}m"
            )

    def check_segment_1mm(
        self,
        start_pose_zyz: Sequence[float],
        end_pose_zyz: Sequence[float],
        *,
        keepout_planes: Sequence[tuple[Sequence[float], float]] = (),
    ) -> None:
        p0 = np.asarray(start_pose_zyz, dtype=np.float64)
        p1 = np.asarray(end_pose_zyz, dtype=np.float64)
        dist = float(np.linalg.norm(p1[:3] - p0[:3]))
        n_steps = max(1, math.ceil(dist / max(self.interp_step_m, 1e-4)))
        for idx in range(1, n_steps + 1):
            alpha = idx / n_steps
            interp = (1.0 - alpha) * p0 + alpha * p1
            self.check_point(interp)
            if keepout_planes:
                se3 = pose_zyz_to_se3(interp)
                for normal, d_m in keepout_planes:
                    clearance = min_sphere_plane_clearance_m(se3, normal, d_m, DEFAULT_LINK6_SPHERES)
                    if clearance < self.min_sphere_clearance_m:
                        raise WorkspaceViolationError(
                            f"D455f/D405 sphere clearance {clearance*1000:.1f}mm < {self.min_sphere_clearance_m*1000:.1f}mm cutoff!"
                        )
