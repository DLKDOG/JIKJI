"""Offline `SAM 3` (`facebook/sam3`) Concept + Point-Prompt BBox Refiner & 16-bit Depth Gate (`ADR-009`).

Replaces the legacy `Grounding DINO + Florence-2 + SAM 2` 3-model ensemble with a single optional
`SAM 3` refiner seeded by 3D-projected `K=3` positive points + `D405` left gripper-finger negative prompts,
gated by `verify_mask_depth_plane` and falling back cleanly to 3D support-surface geometry when offline.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Sequence
import numpy as np

from modules.common.contracts.ontology import load_workcell_ontology
from modules.common.workcell.zones import TARGET_DEVICE


@dataclass(frozen=True)
class PseudoLabelMask:
    frame_id: str
    class_name: str
    bbox_xyxy: tuple[float, float, float, float]
    teacher_confidence: float
    depth_plane_inlier_ratio: float
    accepted: bool
    teacher_backend: str = "sam3_or_depth3d"
    target_device: str = TARGET_DEVICE

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def verify_mask_depth_plane(
    depth_roi_m: np.ndarray,
    *,
    min_valid_z_m: float = 0.05,
    max_valid_z_m: float = 1.80,
    inlier_threshold_m: float = 0.020,
    min_inlier_ratio: float = 0.60,
) -> tuple[bool, float]:
    """Filter teacher mask bleed (e.g. white printer body merged with white A4 paper) via 16-bit depth consistency."""
    valid = np.asarray(depth_roi_m, dtype=np.float64)
    valid = valid[(valid >= min_valid_z_m) & (valid <= max_valid_z_m)]
    if valid.size < 16:
        return False, 0.0
    median_z = float(np.median(valid))
    inlier_ratio = float(np.mean(np.abs(valid - median_z) <= inlier_threshold_m))
    return inlier_ratio >= min_inlier_ratio, round(inlier_ratio, 4)


class Sam3ConceptRefiner:
    """Lazy-loaded `facebook/sam3` Hugging Face `transformers` refiner with offline 3D depth fallback."""

    def __init__(
        self,
        model_id: str = "facebook/sam3",
        *,
        min_conf: float = 0.45,
        d405_gripper_mask_u_px: int = 560,
    ) -> None:
        self.model_id = model_id
        self.min_conf = float(min_conf)
        self.d405_gripper_mask_u_px = int(d405_gripper_mask_u_px)
        self._ontology = load_workcell_ontology()
        self.classes: tuple[str, ...] = self._ontology.canonical_target_ids
        self._processor: Any | None = None
        self._model: Any | None = None
        self._load_attempted: bool = False

    def _try_lazy_load_sam3(self) -> bool:
        if self._model is not None and self._processor is not None:
            return True
        if self._load_attempted:
            return False
        self._load_attempted = True
        try:
            import torch
            from transformers import AutoModel, AutoProcessor  # type: ignore[import-not-found]

            self._processor = AutoProcessor.from_pretrained(self.model_id)
            device = "cuda" if torch.cuda.is_available() else "cpu"
            self._model = AutoModel.from_pretrained(self.model_id).to(device).eval()
            return True
        except Exception:
            self._processor = None
            self._model = None
            return False

    def build_point_prompts_for_camera(
        self,
        visible_k3_uv: Sequence[tuple[float, float]],
        *,
        image_wh: tuple[int, int],
        camera_id: str = "d405",
    ) -> tuple[list[tuple[float, float]], list[int]]:
        """Assemble positive `K=3` points (`label=1`) and `D405` left gripper-finger negative points (`label=0`)."""
        pos_pts = [(float(u), float(v)) for (u, v) in visible_k3_uv]
        labels = [1] * len(pos_pts)
        if camera_id.lower().startswith("d405") and image_wh[0] >= 1000:
            h = float(image_wh[1])
            neg_pts = [(220.0, 0.32 * h), (220.0, 0.68 * h)]
            pos_pts.extend(neg_pts)
            labels.extend([0, 0])
        return pos_pts, labels

    def refine_mask_from_k3_seed(
        self,
        rgb_u8: np.ndarray,
        visible_k3_uv: Sequence[tuple[float, float]],
        *,
        class_id: int | None = None,
        camera_id: str = "d405",
    ) -> np.ndarray | None:
        """Return boolean `(H, W)` object mask via `SAM 3` when weights are loaded, else `None` (triggers 3D fallback)."""
        if not visible_k3_uv or not self._try_lazy_load_sam3():
            return None
        try:
            import torch
            from PIL import Image  # type: ignore[import-not-found]

            h, w = rgb_u8.shape[:2]
            pts, lbls = self.build_point_prompts_for_camera(
                visible_k3_uv,
                image_wh=(w, h),
                camera_id=camera_id,
            )
            concept_text = None
            if class_id is not None and int(class_id) in self._ontology.parts_by_class_id:
                concept_text = self._ontology.parts_by_class_id[int(class_id)].manual_name_en

            pil_img = Image.fromarray(rgb_u8)
            proc_kwargs: dict[str, Any] = {
                "images": pil_img,
                "input_points": [[pts]],
                "input_labels": [[lbls]],
                "return_tensors": "pt",
            }
            if concept_text:
                proc_kwargs["text"] = concept_text

            assert self._processor is not None and self._model is not None
            try:
                inputs = self._processor(**proc_kwargs).to(self._model.device)
            except TypeError:
                proc_kwargs.pop("text", None)
                inputs = self._processor(**proc_kwargs).to(self._model.device)

            with torch.no_grad():
                outputs = self._model(**inputs)

            pred_masks = getattr(outputs, "pred_masks", None)
            if pred_masks is None:
                return None
            mask_t = (pred_masks.squeeze() > 0.0).detach().cpu().numpy()
            if mask_t.ndim == 3:
                mask_t = mask_t[0]
            if mask_t.shape[:2] != (h, w):
                return None
            if camera_id.lower().startswith("d405") and w >= 1000:
                mask_t[:, : min(self.d405_gripper_mask_u_px, int(min(u for u, _ in visible_k3_uv)) - 20)] = False
            return mask_t.astype(bool) if np.any(mask_t) else None
        except Exception:
            return None

    def filter_candidate(
        self,
        frame_id: str,
        class_name: str,
        bbox_xyxy: tuple[float, float, float, float],
        teacher_confidence: float,
        depth_roi_m: np.ndarray,
    ) -> PseudoLabelMask:
        depth_ok, ratio = verify_mask_depth_plane(depth_roi_m)
        accepted = (float(teacher_confidence) >= self.min_conf) and depth_ok
        return PseudoLabelMask(
            frame_id=frame_id,
            class_name=class_name,
            bbox_xyxy=bbox_xyxy,
            teacher_confidence=float(teacher_confidence),
            depth_plane_inlier_ratio=ratio,
            accepted=accepted,
            teacher_backend="sam3_depth_gated",
        )

    def summarize_directory(self, frames_dir: Path) -> dict[str, Any]:
        png_count = len(list(Path(frames_dir).glob("*.png"))) if Path(frames_dir).exists() else 0
        return {
            "frames_dir": str(frames_dir),
            "discovered_rgb_frames": png_count,
            "teacher_model_id": self.model_id,
            "target_classes": list(self.classes),
        }


# Backward-compatible alias
EnsembleDistiller = Sam3ConceptRefiner
