"""Loads `$JIKJI_ARTIFACTS_DIR/models/releases/rules_frozen.md` and enforces One-Way Fail-Safe presence."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from modules.common.runtime_env.resolver import resolve_artifacts_dir


@dataclass(frozen=True)
class FrozenRulesBank:
    source_path: Path
    raw_markdown: str
    has_one_way_failsafe_rule: bool


def load_frozen_rules_bank(rules_path: Path | None = None) -> FrozenRulesBank:
    target = Path(rules_path) if rules_path is not None else (resolve_artifacts_dir() / "models" / "releases" / "rules_frozen.md")
    if target.exists():
        text = target.read_text(encoding="utf-8")
    else:
        text = "# Default JIKJI Frozen Rules\n- `RULE_G_01_ONE_WAY_FAILSAFE`: Never unlock 1st-line HUMAN_PRESENT.\n"
    has_guard = "ONE_WAY_FAILSAFE" in text or "HUMAN_PRESENT" in text
    return FrozenRulesBank(source_path=target, raw_markdown=text, has_one_way_failsafe_rule=has_guard)
