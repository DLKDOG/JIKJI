"""Host-specific `.onnx -> artifacts/models/trt_cache/<host>/*.trt` FP16 Engine Loader."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import numpy as np

from modules.common.contracts.skill_specs import SubSkillSpec, get_subskill_spec
from modules.common.runtime_env.resolver import RuntimeContext


@dataclass
class LoadedSubSkillEngine:
    spec: SubSkillSpec
    onnx_path: Path
    trt_cache_path: Path
    using_dryrun_stub: bool = True

    def infer_action(self, low_dim_obs: np.ndarray, rgbd_crop: np.ndarray | None = None) -> np.ndarray:
        obs = np.asarray(low_dim_obs, dtype=np.float32).reshape(-1)
        if obs.size != self.spec.low_dim_obs_size:
            raise ValueError(
                f"{self.spec.stem_name} expected low_dim_obs_size={self.spec.low_dim_obs_size}, got {obs.size}"
            )
        if self.spec.visuomotor_hwc is not None and rgbd_crop is not None:
            if tuple(rgbd_crop.shape) != self.spec.visuomotor_hwc:
                raise ValueError(
                    f"{self.spec.stem_name} expected RGB-D shape {self.spec.visuomotor_hwc}, got {rgbd_crop.shape}"
                )
        # Prototype zero-residual action stub when `.trt` binary is not yet compiled on host
        return np.zeros(self.spec.action_dim, dtype=np.float64)


class TrtSubSkillLoader:
    """Resolves shipped `.onnx` in `models/releases/subskills/` and host-local `.trt` cache path."""

    def __init__(self, runtime_ctx: RuntimeContext) -> None:
        self.ctx = runtime_ctx

    def load(self, subskill_id: str) -> LoadedSubSkillEngine:
        spec = get_subskill_spec(subskill_id)
        onnx_path = self.ctx.releases_dir / "subskills" / spec.stem_name / spec.onnx_filename
        self.ctx.trt_cache_dir.mkdir(parents=True, exist_ok=True)
        trt_path = self.ctx.trt_cache_dir / spec.trt_filename
        return LoadedSubSkillEngine(
            spec=spec,
            onnx_path=onnx_path,
            trt_cache_path=trt_path,
            using_dryrun_stub=not trt_path.exists(),
        )
