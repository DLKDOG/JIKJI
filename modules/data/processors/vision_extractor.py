"""RGB-D Sweep Keyframe Extractor (Laplacian blur filter + L1 scene deduplication + Clip-Level 80/10/10 split)."""
from __future__ import annotations

import hashlib
from typing import Iterable, Sequence
import numpy as np


def compute_laplacian_variance_gray(gray_2d: np.ndarray) -> float:
    """Pure NumPy 2D discrete Laplacian variance sharpness metric (usable even without OpenCV installed)."""
    img = np.asarray(gray_2d, dtype=np.float64)
    if img.ndim == 3:
        img = img.mean(axis=2)
    if img.shape[0] < 3 or img.shape[1] < 3:
        return 0.0
    lap = (
        img[:-2, 1:-1]
        + img[2:, 1:-1]
        + img[1:-1, :-2]
        + img[1:-1, 2:]
        - 4.0 * img[1:-1, 1:-1]
    )
    return float(np.var(lap))


def compute_scene_diff_l1(prev_img: np.ndarray, curr_img: np.ndarray) -> float:
    a = np.asarray(prev_img, dtype=np.float32)
    b = np.asarray(curr_img, dtype=np.float32)
    return float(np.mean(np.abs(a - b)))


def assign_clip_level_split(clip_id: str, ratios: tuple[float, float, float] = (0.8, 0.1, 0.1)) -> str:
    """Deterministic clip-level split (`train` / `val` / `test`) preventing adjacent-frame data leakage."""
    digest = hashlib.sha256(clip_id.encode("utf-8")).digest()
    bucket = int.from_bytes(digest[:4], "big") / float(2**32)
    if bucket < ratios[0]:
        return "train"
    if bucket < ratios[0] + ratios[1]:
        return "val"
    return "test"


def select_clean_keyframe_indices(
    frames: Sequence[np.ndarray] | Iterable[np.ndarray],
    *,
    stride: int = 4,
    min_laplacian_var: float = 85.0,
    min_scene_diff: float = 6.5,
    max_frames: int = 35,
) -> list[int]:
    kept_indices: list[int] = []
    last_kept: np.ndarray | None = None
    for idx, frame in enumerate(frames):
        if idx % max(stride, 1) != 0:
            continue
        if compute_laplacian_variance_gray(frame) < min_laplacian_var:
            continue
        if last_kept is not None and compute_scene_diff_l1(last_kept, frame) < min_scene_diff:
            continue
        kept_indices.append(idx)
        last_kept = np.asarray(frame)
        if len(kept_indices) >= max_frames:
            break
    return kept_indices
