"""3x5 Rollout Evidence Filter (`>=2` repeated empirical proofs) -> Frozen `rules_frozen.md` Compiler."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from modules.common.workcell.zones import TARGET_DEVICE


@dataclass(frozen=True)
class CandidateCoachRule:
    rule_id: str
    category: str
    statement: str
    verified_rollout_wins: int
    safety_checked: bool = True


def filter_proven_rules(candidates: list[CandidateCoachRule], min_wins: int = 2) -> list[CandidateCoachRule]:
    """Keep ONLY rules proven in `>=2` independent rollouts with safety verification passed."""
    return [r for r in candidates if r.safety_checked and r.verified_rollout_wins >= min_wins]


def render_frozen_rules_markdown(rules: list[CandidateCoachRule], version: str = "V1.0") -> str:
    lines = [
        f"# JIKJI Frozen Teacher Rules (`{version}`)",
        "",
        f"* **Target Device**: `{TARGET_DEVICE}`",
        "* **Invariant**: `RULE_G_01_ONE_WAY_FAILSAFE` — Local vLLM can NEVER unlock 1st-line pure vision `HUMAN_PRESENT`.",
        "",
        "## Empirically Verified Rules",
    ]
    for r in filter_proven_rules(rules):
        lines.append(f"- **`{r.rule_id}`** (`{r.category}`, wins={r.verified_rollout_wins}): {r.statement}")
    lines.append("")
    return "\n".join(lines)


def write_frozen_rules(output_path: Path, rules: list[CandidateCoachRule], version: str = "V1.0") -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_frozen_rules_markdown(rules, version=version), encoding="utf-8")
    return output_path
