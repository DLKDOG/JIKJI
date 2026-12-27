"""4-Asset Set Packager (`[frames/MCAP + pose YAML + 50Hz log + motion .py code]` -> single bundle)."""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import socket
import tarfile
from typing import Iterable

from modules.common.contracts import DataPoolBundleManifest


def package_data_pool_bundle(
    bundle_id: str,
    pool_domain: str,
    asset_paths: Iterable[Path],
    out_dir: Path,
    *,
    qc_stage: str = "raw",
    notes: str = "",
) -> Path:
    """Create a portable `.tar.gz` bundle with embedded `bundle_manifest.json` for Drive `05_데이터풀`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    resolved_files = [Path(p).resolve() for p in asset_paths if Path(p).exists()]
    manifest = DataPoolBundleManifest(
        bundle_id=bundle_id,
        pool_domain=pool_domain,
        contributor_host=socket.gethostname(),
        created_at_iso=datetime.now(timezone.utc).isoformat(),
        included_assets=[p.name for p in resolved_files],
        qc_stage=qc_stage,
        notes=notes,
    )
    manifest_path = out_dir / f"{bundle_id}_manifest.json"
    manifest_path.write_text(json.dumps(asdict(manifest), indent=2, ensure_ascii=False), encoding="utf-8")

    archive_path = out_dir / f"{bundle_id}.tar.gz"
    with tarfile.open(archive_path, "w:gz") as tar:
        tar.add(manifest_path, arcname="bundle_manifest.json")
        for fp in resolved_files:
            tar.add(fp, arcname=fp.name)
    return archive_path
