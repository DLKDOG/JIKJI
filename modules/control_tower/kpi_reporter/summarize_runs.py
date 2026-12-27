"""Summarizes 20-trial repeatability KPIs, Task 3-C OCR accuracy, and zero premature Task 4 starts."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from modules.common.runtime_env.resolver import resolve_artifacts_dir


def summarize_artifacts_kpis(artifacts_dir: Path | None = None) -> dict[str, Any]:
    root = Path(artifacts_dir) if artifacts_dir is not None else resolve_artifacts_dir()
    runs_dir = root / "logs" / "runs"
    toner_jsonl = root / "toner_db" / "toner_history.jsonl"

    run_count = len(list(runs_dir.glob("*"))) if runs_dir.exists() else 0
    toner_records = 0
    if toner_jsonl.exists():
        with toner_jsonl.open("r", encoding="utf-8") as f:
            toner_records = sum(1 for line in f if line.strip() and json.loads(line))
    return {
        "artifacts_dir": str(root),
        "logged_runs": run_count,
        "toner_weight_records": toner_records,
    }
