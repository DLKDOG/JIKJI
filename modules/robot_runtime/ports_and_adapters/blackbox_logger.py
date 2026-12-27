"""Blackbox JSONL Run Logger recording SHA-256 config fingerprints to `$JIKJI_ARTIFACTS_DIR/logs/runs/`."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import platform
import sys
import time
from typing import Any
import numpy as np

from modules.common.runtime_env.resolver import CONFIG_DIR, resolve_artifacts_dir


def _json_default(obj: Any) -> Any:
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, (np.floating, np.integer)):
        return obj.item()
    return str(obj)


def sha256_of_file(path: Path) -> str | None:
    if not path.exists():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


class BlackboxRunLogger:
    """Writes immutable `env_info.json` + `events.jsonl` under `$JIKJI_ARTIFACTS_DIR/logs/runs/`."""

    def __init__(self, run_id: str, logs_root: Path | None = None, enabled: bool = True) -> None:
        self.run_id = run_id
        self.enabled = enabled
        self.t0 = time.monotonic()
        base = (Path(logs_root) if logs_root is not None else (resolve_artifacts_dir() / "logs")) / "runs"
        self.run_dir: Path | None = None
        if self.enabled:
            stamp = time.strftime("%Y%m%d_%H%M%S")
            self.run_dir = base / f"{stamp}_{run_id}"
            self.run_dir.mkdir(parents=True, exist_ok=True)
            meta = {
                "run_id": run_id,
                "arch": platform.machine(),
                "python": sys.version.split()[0],
                "workcell_common_sha256": sha256_of_file(CONFIG_DIR / "workcell_common.yaml"),
            }
            (self.run_dir / "env_info.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    def log_event(self, kind: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        rec = {"t_sec": round(time.monotonic() - self.t0, 4), "kind": kind, **(payload or {})}
        if self.enabled and self.run_dir is not None:
            with (self.run_dir / "events.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, default=_json_default, ensure_ascii=False) + "\n")
        return rec
