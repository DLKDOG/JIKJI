"""Progressive Data Promotion Gate (`qc_mode="permissive"` default per AGENTS.md Rule #6)."""
from __future__ import annotations

from typing import Any

from modules.common.contracts import MicroSeedManifest, QCMode, parse_micro_seed_manifest


def evaluate_seed_for_training(
    manifest_dict: dict[str, Any],
    *,
    qc_mode: QCMode = QCMode.PERMISSIVE,
) -> tuple[bool, MicroSeedManifest, list[str]]:
    """Evaluate a seed pack for training ingestion.

    - `QCMode.PERMISSIVE` (default): always returns `approved=True` with advisory warnings so
      early raw episodes flow straight into training/bring-up without blockage.
    - `QCMode.STRICT`: activated ONLY after explicit user agreement when dataset volume matures.
    """
    is_strict = qc_mode == QCMode.STRICT
    manifest, warnings = parse_micro_seed_manifest(manifest_dict, strict=is_strict)
    return True, manifest, warnings
