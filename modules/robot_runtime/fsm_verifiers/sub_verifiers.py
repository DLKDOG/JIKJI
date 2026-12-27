"""HysteresisLatch & 7 Physical Sub-Verifiers (`1-A..4-B`) with `<=2` automatic backoff retries."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class HysteresisLatch:
    """Requires `required_consecutive` consecutive true ticks to avoid transient contact spikes."""

    def __init__(self, required_consecutive: int = 5) -> None:
        self.required_consecutive = max(1, int(required_consecutive))
        self.streak = 0

    def update(self, condition_met: bool) -> bool:
        if condition_met:
            self.streak += 1
        else:
            self.streak = 0
        return self.streak >= self.required_consecutive

    def reset(self) -> None:
        self.streak = 0


@dataclass
class SubVerifierDecision:
    subskill_id: str
    latched_success: bool
    should_backoff_retry: bool
    retry_count: int
    escalate_to_supervisor: bool
    reason: str


class PhysicalSubVerifierSuite:
    """Deterministic `<2ms` physical verifiers for the 7 Contact Mini-Brains (`max_retries=2`)."""

    MAX_LOCAL_RETRIES: int = 2

    def __init__(self, latch_ticks: int = 4) -> None:
        self.latches = {sid: HysteresisLatch(latch_ticks) for sid in ("1-A", "1-C", "2-A", "2-C", "3-B", "3-D", "4-B")}
        self.retries = {sid: 0 for sid in self.latches}

    def evaluate_condition(self, subskill_id: str, signals: dict[str, Any]) -> bool:
        if subskill_id == "1-A":  # Paper pinch
            return (150.0 <= float(signals.get("gripper_current_ma", 0.0)) <= 320.0) and (
                0.2 <= float(signals.get("finger_gap_mm", 0.0)) <= 3.5
            )
        if subskill_id == "1-C":  # Inclined Zone_R box stack
            return bool(signals.get("gripper_opened", False)) and bool(signals.get("sheet_inside_box", False))
        if subskill_id == "2-A":  # ADF feed slot insert
            return float(signals.get("inserted_depth_mm", 0.0)) >= 28.0 and bool(signals.get("adf_media_ready", True))
        if subskill_id == "2-C":  # Copy button click
            return float(signals.get("click_force_peak_n", 0.0)) >= 2.5 and bool(signals.get("panel_ack", True))
        if subskill_id == "3-B":  # Toner extract
            return float(signals.get("gripper_current_ma", 0.0)) >= 400.0 and bool(signals.get("bay_cleared", False))
        if subskill_id == "3-D":  # Toner +-5mm tapered rail insert
            return float(signals.get("insertion_travel_mm", 0.0)) >= 115.0 and bool(signals.get("latch_click_drop", False))
        if subskill_id == "4-B":  # Lower cassette dock
            return abs(float(signals.get("flush_depth_err_mm", 99.0))) <= 2.5
        raise KeyError(f"Unknown subskill_id '{subskill_id}'")

    def step_verify(self, subskill_id: str, signals: dict[str, Any], timed_out: bool = False) -> SubVerifierDecision:
        raw_ok = self.evaluate_condition(subskill_id, signals)
        if self.latches[subskill_id].update(raw_ok):
            self.retries[subskill_id] = 0
            return SubVerifierDecision(subskill_id, True, False, 0, False, "PHYSICAL_VERIFIER_LATCHED")

        if timed_out:
            if self.retries[subskill_id] < self.MAX_LOCAL_RETRIES:
                self.retries[subskill_id] += 1
                self.latches[subskill_id].reset()
                return SubVerifierDecision(
                    subskill_id,
                    False,
                    True,
                    self.retries[subskill_id],
                    False,
                    f"LOCAL_BACKOFF_RETRY_{self.retries[subskill_id]}",
                )
            return SubVerifierDecision(
                subskill_id,
                False,
                False,
                self.retries[subskill_id],
                True,
                "MAX_RETRIES_EXCEEDED_ESCALATE_SUPERVISOR",
            )
        return SubVerifierDecision(subskill_id, False, False, self.retries[subskill_id], False, "IN_PROGRESS")
