"""Isaac Sim 6.2 Full Workcell Digital Twin & 100-Episode Seam-Chaining Collision Auditor.

STRICT RULE (AGENTS.md #3):
Uses ONLY Isaac Sim 6.2 APIs (`isaacsim.SimulationApp`, `isaacsim.core.experimental.prims`,
`isaacsim.core.simulation_manager.SimulationManager`). Never imports deprecated `omni.isaac.*`.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import time
import yaml

from modules.common.runtime_env import resolve_project_path
from modules.common.workcell import DEFAULT_LINK6_SPHERES


@dataclass
class TwinCollisionAuditSummary:
    episodes_run: int
    chained_success_count: int
    camera_sphere_collisions: int
    min_d455f_clearance_mm: float

    @property
    def release_gate_passed(self) -> bool:
        if self.episodes_run <= 0:
            return False
        success_rate = self.chained_success_count / float(self.episodes_run)
        return success_rate >= 0.95 and self.camera_sphere_collisions == 0


class JikjiWorkcellTwinRunner:
    """Isaac Sim 6.2 full 5-zone workcell runner for `--mode sim` integration rehearsal."""

    def __init__(self, sim_cfg: dict, app=None) -> None:
        self.sim_cfg = sim_cfg
        self.scene_usd_path: Path = resolve_project_path(sim_cfg["scene_usd"])
        self.registry_path: Path = resolve_project_path(sim_cfg["usd_registry_yaml"])
        self.registry = yaml.safe_load(self.registry_path.read_text(encoding="utf-8")) or {}
        self.headless = bool(sim_cfg.get("headless", True))
        self.physics_dt = float(sim_cfg.get("physics_dt", 1.0 / 120.0))
        self.registered_spheres = DEFAULT_LINK6_SPHERES
        self.app = app
        self.stage = None

    def start(self) -> None:
        if not self.scene_usd_path.exists():
            raise FileNotFoundError(
                f"Workcell USD not found at {self.scene_usd_path}. "
                "Download from Google Drive `06_시뮬레이션_디지털트윈_USD/` into `modules/simulation/usd/`."
            )
        if self.app is None:
            from isaacsim import SimulationApp

            self.app = SimulationApp({"headless": self.headless})
        self._enable_ext("isaacsim.core.experimental.prims")
        self._enable_ext("isaacsim.core.simulation_manager")
        self.stage = self._open_stage(str(self.scene_usd_path))

    def _enable_ext(self, ext_name: str) -> None:
        import omni.kit.app

        mgr = omni.kit.app.get_app().get_extension_manager()
        if not mgr.is_extension_enabled(ext_name):
            mgr.set_extension_enabled_immediate(ext_name, True)

    def _open_stage(self, usd_path: str, settle_updates: int = 20, max_updates: int = 3000):
        import omni.usd

        ctx = omni.usd.get_context()
        if not ctx.open_stage(usd_path):
            raise RuntimeError(f"Failed to open USD stage: {usd_path}")
        for i in range(max_updates):
            self.app.update()
            if i >= settle_updates and ctx.get_stage_loading_status()[2] == 0:
                break
        time.sleep(0.05)
        return ctx.get_stage()

    def close(self) -> None:
        if self.app is not None:
            self.app.close()
            self.app = None
