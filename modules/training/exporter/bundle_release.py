"""Release Bundler validating `SubSkillSpec` contracts and writing to `$JIKJI_ARTIFACTS_DIR/models/releases/`."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
from typing import Any

from modules.common.contracts.skill_specs import SubSkillId, get_subskill_spec
from modules.common.runtime_env.resolver import resolve_artifacts_dir


def bundle_subskill_release(
    subskill_id: str | SubSkillId,
    onnx_source_path: Path | None = None,
    releases_root: Path | None = None,
    release_version: str = "V1.0",
) -> dict[str, Any]:
    """Validate `SubSkillSpec` and emit `<stem>.onnx` + `skill_spec.json` into `models/releases/subskills/`."""
    spec = get_subskill_spec(subskill_id)
    rel_root = Path(releases_root) if releases_root is not None else (resolve_artifacts_dir() / "models" / "releases")
    sub_dir = rel_root / "subskills" / spec.stem_name
    sub_dir.mkdir(parents=True, exist_ok=True)

    target_onnx = sub_dir / spec.onnx_filename
    if onnx_source_path is not None and Path(onnx_source_path).exists():
        shutil.copy2(onnx_source_path, target_onnx)

    spec_meta = {
        "release_version": release_version,
        **spec.to_metadata_dict(),
    }
    spec_json_path = sub_dir / "skill_spec.json"
    spec_json_path.write_text(json.dumps(spec_meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return {
        "subskill_id": spec.subskill_id.value,
        "bundle_dir": str(sub_dir),
        "skill_spec_json": str(spec_json_path),
        "onnx_path": str(target_onnx),
    }
