"""Domain-selective Google Drive `05_데이터풀_객체인식_로봇모션` push/pull/unpack CLI (ADR-003 Tool #5)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import tarfile
from typing import Any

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


def build_gdrive_pull_cmd(file_id: str, dest_dir: Path) -> list[str]:
    return ["gdrive", "readonly", "download", str(file_id), "--dest", str(dest_dir)]


def push_bundle_to_drive(bundle_path: Path, pool_key: str, *, dry_run: bool = True) -> list[str]:
    """Upload a packaged bundle to the matching Google Drive `05_데이터풀` sub-folder."""
    _, folder_id = DRIVE_DATA_POOL_FOLDERS[pool_key]
    cmd = ["gdrive", "mutate", "upload", str(bundle_path), "--parent", folder_id]
    if not dry_run:
        subprocess.check_call(cmd)
    return cmd


def pull_bundle_from_drive(
    file_id: str,
    pool_key: str,
    *,
    data_root: Path | None = None,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Download a bundle from Google Drive `05_데이터풀` into `$JIKJI_DATA_ROOT/01_drive_cache/<domain>/`."""
    cache_dir = resolve_local_cache_dir(pool_key, data_root=data_root)
    cmd = build_gdrive_pull_cmd(file_id, cache_dir)
    if not dry_run:
        subprocess.check_call(cmd)
    return {"pool_key": pool_key, "cache_dir": str(cache_dir), "cmd": cmd, "executed": not dry_run}


def unpack_bundle_archive(archive_path: Path, dest_dir: Path | None = None) -> dict[str, Any]:
    """Safely unpack a `.tar.gz` Data Pool bundle (blocking path traversal) and inspect `bundle_manifest.json`."""
    archive_path = Path(archive_path).resolve()
    out_dir = (
        Path(dest_dir).resolve()
        if dest_dir is not None
        else (resolve_data_root() / "00_local_staging" / archive_path.stem.replace(".tar", ""))
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    extracted_files: list[str] = []
    with tarfile.open(archive_path, "r:*") as tar:
        for member in tar.getmembers():
            member_target = (out_dir / member.name).resolve()
            if not str(member_target).startswith(str(out_dir)):
                raise ValueError(f"Blocked unsafe tar path traversal entry: {member.name!r}")
        tar.extractall(path=out_dir, filter="data")
        extracted_files = [m.name for m in tar.getmembers() if m.isfile()]

    manifest_fp = out_dir / "bundle_manifest.json"
    manifest_doc = json.loads(manifest_fp.read_text(encoding="utf-8")) if manifest_fp.is_file() else {}
    return {
        "archive_path": str(archive_path),
        "unpacked_dir": str(out_dir),
        "extracted_files": extracted_files,
        "bundle_manifest": manifest_doc,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Google Drive 05_데이터풀 list / push / pull / unpack tool.")
    sub = parser.add_subparsers(dest="action", required=True)

    p_ls = sub.add_parser("list")
    p_ls.add_argument("--pool", choices=list(DRIVE_DATA_POOL_FOLDERS), default="vision")
    p_ls.add_argument("--execute", action="store_true")

    p_push = sub.add_parser("push")
    p_push.add_argument("--bundle", type=Path, required=True)
    p_push.add_argument("--pool", choices=list(DRIVE_DATA_POOL_FOLDERS), required=True)
    p_push.add_argument("--execute", action="store_true")

    p_pull = sub.add_parser("pull")
    p_pull.add_argument("--file-id", required=True)
    p_pull.add_argument("--pool", choices=list(DRIVE_DATA_POOL_FOLDERS), required=True)
    p_pull.add_argument("--execute", action="store_true")

    p_unpack = sub.add_parser("unpack")
    p_unpack.add_argument("--archive", type=Path, required=True)
    p_unpack.add_argument("--dest-dir", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.action == "list":
        cmd = build_gdrive_list_cmd(args.pool)
        if args.execute:
            subprocess.check_call(cmd)
        else:
            print(json.dumps({"cmd": cmd, "dry_run": True}))
    elif args.action == "push":
        cmd = push_bundle_to_drive(args.bundle, args.pool, dry_run=not args.execute)
        print(json.dumps({"cmd": cmd, "executed": args.execute}))
    elif args.action == "pull":
        res = pull_bundle_from_drive(args.file_id, args.pool, dry_run=not args.execute)
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.action == "unpack":
        res = unpack_bundle_archive(args.archive, args.dest_dir)
        print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
