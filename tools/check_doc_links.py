#!/usr/bin/env python3
"""Audit Markdown relative links/images and Unicode NFC/NFD normalization under `docs/`."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import unquote

MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
HTML_SRC_RE = re.compile(r"""(?:src|href)\s*=\s*["']([^"']+)["']""", re.IGNORECASE)


def audit_docs(docs_dir: Path) -> tuple[list[str], list[str]]:
    broken_links: list[str] = []
    nfd_paths: list[str] = []

    if not docs_dir.exists():
        return [f"docs directory not found: {docs_dir}"], []

    for p in sorted(docs_dir.rglob("*")):
        rel_str = str(p.relative_to(docs_dir))
        if rel_str != unicodedata.normalize("NFC", rel_str):
            nfd_paths.append(rel_str)

    for md_file in sorted(docs_dir.rglob("*.md")):
        text = md_file.read_text(encoding="utf-8", errors="replace")
        raw_targets = MD_LINK_RE.findall(text) + HTML_SRC_RE.findall(text)
        for raw in raw_targets:
            target = raw.strip().split()[0].strip("<>")
            if not target or target.startswith(("#", "http://", "https://", "mailto:", "data:", "file://")):
                continue
            clean_rel = unquote(target.split("#", 1)[0].split("?", 1)[0])
            if not clean_rel:
                continue
            resolved = (md_file.parent / clean_rel).resolve()
            if not resolved.exists():
                broken_links.append(f"{md_file.relative_to(docs_dir)} -> {raw} (missing: {resolved})")

    return broken_links, nfd_paths


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify relative Markdown/image links and NFC filenames in docs/.")
    parser.add_argument(
        "--docs-dir",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "docs",
        help="Path to docs directory (default: <PROJECT_ROOT>/docs)",
    )
    args = parser.parse_args()
    broken, nfd = audit_docs(args.docs_dir)
    md_count = len(list(args.docs_dir.rglob("*.md"))) if args.docs_dir.exists() else 0
    print(f"[check_doc_links] Scanned {md_count} markdown file(s) in {args.docs_dir}")
    if nfd:
        print(f"[WARN] Found {len(nfd)} non-NFC (macOS NFD) path(s):")
        for item in nfd:
            print(f"  - {item}")
    if broken:
        print(f"[ERROR] Found {len(broken)} broken relative link(s):")
        for item in broken:
            print(f"  - {item}")
        return 1
    print("[OK] 0 broken relative links.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
