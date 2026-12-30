#!/usr/bin/env python3
"""Validate doc links first, then idempotently upload/update finalized ADRs in `09_결정기록_및_계약/adr/` to Google Drive."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

from check_doc_links import audit_docs

DEFAULT_DRIVE_ROOT_ID = "1qY1HSlmbU9dcGCbW-8uZxM3kl1xJb6sX"
FOLDER_MIME = "application/vnd.google-apps.folder"


def _run_gdrive(cmd: list[str], *, capture: bool = False, retries: int = 5) -> str:
    for attempt in range(retries):
        proc = subprocess.run(cmd, text=True, capture_output=True)
        if proc.returncode == 0:
            return proc.stdout if capture else ""
        err = (proc.stderr or "") + (proc.stdout or "")
        if ("RATE_LIMIT_EXCEEDED" in err or "rateLimitExceeded" in err or "Error 429" in err) and attempt < retries - 1:
            wait_s = min(15 * (attempt + 1), 65)
            print(f"[RETRY] Google Drive rate limit hit; waiting {wait_s}s before retry ({attempt + 1}/{retries})...", file=sys.stderr)
            time.sleep(wait_s)
            continue
        raise subprocess.CalledProcessError(proc.returncode, cmd, output=proc.stdout, stderr=proc.stderr)
    return ""


def _ls_dir(folder_id: str) -> list[dict]:
    out = _run_gdrive(["gdrive", "readonly", "ls", folder_id, "--max", "0", "--json"], capture=True)
    data = json.loads(out)
    return (data.get("files", []) if isinstance(data, dict) else data) or []


def _ensure_folder(parent_id: str, name: str) -> str:
    for item in _ls_dir(parent_id):
        if item["name"] == name and item.get("mimeType") == FOLDER_MIME:
            return item["id"]
    _run_gdrive(["gdrive", "mutate", "mkdir", name, "--parent", parent_id])
    for item in _ls_dir(parent_id):
        if item["name"] == name and item.get("mimeType") == FOLDER_MIME:
            return item["id"]
    raise RuntimeError(f"Failed to locate created Google Drive folder: {name}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify doc links and push finalized ADR files to Google Drive.")
    parser.add_argument("--drive-id", default=DEFAULT_DRIVE_ROOT_ID, help="Google Drive root folder ID")
    parser.add_argument(
        "--docs-dir",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "docs",
        help="Local docs root directory",
    )
    args = parser.parse_args()

    broken, nfd = audit_docs(args.docs_dir)
    if nfd:
        print(f"[ERROR] Found non-NFC paths in docs/: {nfd}", file=sys.stderr)
        return 1
    if broken:
        print("[ERROR] Broken relative links detected; fix before pushing ADRs to Google Drive:", file=sys.stderr)
        for b in broken:
            print(f"  - {b}", file=sys.stderr)
        return 1

    decisions_dir = args.docs_dir / "09_결정기록_및_계약" / "adr"
    if not decisions_dir.is_dir():
        print(f"[ERROR] Decisions directory not found: {decisions_dir}", file=sys.stderr)
        return 1

    f09_id = _ensure_folder(args.drive_id, "09_결정기록_및_계약")
    dec_id = _ensure_folder(f09_id, "adr")

    def _sync_md_dir(local_dir: Path, drive_folder_id: str, label: str) -> None:
        existing = {it["name"]: it["id"] for it in _ls_dir(drive_folder_id) if it.get("mimeType") != FOLDER_MIME}
        for md_file in sorted(local_dir.glob("*.md")):
            if md_file.name in existing:
                fid = existing[md_file.name]
                _run_gdrive(["gdrive", "mutate", "update", fid, str(md_file), "--mime-type", "text/markdown"])
                print(f"[UPDATED] {label}/{md_file.name} (ID: {fid})")
            else:
                _run_gdrive(
                    ["gdrive", "mutate", "upload", str(md_file), "--parent", drive_folder_id, "--mime-type", "text/markdown"]
                )
                print(f"[UPLOADED] {label}/{md_file.name}")

    _sync_md_dir(decisions_dir, dec_id, "adr")
    contracts_dir = decisions_dir.parent / "contracts"
    if contracts_dir.is_dir():
        _sync_md_dir(contracts_dir, _ensure_folder(f09_id, "contracts"), "contracts")
    _sync_md_dir(decisions_dir.parent, f09_id, ".")  # 09_결정기록_및_계약/README.md

    print("[OK] 09_결정기록_및_계약/{README, adr/, contracts/} synced to Google Drive")
    return 0


if __name__ == "__main__":
    sys.exit(main())
