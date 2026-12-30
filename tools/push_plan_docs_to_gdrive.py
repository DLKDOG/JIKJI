#!/usr/bin/env python3
"""Validate doc links first, then idempotently upload/update `02_전략문서/V1.0/05_데이터취득_실행계획/*.md` to Google Drive."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from check_doc_links import audit_docs
from push_adr_to_gdrive import DEFAULT_DRIVE_ROOT_ID, FOLDER_MIME, _ensure_folder, _ls_dir, _run_gdrive

PLAN_REL = ("02_전략문서", "V1.0", "05_데이터취득_실행계획")


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify doc links and push data-acquisition plan docs to Google Drive.")
    parser.add_argument("--drive-id", default=DEFAULT_DRIVE_ROOT_ID)
    parser.add_argument("--docs-dir", type=Path, default=Path(__file__).resolve().parents[1] / "docs")
    args = parser.parse_args()

    broken, nfd = audit_docs(args.docs_dir)
    if nfd or broken:
        print(f"[ERROR] non-NFC={nfd} broken={broken}", file=sys.stderr)
        return 1

    local_dir = args.docs_dir.joinpath(*PLAN_REL)
    if not local_dir.is_dir():
        print(f"[ERROR] Plan directory not found: {local_dir}", file=sys.stderr)
        return 1

    folder_id = args.drive_id
    for name in PLAN_REL:
        folder_id = _ensure_folder(folder_id, name)

    existing = {it["name"]: it["id"] for it in _ls_dir(folder_id) if it.get("mimeType") != FOLDER_MIME}
    for md_file in sorted(local_dir.glob("*.md")):
        if md_file.name in existing:
            _run_gdrive(["gdrive", "mutate", "update", existing[md_file.name], str(md_file), "--mime-type", "text/markdown"])
            print(f"[UPDATED] {md_file.name}")
        else:
            _run_gdrive(["gdrive", "mutate", "upload", str(md_file), "--parent", folder_id, "--mime-type", "text/markdown"])
            print(f"[UPLOADED] {md_file.name}")

    print("[OK] Plan docs synced to Google Drive 02_전략문서/V1.0/05_데이터취득_실행계획/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
