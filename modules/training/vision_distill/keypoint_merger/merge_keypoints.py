"""Stage 2 Keypoint Merger for Asymmetric MFP Parts (`K=3` ordered keypoints, `fliplr=0.0` enforced)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence


@dataclass(frozen=True)
class KeypointAnnotation:
    class_id: int
    bbox_cxcywh_norm: tuple[float, float, float, float]
    keypoints_xyv_norm: tuple[tuple[float, float, int], tuple[float, float, int], tuple[float, float, int]]

    def to_yolo_pose_line(self) -> str:
        cx, cy, w, h = self.bbox_cxcywh_norm
        kp_tokens = " ".join(f"{x:.6f} {y:.6f} {int(v)}" for x, y, v in self.keypoints_xyv_norm)
        return f"{self.class_id} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f} {kp_tokens}"


def validate_no_horizontal_flip(augment_cfg: dict[str, Any]) -> None:
    """Enforce `fliplr == 0.0` and `flipud == 0.0` (`ADR-009` / `C02` K=3 Constitution)."""
    fliplr = float(augment_cfg.get("fliplr", 0.0))
    flipud = float(augment_cfg.get("flipud", 0.0))
    if fliplr != 0.0:
        raise ValueError(
            f"Asymmetric workcell invariant violated: fliplr={fliplr} MUST be 0.0 "
            "to preserve Y/M/C/K slot order and MFP control panel handedness."
        )
    if flipud != 0.0:
        raise ValueError(
            f"Vertical orientation invariant violated: flipud={flipud} MUST be 0.0 "
            "to preserve 180-deg D405 vs upright D455f optical coordinate space."
        )


def merge_box_and_k3_keypoints(
    class_id: int,
    bbox_xyxy_px: Sequence[float],
    keypoints_xyv_px: Sequence[Sequence[float]],
    image_wh: tuple[int, int],
) -> KeypointAnnotation:
    """Merge Stage-1 Teacher BBox with Stage-2 `K=3` manipulation keypoints in normalized YOLO-Pose format."""
    if len(keypoints_xyv_px) != 3:
        raise ValueError(f"Expected exactly K=3 ordered manipulation keypoints, got {len(keypoints_xyv_px)}")
    img_w, img_h = float(image_wh[0]), float(image_wh[1])
    x1, y1, x2, y2 = [float(v) for v in bbox_xyxy_px]
    cx = ((x1 + x2) * 0.5) / img_w
    cy = ((y1 + y2) * 0.5) / img_h
    bw = max(0.0, (x2 - x1) / img_w)
    bh = max(0.0, (y2 - y1) / img_h)
    kps = tuple(
        (float(kp[0]) / img_w, float(kp[1]) / img_h, int(kp[2]))
        for kp in keypoints_xyv_px
    )
    return KeypointAnnotation(
        class_id=int(class_id),
        bbox_cxcywh_norm=(cx, cy, bw, bh),
        keypoints_xyv_norm=(kps[0], kps[1], kps[2]),
    )
