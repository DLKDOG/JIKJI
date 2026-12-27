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
