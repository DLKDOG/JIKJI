"""ACT (`Action Chunking with Transformers`, `K=15~25`) Base Policy Trainer & Temporal Ensembler."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Any
import numpy as np
import yaml

from modules.common.contracts.data_manifest import parse_micro_seed_manifest
from modules.common.contracts.skill_specs import SubSkillSpec, get_subskill_spec
from modules.common.runtime_env.resolver import resolve_data_root
from modules.training.lineage import (
    allocate_run_dir,
    resolve_versioned_dataset_dir,
    write_run_lineage,
)


def temporal_ensemble_action(
    overlapping_predictions: np.ndarray,
    decay_m: float = 0.01,
) -> np.ndarray:
    """Compute exponentially weighted Temporal Ensemble action `sum(w_i * a_i) / sum(w_i)`.

    Args:
        overlapping_predictions: shape `(num_chunks, action_dim)` ordered oldest -> newest.
        decay_m: exponential decay factor (`w_i = exp(-m * i)` where `i=0` is oldest).
    """
    preds = np.asarray(overlapping_predictions, dtype=np.float64)
    if preds.ndim != 2 or preds.shape[0] == 0:
        raise ValueError("overlapping_predictions must have shape (N, action_dim) with N >= 1.")
    idx = np.arange(preds.shape[0], dtype=np.float64)
    weights = np.exp(-float(decay_m) * idx)
    weights /= np.sum(weights)
    return (weights[:, None] * preds).sum(axis=0)


@dataclass
class ACTTrainingJob:
    spec: SubSkillSpec
    dataset_dir: Path
    strict_qc: bool = False  # Permissive-first default during early bring-up!
    dataset_version: str = "unversioned_root"
    run_tag: str = "v1"
    resume_from_pt: Path | None = None

    def prepare_run_workspace(self, runs_root: Path | None = None) -> dict[str, Any]:
        """Allocate isolated external checkpoint directory under `03_training_runs/imitation_act/` & record lineage."""
        run_dir = allocate_run_dir(
            "imitation_act",
            self.spec.stem_name,
            run_tag=self.run_tag,
            runs_root=runs_root,
        )
        lineage_path = write_run_lineage(
            run_dir,
            pipeline="imitation_act",
            target_name=self.spec.stem_name,
            dataset_dir=self.dataset_dir,
            dataset_version=self.dataset_version,
            resume_from_pt=self.resume_from_pt,
            hyperparams={
                "act_chunk_size_k": self.spec.act_chunk_size_k,
                "strict_qc": self.strict_qc,
            },
        )
        return {
            "run_dir": str(run_dir),
            "lineage_json": str(lineage_path),
        }

    def inspect_dataset(self) -> dict[str, Any]:
        # ADR-002 Gate 6: Accept both `manifest.json` (standard recorder output) and `manifest.yaml` seamlessly
        json_path = self.dataset_dir / "manifest.json"
        yaml_path = self.dataset_dir / "manifest.yaml"
        manifest_path = json_path if json_path.exists() else yaml_path
        warnings: list[str] = []
        if manifest_path.exists():
            raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
            _, warnings = parse_micro_seed_manifest(raw, strict=self.strict_qc)
        else:
            warnings.append(f"No manifest.json/yaml in {self.dataset_dir} (permissive raw mode allowed).")
            if self.strict_qc:
                raise FileNotFoundError(f"Strict QC requires manifest.json or manifest.yaml in {self.dataset_dir}")
        return {
            "subskill_id": self.spec.subskill_id.value,
            "stem_name": self.spec.stem_name,
            "obs_mode": self.spec.obs_mode.value,
            "low_dim_obs_size": self.spec.low_dim_obs_size,
            "action_dim": self.spec.action_dim,
            "act_chunk_size_k": self.spec.act_chunk_size_k,
            "dataset_dir": str(self.dataset_dir),
            "qc_warnings": warnings,
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Train LeRobot ACT base policy for a JIKJI Contact Mini-Brain.")
    parser.add_argument("--subskill", default="3-D", help="Sub-skill ID (1-A, 1-C, 2-A, 2-C, 3-B, 3-D, 4-B)")
    parser.add_argument("--dataset-version", default=None, help="Immutable dataset subfolder version (e.g. ds_v1_clean40)")
    parser.add_argument("--run-tag", default="v1", help="Training run tag under 03_training_runs/imitation_act/")
    parser.add_argument("--resume-pt", type=Path, default=None, help="Optional parent .pt checkpoint for fine-tuning")
    parser.add_argument("--strict-qc", action="store_true", help="Opt-in strict manifest gate (default: permissive)")
    args = parser.parse_args(argv)

    spec = get_subskill_spec(args.subskill)
    category_dir = resolve_data_root() / "02_training_ready" / "04_robot_micro_lerobot" / spec.stem_name
    dataset_dir, resolved_ver = resolve_versioned_dataset_dir(category_dir, args.dataset_version)
    job = ACTTrainingJob(
        spec=spec,
        dataset_dir=dataset_dir,
        strict_qc=args.strict_qc,
        dataset_version=resolved_ver,
        run_tag=args.run_tag,
        resume_from_pt=args.resume_pt,
    )
    summary = job.inspect_dataset()
    ws = job.prepare_run_workspace()
    print(f"[ACT Trainer] Ready for {spec.stem_name}: {summary} | run_workspace={ws}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
