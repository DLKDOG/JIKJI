"""Triple-Simultaneous Persistence Engine (`SQLite toner_history.db` + `JSONL` + `CSV`)."""
from __future__ import annotations

import csv
import json
from pathlib import Path
import sqlite3
from typing import Any

from modules.common.contracts.tier1_schemas import TonerWeightRecord
from modules.common.runtime_env.resolver import resolve_artifacts_dir


class TonerWeightRepository:
    """Persists `toner_weight_history` atomically to SQLite, JSONL, and CSV inside `$JIKJI_ARTIFACTS_DIR/toner_db/`."""

    CSV_FIELDS: tuple[str, ...] = (
        "record_id",
        "timestamp",
        "dispatch_id",
        "printer_type",
        "workcell_zone",
        "toner_slot",
        "vision_ocr_weight_g",
        "voted_frames_valid",
        "reference_empty_g",
        "reference_full_g",
        "estimated_remaining_pct",
        "decision",
    )

    def __init__(self, db_dir: Path | None = None) -> None:
        self.db_dir = Path(db_dir) if db_dir is not None else (resolve_artifacts_dir() / "toner_db")
        self.db_dir.mkdir(parents=True, exist_ok=True)
        self.sqlite_path = self.db_dir / "toner_history.db"
        self.jsonl_path = self.db_dir / "toner_history.jsonl"
        self.csv_path = self.db_dir / "toner_history.csv"
        self._init_sqlite()

    def _init_sqlite(self) -> None:
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS toner_weight_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    dispatch_id TEXT NOT NULL,
                    printer_type TEXT NOT NULL,
                    workcell_zone TEXT NOT NULL,
                    toner_slot TEXT NOT NULL,
                    vision_ocr_weight_g REAL NOT NULL,
                    voted_frames_valid INTEGER NOT NULL,
                    raw_frame_readings_json TEXT NOT NULL,
                    reference_empty_g REAL NOT NULL,
                    reference_full_g REAL NOT NULL,
                    estimated_remaining_pct REAL NOT NULL,
                    decision TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def append_record(self, record: TonerWeightRecord) -> int:
        with sqlite3.connect(self.sqlite_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO toner_weight_history (
                    timestamp, dispatch_id, printer_type, workcell_zone, toner_slot,
                    vision_ocr_weight_g, voted_frames_valid, raw_frame_readings_json,
                    reference_empty_g, reference_full_g, estimated_remaining_pct, decision
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.timestamp,
                    record.dispatch_id,
                    record.printer_type,
                    record.workcell_zone,
                    record.toner_slot.value,
                    record.vision_ocr_weight_g,
                    record.voted_frames_valid,
                    json.dumps(record.raw_frame_readings_g),
                    record.reference_empty_g,
                    record.reference_full_g,
                    record.estimated_remaining_pct,
                    record.decision.value,
                ),
            )
            row_id = int(cur.lastrowid)
            conn.commit()

        payload = record.to_dict()
        payload["record_id"] = row_id
        with self.jsonl_path.open("a", encoding="utf-8") as jf:
            jf.write(json.dumps(payload, ensure_ascii=False) + "\n")

        write_header = not self.csv_path.exists()
        with self.csv_path.open("a", encoding="utf-8", newline="") as cf:
            writer = csv.DictWriter(cf, fieldnames=self.CSV_FIELDS)
            if write_header:
                writer.writeheader()
            writer.writerow({k: payload.get(k) for k in self.CSV_FIELDS})

        return row_id

    def list_recent(self, limit: int = 20) -> list[dict[str, Any]]:
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM toner_weight_history ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [dict(r) for r in rows]
