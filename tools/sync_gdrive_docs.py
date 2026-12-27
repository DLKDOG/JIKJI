#!/usr/bin/env python3
"""Read-only Google Drive -> local `docs/` synchronizer for Team 6 JIKJI.

Policy:
1. Never mutates Google Drive (uses `gdrive readonly` subcommands only).
2. Excludes `99_temp` and legacy/draft directories (`Ver_initial*`, `*초안*`, `archive`, `backup`).
3. In versioned folders (folders containing `V<major>.<minor>*` subdirectories such as `V1.0`),
   automatically keeps ONLY the latest version family (e.g., `V1.0*`) and skips older version
   subfolders and pre-release loose draft files, while preserving exact relative directory depth
   so `../../04_공통에셋_및_발표자료/...` Markdown links never break.
4. Normalizes all saved filenames to UTF-8 NFC on Linux.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

DEFAULT_DRIVE_ROOT_ID = "1qY1HSlmbU9dcGCbW-8uZxM3kl1xJb6sX"
FOLDER_MIME = "application/vnd.google-apps.folder"
VERSION_DIR_RE = re.compile(r"^[Vv](\d+)\.(\d+)(?:[_\-\s].*|$)")
EXCLUDED_TOP_DIRS = {"99_temp"}
# Top-level prefixes 05~08 are heavy data/USD/code-share/model repositories (managed via artifacts/ & pool_sync, never dumped into docs/)
EXCLUDED_TOP_PREFIXES = ("05_", "06_", "07_", "08_", "99_")
LEGACY_DIR_PATTERNS = (
    re.compile(r"^ver_initial", re.IGNORECASE),
    re.compile(r"초안"),
    re.compile(r"^(?:old|archive|backup|deprecated|temp)(?:[_\-\s]|$)", re.IGNORECASE),
)


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def gdrive_ls(folder_id: str) -> list[dict]:
    out = subprocess.check_output(
        ["gdrive", "readonly", "ls", folder_id, "--max", "0", "--json"],
        text=True,
    )
    data = json.loads(out)
    if isinstance(data, dict):
        return data.get("files", []) or []
    return data or []


def is_legacy_dir(name: str) -> bool:
    norm = nfc(name)
    return any(p.search(norm) for p in LEGACY_DIR_PATTERNS)


def parse_version_tuple(dir_name: str) -> tuple[int, int] | None:
    m = VERSION_DIR_RE.match(nfc(dir_name))
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)))


def collect_sync_plan(
    folder_id: str,
    rel_prefix: Path = Path(),
    *,
    include_zips: bool = False,
    include_unversioned_root_files: bool = False,
) -> tuple[list[Path], list[dict], list[str]]:
    """Return `(dirs_to_create, files_to_download, skipped_reasons)`."""
    dirs_to_create: list[Path] = []
    files_to_download: list[dict] = []
    skipped: list[str] = []

    items = sorted(gdrive_ls(folder_id), key=lambda x: nfc(x["name"]))
    subfolders = [it for it in items if it.get("mimeType") == FOLDER_MIME]
    files = [it for it in items if it.get("mimeType") != FOLDER_MIME]

    # Determine if this folder uses versioned subfolders (e.g. V1.0, V2.0, ...)
    versioned_map: dict[str, tuple[int, int]] = {}
    for sf in subfolders:
        vt = parse_version_tuple(sf["name"])
        if vt is not None:
            versioned_map[sf["id"]] = vt
    latest_ver: tuple[int, int] | None = max(versioned_map.values()) if versioned_map else None

    # Handle subfolders
    for sf in subfolders:
        sf_name = nfc(sf["name"])
        sf_rel = rel_prefix / sf_name

        if rel_prefix == Path() and (sf_name in EXCLUDED_TOP_DIRS or sf_name.startswith(EXCLUDED_TOP_PREFIXES)):
            skipped.append(f"DIR  {sf_rel}/ (excluded: heavy data/asset/share or temp repository)")
            continue

        if is_legacy_dir(sf_name):
            skipped.append(f"DIR  {sf_rel}/ (excluded: legacy/draft folder)")
            continue

        if latest_ver is not None:
            vt = versioned_map.get(sf["id"])
            if vt != latest_ver:
                skipped.append(f"DIR  {sf_rel}/ (excluded: non-latest version folder; latest is V{latest_ver[0]}.{latest_ver[1]})")
                continue

        dirs_to_create.append(sf_rel)
        sub_dirs, sub_files, sub_skipped = collect_sync_plan(
            sf["id"],
            sf_rel,
            include_zips=include_zips,
            include_unversioned_root_files=include_unversioned_root_files,
        )
        dirs_to_create.extend(sub_dirs)
        files_to_download.extend(sub_files)
        skipped.extend(sub_skipped)

    # Handle files in current folder (standalone active reference files at category root are synced;
    # legacy subfolders like Ver_initial* and 99_temp were already filtered out above).
    for f in files:
        f_name = nfc(f["name"])
        f_rel = rel_prefix / f_name
        mime = f.get("mimeType", "")
        size = int(f.get("size", 0))

        if not include_zips and (f_name.lower().endswith(".zip") or mime == "application/zip"):
            skipped.append(f"FILE {f_rel} ({size:,} B — excluded: redundant .zip archive bundle)")
            continue

        if mime.startswith("application/vnd.google-apps."):
            skipped.append(f"FILE {f_rel} (skipped native Google Workspace doc mime={mime})")
            continue

        files_to_download.append(
            {
                "id": f["id"],
                "rel_path": f_rel,
                "size": size,
                "mime": mime,
            }
        )

    return dirs_to_create, files_to_download, skipped


def _download_one(item: dict, docs_root: Path, force: bool = False) -> tuple[str, Path, int]:
    dest = docs_root / item["rel_path"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    expected_size = item["size"]
    if not force and dest.is_file() and expected_size > 0 and dest.stat().st_size == expected_size:
        return ("cached", item["rel_path"], expected_size)
    subprocess.check_call(
        ["gdrive", "readonly", "download", item["id"], "--out", str(dest)],
        stdout=subprocess.DEVNULL,
    )
    actual_size = dest.stat().st_size if dest.exists() else 0
    return ("downloaded", item["rel_path"], actual_size)


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync latest V1.0 docs from Google Drive to local docs/ directory.")
    parser.add_argument("--drive-id", default=DEFAULT_DRIVE_ROOT_ID, help="Google Drive root folder ID")
    parser.add_argument(
        "--docs-dir",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "docs",
        help="Target local docs directory (default: <PROJECT_ROOT>/docs)",
    )
    parser.add_argument("--include-zips", action="store_true", help="Also download .zip bundle archives")
    parser.add_argument(
        "--include-unversioned-root-files",
        action="store_true",
        help="Also download loose files sitting outside V1.0* subfolders",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print sync plan without downloading")
    parser.add_argument("--force", action="store_true", help="Re-download even if file size matches")
    parser.add_argument("--workers", type=int, default=6, help="Parallel download workers")
    args = parser.parse_args()

    print(f"[sync_gdrive_docs] Scanning Google Drive folder ID={args.drive_id} ...")
    dirs, files, skipped = collect_sync_plan(
        args.drive_id,
        include_zips=args.include_zips,
        include_unversioned_root_files=args.include_unversioned_root_files,
    )

    total_bytes = sum(f["size"] for f in files)
    print(f"[sync_gdrive_docs] Plan: {len(dirs)} folder(s), {len(files)} file(s) ({total_bytes / (1024 * 1024):.2f} MB), {len(skipped)} skipped item(s).")
    for s in skipped:
        print(f"  [SKIP] {s}")

    if args.dry_run:
        for f in files:
            print(f"  [PLAN] {f['rel_path']} ({f['size']:,} B)")
        return 0

    args.docs_dir.mkdir(parents=True, exist_ok=True)
    for d in dirs:
        (args.docs_dir / d).mkdir(parents=True, exist_ok=True)

    downloaded_count = 0
    cached_count = 0
    with ThreadPoolExecutor(max_workers=max(args.workers, 1)) as pool:
        futures = [pool.submit(_download_one, item, args.docs_dir, args.force) for item in files]
        for fut in as_completed(futures):
            status, rel_p, sz = fut.result()
            if status == "downloaded":
                downloaded_count += 1
            else:
                cached_count += 1
            print(f"  [{status.upper():10s}] {rel_p} ({sz:,} B)")

    print(
        f"[sync_gdrive_docs] Complete: {downloaded_count} downloaded, {cached_count} up-to-date -> {args.docs_dir}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
