"""Domain-selective Google Drive `05_데이터풀_객체인식_로봇모션` push/pull helper (isolated from `docs/` sync)."""
from __future__ import annotations

from pathlib import Path
import subprocess

from modules.common.runtime_env import resolve_data_root

# Confirmed Google Drive Folder IDs under `05_데이터풀_객체인식_로봇모션` (`1o7eLy_xZtLGOK7eBfLwRATFZXcwjdKL2`)
DRIVE_DATA_POOL_FOLDERS: dict[str, tuple[str, str]] = {
    "vision": ("01_객체인식_및_저울OCR", "1o6qerKAv79YtWRIZMcKA3RIgrsE_qMcg"),
    "motion": ("02_로봇모션_및_주행로그", "1ix-L2BR-_s74j1xCG3ck4KnIMRH1u7nL"),
    "common_specs": ("03_공통_물리실측_및_HandEye", "1ULKnzA-wwk6MjE0rp91EV_tRsPWwCPOC"),
}


def resolve_local_cache_dir(pool_key: str, data_root: Path | None = None) -> Path:
    if pool_key not in DRIVE_DATA_POOL_FOLDERS:
        raise KeyError(f"Unknown pool_key={pool_key!r}; choose from {list(DRIVE_DATA_POOL_FOLDERS)}")
    subdir_name, _ = DRIVE_DATA_POOL_FOLDERS[pool_key]
    target = (data_root or resolve_data_root()) / "01_drive_cache" / subdir_name
    target.mkdir(parents=True, exist_ok=True)
    return target


def build_gdrive_list_cmd(pool_key: str) -> list[str]:
    _, folder_id = DRIVE_DATA_POOL_FOLDERS[pool_key]
    return ["gdrive", "readonly", "ls", folder_id, "--max", "0", "--json"]


def push_bundle_to_drive(bundle_path: Path, pool_key: str, *, dry_run: bool = True) -> list[str]:
    """Upload a packaged bundle to the matching Google Drive `05_데이터풀` sub-folder."""
    _, folder_id = DRIVE_DATA_POOL_FOLDERS[pool_key]
    cmd = ["gdrive", "mutate", "upload", str(bundle_path), "--parent", folder_id]
    if not dry_run:
        subprocess.check_call(cmd)
    return cmd
