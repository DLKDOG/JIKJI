"""Data Pool & Micro-Seed Manifest Schemas with Progressive Data Integrity (`Permissive First`).

IMPORTANT INVARIANT (AGENTS.md Rule #6):
Default `strict=False` (`qc_mode="permissive"`): never hard-blocks early bring-up or small-sample
experiments; emits structured warning strings instead. Transition to `strict=True` happens ONLY
after explicit user agreement when dataset volume and maturity rise.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from modules.common.workcell.zones import TARGET_DEVICE


class QCMode(StrEnum):
    PERMISSIVE = "permissive"  # Default: warn_only, zero rejection
    STRICT = "strict"          # Activated ONLY upon explicit user agreement


@dataclass
class MicroSeedManifest:
    subskill_id: str
    anchor_pose_id: str
    sampling_hz: int = 50
    dataset_schema: str = "jikji_micro_seed_v1.0"
    target_device: str = TARGET_DEVICE
    approach_keypose_rdp_mm: float = 3.0
    contact_raw_uncompressed_hz: int = 50
    motion_active_trimmed: bool = False
    part_aruco_markers_visible_in_d405: bool = False
    files: dict[str, str] = field(default_factory=dict)


@dataclass
class DataPoolBundleManifest:
    bundle_id: str
    pool_domain: str  # "01_객체인식_및_저울OCR" | "02_로봇모션_및_주행로그" | "03_공통_물리실측_및_HandEye"
    contributor_host: str
    created_at_iso: str
    included_assets: list[str] = field(default_factory=list)
    qc_stage: str = "raw"  # "raw" | "curated"
    notes: str = ""


@dataclass
class RawCaptureSessionManifest:
    """Single Folder Handoff Contract between `robo_pendant` capture and `team6_JIKJI` processing (ADR-003)."""

    session_id: str
    capture_kind: str = "vision_sweep"  # "vision_sweep" | "scale_lcd_burst" | "exception_scene" | "contact_50hz"
    zone_id: str = "Zone_C"
    target_name: str = "unknown_target"
    target_state: str = "nominal"
    active_cameras: list[str] = field(default_factory=lambda: ["d405"])
    camera_axis_convention: str = "opencv_optical_x_right_y_down_z_fwd"
    robot_pose_frame: str = "link_6"
    optical_lock_applied: bool = True
    gt_weight_g: float | None = None
    expected_vllm_decision: str | None = None
    first_line_safety_status: str | None = None
    subskill_id: str | None = None
    target_device: str = TARGET_DEVICE
    notes: str = ""


def parse_raw_capture_session_manifest(
    payload: dict[str, Any],
    *,
    strict: bool = False,
) -> tuple[RawCaptureSessionManifest, list[str]]:
    """Parse `session_meta.json` (or legacy `capture_session.json`) in Permissive-First mode."""
    warnings: list[str] = []
    session_id = str(payload.get("session_id") or payload.get("clip_id") or "unnamed_session")
    capture_kind = str(payload.get("capture_kind") or "vision_sweep")

    cams_raw = payload.get("active_cameras")
    if isinstance(cams_raw, list) and cams_raw:
        cams = [str(c) for c in cams_raw]
    elif payload.get("camera_id"):
        cams = [str(payload["camera_id"])]
    else:
        cams = ["d405"]
        warnings.append("No active_cameras specified in session_meta.json; defaulting to ['d405'].")

    axis_conv = str(payload.get("camera_axis_convention") or "opencv_optical_x_right_y_down_z_fwd")
    if axis_conv != "opencv_optical_x_right_y_down_z_fwd":
        warnings.append(
            f"Non-standard camera_axis_convention={axis_conv!r}; expected 'opencv_optical_x_right_y_down_z_fwd'."
        )

    pose_frame = str(payload.get("robot_pose_frame") or "link_6")
    if pose_frame not in ("link_6", "tool0", "flange"):
        warnings.append(f"robot_pose_frame={pose_frame!r} is not flange/link_6; check TCP offset consistency.")

    optical_lock = bool(payload.get("optical_lock_applied", True))
    if not optical_lock:
        warnings.append("Camera optical lock (manual WB / exposure cap / D455f Emitter ON) was not marked applied.")

    gt_w_raw = payload.get("gt_weight_g")
    gt_weight_g = float(gt_w_raw) if gt_w_raw is not None else None
    if capture_kind == "scale_lcd_burst" and gt_weight_g is None:
        warnings.append("scale_lcd_burst session is missing gt_weight_g ground-truth weight.")

    if strict and warnings:
        raise ValueError("Strict RawCaptureSessionManifest validation failed: " + "; ".join(warnings))

    manifest = RawCaptureSessionManifest(
        session_id=session_id,
        capture_kind=capture_kind,
        zone_id=str(payload.get("zone_id") or "Zone_C"),
        target_name=str(payload.get("target_name") or "unknown_target"),
        target_state=str(payload.get("target_state") or "nominal"),
        active_cameras=cams,
        camera_axis_convention=axis_conv,
        robot_pose_frame=pose_frame,
        optical_lock_applied=optical_lock,
        gt_weight_g=gt_weight_g,
        expected_vllm_decision=(
            str(payload["expected_vllm_decision"]) if payload.get("expected_vllm_decision") else None
        ),
        first_line_safety_status=(
            str(payload["first_line_safety_status"]) if payload.get("first_line_safety_status") else None
        ),
        subskill_id=str(payload["subskill_id"]) if payload.get("subskill_id") else None,
        target_device=str(payload.get("target_device") or TARGET_DEVICE),
        notes=str(payload.get("notes") or ""),
    )
    return manifest, warnings


def parse_micro_seed_manifest(
    payload: dict[str, Any],
    *,
    strict: bool = False,
) -> tuple[MicroSeedManifest, list[str]]:
    """Parse a Micro-Seed manifest dict.

    When `strict=False` (default), missing fields or un-trimmed raw flags produce warnings
    without raising exceptions so early data-to-training loops proceed smoothly.
    """
    warnings: list[str] = []
    guards = payload.get("contamination_guards") or {}

    subskill_id = str(payload.get("subskill_id") or "UNKNOWN")
    anchor_pose_id = str(payload.get("anchor_pose_id") or "UNKNOWN")
    if subskill_id == "UNKNOWN" or anchor_pose_id == "UNKNOWN":
        warnings.append("Missing subskill_id or anchor_pose_id in micro-seed manifest.")

    rdp_mm = float(guards.get("approach_keypose_rdp_mm", 3.0))
    if rdp_mm > 5.0:
        warnings.append(f"Coarse approach RDP ({rdp_mm} mm > 5.0 mm) detected; micro contact detail may degrade.")

    contact_hz = int(guards.get("contact_raw_uncompressed_hz", payload.get("sampling_hz", 50)))
    if contact_hz < 50:
        warnings.append(f"Contact trajectory sampling ({contact_hz} Hz) is below 50 Hz standard.")

    trimmed = bool(guards.get("motion_active_trimmed", False))
    if not trimmed:
        warnings.append("motion_active dead-time trimming not yet marked complete (raw episode).")

    markers_visible = bool(guards.get("part_aruco_markers_visible_in_d405", False))
    if markers_visible:
        warnings.append("ArUco markers visible on manipulated part in D405 frame (Visual Shortcut risk).")

    if strict and warnings:
        raise ValueError("Strict MicroSeedManifest validation failed: " + "; ".join(warnings))

    manifest = MicroSeedManifest(
        subskill_id=subskill_id,
        anchor_pose_id=anchor_pose_id,
        sampling_hz=int(payload.get("sampling_hz", 50)),
        dataset_schema=str(payload.get("dataset_schema", "jikji_micro_seed_v1.0")),
        target_device=str(payload.get("target_device", TARGET_DEVICE)),
        approach_keypose_rdp_mm=rdp_mm,
        contact_raw_uncompressed_hz=contact_hz,
        motion_active_trimmed=trimmed,
        part_aruco_markers_visible_in_d405=markers_visible,
        files=dict(payload.get("files") or {}),
    )
    return manifest, warnings
