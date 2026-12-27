"""Multi-angle conical RGB-D sweep & Zone_L blue-LCD burst capture prototype (`Strategy 05` Axis 1 & 2)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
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
    camera_id: str         # "d405" | "d455f"
    d455f_emitter_on: bool = True
    max_exposure_us: int = 9000
    white_balance_k: int = 4700
    duration_sec: float = 20.0
    target_device: str = TARGET_DEVICE


def prepare_sweep_staging_dir(spec: CameraSweepSessionSpec, staging_root: Path | None = None) -> Path:
    """Create standardized `00_local_staging` clip folder and write capture metadata."""
    if spec.camera_id == "d455f" and not spec.d455f_emitter_on:
        raise ValueError("D455f has a 750nm IR-Pass filter; d455f_emitter_on MUST be True indoors.")
    root = staging_root or (resolve_data_root() / "00_local_staging" / "vision_sweeps")
    date_prefix = datetime.now(timezone.utc).strftime("%Y%m%d")
    folder_name = f"{date_prefix}_{spec.zone_id.value}_{spec.target_name}_{spec.target_state}_{spec.camera_id}_{spec.clip_id}"
    out_dir = root / folder_name
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = {**asdict(spec), "created_at_utc": datetime.now(timezone.utc).isoformat()}
    (out_dir / "capture_session.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_dir
