"""Offline data cleaning, keyframe extraction, contact trimming, and sub-skill dataset compilers."""
from __future__ import annotations

from modules.data.processors.contact_trimmer import (
    compute_motion_active_mask,
    export_physical_resistance_yaml,
    extract_micro_approach_keyposes_3mm,
    extract_physical_resistance_metrics,
    trim_contact_jsonl_file,
    trim_contact_jsonl_rows,
)
from modules.data.processors.dataset_exporter import (
    compile_scale_lcd_and_exception_datasets,
    export_yolo_data_yaml,
    prepare_training_ready_layout,
)
from modules.data.processors.k3_projector import project_k3_clip_interactive
from modules.data.processors.subskill_compiler import compile_subskill_episode
from modules.data.processors.vision_extractor import (
    assign_clip_level_split,
    compute_laplacian_variance_gray,
    compute_scene_diff_l1,
    process_raw_vision_session,
    select_clean_keyframe_indices,
)

__all__ = [
    "assign_clip_level_split",
    "compile_scale_lcd_and_exception_datasets",
    "compile_subskill_episode",
    "compute_laplacian_variance_gray",
    "compute_motion_active_mask",
    "compute_scene_diff_l1",
    "export_physical_resistance_yaml",
    "export_yolo_data_yaml",
    "extract_micro_approach_keyposes_3mm",
    "extract_physical_resistance_metrics",
    "prepare_training_ready_layout",
    "process_raw_vision_session",
    "project_k3_clip_interactive",
    "select_clean_keyframe_indices",
    "trim_contact_jsonl_file",
    "trim_contact_jsonl_rows",
]
