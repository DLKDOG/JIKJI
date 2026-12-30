"""Stage 2 Asymmetric Manipulation Keypoint Merger & 1-Frame 3D Auto-Projector (`K=3`, `fliplr=0.0`)."""
from __future__ import annotations

from modules.training.vision_distill.keypoint_merger.auto_project_k3 import (
    auto_label_clip_from_single_frame_k3,
    render_qa_preview_overlay,
)
from modules.training.vision_distill.keypoint_merger.merge_keypoints import (
    KeypointAnnotation,
    merge_box_and_k3_keypoints,
    validate_no_horizontal_flip,
)

__all__ = [
    "KeypointAnnotation",
    "auto_label_clip_from_single_frame_k3",
    "merge_box_and_k3_keypoints",
    "render_qa_preview_overlay",
    "validate_no_horizontal_flip",
]
