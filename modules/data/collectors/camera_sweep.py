"""Robot-mounted dual-camera (`E0509` + `D405` + `D455f`) RGB-D sweep & `Zone_L` blue-LCD burst staging helper (`Strategy 05` / `ADR-003`)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path

from modules.common.runtime_env import resolve_data_root
from modules.common.workcell import TARGET_DEVICE, ZoneId


@dataclass
class CameraSweepSessionSpec:
    clip_id: str
    zone_id: ZoneId
    target_name: str
    target_state: str
    lighting_profile: str  # "daylight_50" | "pure_led_30" | "arm_shadow_glare_20"
    camera_id: str = "ALL"  # Unified robot-mounted dual-camera default ("ALL" -> ["d405", "d455f"])
    active_cameras: list[str] = field(default_factory=lambda: ["d405", "d455f"])
    capture_kind: str = "vision_sweep"
    robot_pose_frame: str = "link_6"
    camera_axis_convention: str = "opencv_optical_x_right_y_down_z_fwd"
    d455f_emitter_on: bool = True
    max_exposure_us: int = 9000
    white_balance_k: int = 4700
    duration_sec: float = 20.0
    target_device: str = TARGET_DEVICE


def prepare_sweep_staging_dir(spec: CameraSweepSessionSpec, staging_root: Path | None = None) -> Path:
    """Create standardized `00_local_staging` robot-sweep session folder and write `session_meta.json`."""
    cams = list(spec.active_cameras) if spec.camera_id.upper() == "ALL" else [spec.camera_id]
    if "d455f" in cams and not spec.d455f_emitter_on:
        raise ValueError("D455f has a 750nm IR-Pass filter; d455f_emitter_on MUST be True indoors.")
    root = staging_root or (resolve_data_root() / "00_local_staging")
    date_prefix = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    session_id = f"{date_prefix}_{spec.capture_kind}_{spec.target_name}"
    out_dir = root / session_id
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = {
        **asdict(spec),
        "session_id": session_id,
        "zone_id": spec.zone_id.value,
        "active_cameras": cams,
        "optical_lock_applied": True,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    (out_dir / "session_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_dir
