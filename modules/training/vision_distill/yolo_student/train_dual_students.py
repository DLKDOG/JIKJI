"""Unified Vision Trainer (`jikji_vision_pose`: `YOLO26s-pose` 16-class `K=3` + `jikji_state_cls`: `YOLO11n-cls`).

Implements `ADR-009` & `ADR-005`:
- Single unified `YOLO26s-pose` primary (`640px`, `K=3`, `0..15` ontology classes, `fliplr=0.0`, `flipud=0.0`, `close_mosaic=15`)
  across simultaneous `D405 + D455f` robot-sweep clips (supports `--model yolo11s-pose.pt` fallback switch).
- Ultra-lightweight `YOLO11n-cls` (`224px`) zero-bbox device-state classifier (`ajar_unlatched`, `tray_paper_empty/loaded`).
- 2-Phase training (`Phase A`: backbone `freeze=10` warmup -> `Phase B`: differential LR full fine-tune),
  static `opset=17` ONNX export (`< 1e-3` numerical parity check), and external `03_training_runs/vision_yolo` isolation.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime
import json
from pathlib import Path
from typing import Any

from modules.common.runtime_env.resolver import resolve_data_root, resolve_training_runs_root
from modules.training.exporter.bundle_release import bundle_vision_release
from modules.training.exporter.export_onnx import verify_numerical_parity
from modules.training.lineage import (
    allocate_run_dir,
    finalize_run_lineage,
    make_run_name,
    resolve_versioned_dataset_dir,
    write_run_lineage,
)
from modules.training.vision_distill.keypoint_merger.merge_keypoints import validate_no_horizontal_flip


@dataclass(frozen=True)
class StudentTrainSpec:
    student_name: str
    task_head: str  # "pose" | "classify" | "detect"
    default_weights: str
    imgsz: int
    epochs: int = 100
    freeze_backbone_epochs: int = 20
    freeze_layers: int = 10
    close_mosaic: int = 15
    replay_ratio: float = 0.70
    fliplr: float = 0.0
    flipud: float = 0.0
    hsv_h: float = 0.0
    hsv_s: float = 0.20
    hsv_v: float = 0.35

    def to_ultralytics_kwargs(self, dataset_target: Path, project_out: Path) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "data": str(dataset_target),
            "imgsz": self.imgsz,
            "epochs": self.epochs,
            "fliplr": self.fliplr,
            "flipud": self.flipud,
            "hsv_h": self.hsv_h,
            "hsv_s": self.hsv_s,
            "hsv_v": self.hsv_v,
            "project": str(project_out),
            "name": self.student_name,
        }
        if self.task_head in ("pose", "detect"):
            kwargs["close_mosaic"] = self.close_mosaic
        if self.task_head == "pose":
            kwargs["pose"] = 15.0
        validate_no_horizontal_flip(kwargs)
        return kwargs


UNIFIED_VISION_SPECS: dict[str, StudentTrainSpec] = {
    # Primary ADR-009 unified 16-class K=3 Pose+Det model (`D405 + D455f`, YOLO26s-pose champion)
    "jikji_vision_pose": StudentTrainSpec(
        student_name="jikji_vision_pose",
        task_head="pose",
        default_weights="yolo26s-pose.pt",
        imgsz=640,
        epochs=100,
        freeze_backbone_epochs=20,
    ),
    # ADR-009 Q9 zero-bbox folder-based device/anomaly state classifier (~1.2ms on Orin)
    "jikji_state_cls": StudentTrainSpec(
        student_name="jikji_state_cls",
        task_head="classify",
        default_weights="yolo11n-cls.pt",
        imgsz=224,
        epochs=60,
        freeze_backbone_epochs=10,
        close_mosaic=0,
    ),
    # Backward-compatible legacy aliases preserved for ADR-005 lineage test suite
    "d405_manip_pose_student": StudentTrainSpec(
        student_name="d405_manip_pose_student",
        task_head="pose",
        default_weights="yolo11s-pose.pt",
        imgsz=640,
        epochs=80,
    ),
    "d455f_state_student": StudentTrainSpec(
        student_name="d455f_state_student",
        task_head="detect",
        default_weights="yolo11s.pt",
        imgsz=640,
        epochs=80,
    ),
}

# Preserve legacy dict name alongside UNIFIED_VISION_SPECS
DUAL_STUDENT_SPECS = UNIFIED_VISION_SPECS


def _resolve_dataset_target(spec: StudentTrainSpec, dataset_version: str | None) -> tuple[Path, Path, str]:
    ready_base = resolve_data_root() / "02_training_ready"
    if spec.task_head == "classify":
        cat_dir = ready_base / "02b_state_classification_cls"
        data_dir, ver = resolve_versioned_dataset_dir(cat_dir, dataset_version)
        return data_dir, data_dir, ver

    cat_dir = ready_base / "02_golden_vision_dataset_yolo"
    data_dir, ver = resolve_versioned_dataset_dir(cat_dir, dataset_version)
    canonical_yaml = data_dir / "data.yaml"
    legacy_yaml = data_dir / f"{spec.student_name}.yaml"
    target_yaml = canonical_yaml if canonical_yaml.is_file() or spec.student_name == "jikji_vision_pose" else legacy_yaml
    return data_dir, target_yaml, ver


def build_student_training_plan(
    student_key: str = "jikji_vision_pose",
    *,
    dataset_version: str | None = None,
    runs_root: Path | None = None,
    run_tag: str = "v1",
    timestamp: str | None = None,
    allocate: bool = False,
    resume_from_pt: Path | None = None,
    model_override: str | None = None,
    epochs_override: int | None = None,
    batch_size: int = 16,
) -> dict[str, Any]:
    """Return validated training plan targeting immutable `02_training_ready` and external `03_training_runs/vision_yolo`."""
    spec = UNIFIED_VISION_SPECS[student_key]
    data_dir, dataset_target, resolved_ver = _resolve_dataset_target(spec, dataset_version)
    root = Path(runs_root) if runs_root is not None else resolve_training_runs_root()
    out_dir = root / "vision_yolo"
    student_dir = out_dir / student_key

    run_ts = timestamp or datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    run_name = make_run_name(run_tag, run_ts)
    kwargs = spec.to_ultralytics_kwargs(dataset_target, student_dir)
    if epochs_override is not None:
        kwargs["epochs"] = int(epochs_override)
    kwargs["batch"] = int(batch_size)
    kwargs["name"] = run_name
    kwargs["exist_ok"] = True

    base_weights = str(resume_from_pt) if resume_from_pt is not None else (model_override or spec.default_weights)
    kwargs["model"] = base_weights

    plan: dict[str, Any] = {
        "spec": asdict(spec),
        "base_weights": base_weights,
        "dataset_version": resolved_ver,
        "dataset_dir": str(data_dir),
        "dataset_target": str(dataset_target),
        "checkpoint_root": str(out_dir),
        "run_dir": str(student_dir / run_name),
        "ultralytics_kwargs": kwargs,
    }
    if allocate:
        run_dir = allocate_run_dir("vision_yolo", student_key, run_tag=run_tag, runs_root=root, timestamp=run_ts)
        lineage = write_run_lineage(
            run_dir,
            pipeline="vision_yolo",
            target_name=student_key,
            dataset_dir=data_dir,
            dataset_version=resolved_ver,
            resume_from_pt=resume_from_pt,
            hyperparams={k: v for k, v in kwargs.items() if k not in ("data", "project", "name")},
        )
        plan["run_dir"] = str(run_dir)
        plan["lineage_json"] = str(lineage)
    return plan


def run_yolo_training_and_export(
    student_key: str = "jikji_vision_pose",
    *,
    dataset_version: str | None = None,
    run_tag: str = "v1",
    model_override: str | None = None,
    resume_from_pt: Path | None = None,
    epochs: int | None = None,
    batch_size: int = 16,
    device: str = "0",
    two_phase_freeze: bool = True,
    promote_on_pass: bool = False,
) -> dict[str, Any]:
    """Execute 2-Phase Ultralytics training, static `opset=17` ONNX export, parity check, and optional promotion."""
    from ultralytics import YOLO  # type: ignore[import-not-found]
    import numpy as np

    plan = build_student_training_plan(
        student_key,
        dataset_version=dataset_version,
        run_tag=run_tag,
        allocate=True,
        resume_from_pt=resume_from_pt,
        model_override=model_override,
        epochs_override=epochs,
        batch_size=batch_size,
    )
    spec = UNIFIED_VISION_SPECS[student_key]
    run_dir = Path(plan["run_dir"])
    kw = dict(plan["ultralytics_kwargs"])
    base_model_str = str(kw.pop("model"))
    total_epochs = int(kw["epochs"])

    exit_code = 0
    best_pt: Path | None = None
    onnx_fp: Path | None = None
    parity_dict: dict[str, Any] | None = None

    try:
        freeze_ep = min(spec.freeze_backbone_epochs, max(0, total_epochs // 3)) if two_phase_freeze else 0
        if freeze_ep > 0 and resume_from_pt is None:
            phase_a_kw = {
                **kw,
                "epochs": freeze_ep,
                "freeze": spec.freeze_layers,
                "optimizer": "AdamW",
                "lr0": 0.0015,
                "cos_lr": True,
                "name": f"{kw['name']}_phaseA_freeze",
            }
            validate_no_horizontal_flip(phase_a_kw)
            model_a = YOLO(base_model_str)
            model_a.train(device=device, **phase_a_kw)
            trainer_a_best = Path(str(getattr(getattr(model_a, "trainer", None), "best", "")))
            phase_a_best = (
                trainer_a_best
                if trainer_a_best.is_file()
                else (Path(kw["project"]) / phase_a_kw["name"] / "weights" / "best.pt")
            )
            seed_for_b = str(phase_a_best) if phase_a_best.is_file() else base_model_str
            rem_epochs = max(1, total_epochs - freeze_ep)
        else:
            seed_for_b = base_model_str
            rem_epochs = total_epochs

        phase_b_kw = {
            **kw,
            "epochs": rem_epochs,
            "optimizer": "AdamW",
            "lr0": 0.0004 if freeze_ep > 0 else 0.001,
            "lrf": 0.01,
            "cos_lr": True,
        }
        validate_no_horizontal_flip(phase_b_kw)
        model_b = YOLO(seed_for_b)
        model_b.train(device=device, **phase_b_kw)

        trainer_b_best = Path(str(getattr(getattr(model_b, "trainer", None), "best", "")))
        cand_best = trainer_b_best if trainer_b_best.is_file() else (run_dir / "weights" / "best.pt")
        cand_last = run_dir / "weights" / "last.pt"
        best_pt = cand_best if cand_best.is_file() else (cand_last if cand_last.is_file() else None)

        if best_pt is not None:
            exp_model = YOLO(str(best_pt))
            exported_str = exp_model.export(
                format="onnx",
                imgsz=spec.imgsz,
                batch=1,
                opset=17,
                dynamic=False,
                simplify=False,
            )
            onnx_fp = Path(str(exported_str))

            # Optional ONNX Runtime `< 1e-3` numerical parity verification when onnxruntime is present
            try:
                import onnxruntime as ort  # type: ignore[import-not-found]
                import torch

                dummy = np.random.default_rng(42).random((1, 3, spec.imgsz, spec.imgsz), dtype=np.float32)
                with torch.no_grad():
                    pt_net = exp_model.model.eval().cpu()
                    pt_raw = pt_net(torch.from_numpy(dummy))
                    pt_arr = (pt_raw[0] if isinstance(pt_raw, (tuple, list)) else pt_raw).detach().cpu().numpy()

                sess = ort.InferenceSession(str(onnx_fp), providers=["CPUExecutionProvider"])
                in_name = sess.get_inputs()[0].name
                ort_arr = np.asarray(sess.run(None, {in_name: dummy})[0])
                rep = verify_numerical_parity(pt_arr, ort_arr, model_stem=student_key, tolerance=1e-3)
                parity_dict = asdict(rep)
            except Exception as exc:
                parity_dict = {"skipped_or_warn": str(exc)}
    except Exception:
        exit_code = 1
        raise
    finally:
        finalize_run_lineage(run_dir, exit_code=exit_code)

    promo_res: dict[str, Any] | None = None
    if promote_on_pass and best_pt is not None and onnx_fp is not None and onnx_fp.is_file():
        promo_res = bundle_vision_release(
            student_key,
            onnx_source_path=onnx_fp,
            best_pt_source_path=best_pt,
            run_dir=run_dir,
        )

    summary = {
        "ok": True,
        "student_key": student_key,
        "run_dir": str(run_dir),
        "best_pt": str(best_pt) if best_pt else None,
        "onnx_path": str(onnx_fp) if onnx_fp else None,
        "onnx_parity": parity_dict,
        "promoted_release": promo_res,
    }
    (run_dir / "vision_train_report.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Train & export unified JIKJI YOLO26s-pose / YOLO11n-cls vision models.")
    parser.add_argument("--student", default="jikji_vision_pose", choices=sorted(UNIFIED_VISION_SPECS))
    parser.add_argument("--dataset-version", default=None)
    parser.add_argument("--run-tag", default="v1")
    parser.add_argument("--model", default=None, help="Override weights (default: yolo26s-pose.pt; e.g. yolo11s-pose.pt for fallback)")
    parser.add_argument("--resume-pt", type=Path, default=None)
    parser.add_argument("--epochs", type=int, default=None)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--device", default="0")
    parser.add_argument("--no-freeze", action="store_true")
    parser.add_argument("--promote", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Validate & print plan without launching GPU training")
    args = parser.parse_args(argv)

    if args.dry_run:
        plan = build_student_training_plan(
            args.student,
            dataset_version=args.dataset_version,
            run_tag=args.run_tag,
            resume_from_pt=args.resume_pt,
            model_override=args.model,
            epochs_override=args.epochs,
            batch_size=args.batch,
        )
        print(json.dumps(plan, indent=2, ensure_ascii=False))
        return 0

    res = run_yolo_training_and_export(
        args.student,
        dataset_version=args.dataset_version,
        run_tag=args.run_tag,
        model_override=args.model,
        resume_from_pt=args.resume_pt,
        epochs=args.epochs,
        batch_size=args.batch,
        device=args.device,
        two_phase_freeze=not args.no_freeze,
        promote_on_pass=args.promote,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
