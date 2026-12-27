"""4 Core Tasks Local FSM, Task 4 `S0~S5` Dual Confirmation Hardware Gate, and Final Task Verifier."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import uuid

from modules.common.contracts.tier1_schemas import SceneSafetyStatus
from modules.common.workcell.zones import CoreTaskCode


class Task4CollabState(StrEnum):
    S0_PULL_TO_ZONE_H = "S0_PULL_TO_ZONE_H"
    S1_RETRACT_HOME_SAFE = "S1_RETRACT_HOME_SAFE"
    S2_WAIT_HUMAN_REFILL = "S2_WAIT_HUMAN_REFILL"
    S3_VERIFY_CLEAR_2S_AND_PAPER = "S3_VERIFY_CLEAR_2S_AND_PAPER"
    S4_REDOCK_SUBSKILL_4B = "S4_REDOCK_SUBSKILL_4B"
    S5_DONE = "S5_DONE"


@dataclass
class Task4DualGateMachine:
    """Hardware-level Dual Confirmation Interlock for Task 4 (`Zone_H` Collaborative Paper Refill).

    Invariants:
      1. Any operator click BEFORE entering `S2` or DURING `HUMAN_PRESENT` is strictly rejected/invalidated.
      2. Whenever `HUMAN_PRESENT` is observed in `S2/S3`, any prior confirmation latch is cleared and a fresh
         `s2_latch_token` is issued so an accidental early click can NEVER auto-start the robot when the human leaves.
      3. Transition `S3 -> S4` requires BOTH:
         - Valid post-human operator confirmation matching the current `s2_latch_token`, AND
         - Continuous `Zone_H == CLEAR` for `>= clear_debounce_sec` (`2.0s` SSOT) + `cassette_has_paper == True`.
    """

    clear_debounce_sec: float = 2.0
    state: Task4CollabState = Task4CollabState.S0_PULL_TO_ZONE_H
    s2_latch_token: str | None = None
    operator_confirmed_token: str | None = None
    continuous_clear_sec: float = 0.0

    def enter_s2_waiting(self) -> str:
        self.state = Task4CollabState.S2_WAIT_HUMAN_REFILL
        self.s2_latch_token = f"s2_{uuid.uuid4().hex[:10]}"
        self.operator_confirmed_token = None
        self.continuous_clear_sec = 0.0
        return self.s2_latch_token

    def receive_operator_confirm(self, token: str, current_zone_h_status: SceneSafetyStatus) -> bool:
        if self.state not in (Task4CollabState.S2_WAIT_HUMAN_REFILL, Task4CollabState.S3_VERIFY_CLEAR_2S_AND_PAPER):
            return False
        if current_zone_h_status == SceneSafetyStatus.HUMAN_PRESENT:
            return False
        if self.s2_latch_token is None or token != self.s2_latch_token:
            return False
        self.operator_confirmed_token = token
        self.continuous_clear_sec = 0.0
        self.state = Task4CollabState.S3_VERIFY_CLEAR_2S_AND_PAPER
        return True

    def tick_safety_and_gate(
        self,
        *,
        dt_sec: float,
        zone_h_status: SceneSafetyStatus,
        cassette_has_paper: bool,
    ) -> Task4CollabState:
        if zone_h_status == SceneSafetyStatus.HUMAN_PRESENT:
            self.continuous_clear_sec = 0.0
            if self.state in (Task4CollabState.S2_WAIT_HUMAN_REFILL, Task4CollabState.S3_VERIFY_CLEAR_2S_AND_PAPER):
                # Invalidate any prior operator click and issue a fresh token!
                self.operator_confirmed_token = None
                self.s2_latch_token = f"s2_{uuid.uuid4().hex[:10]}"
                self.state = Task4CollabState.S2_WAIT_HUMAN_REFILL
            return self.state

        if zone_h_status == SceneSafetyStatus.CLEAR:
            self.continuous_clear_sec += max(0.0, float(dt_sec))
        else:
            self.continuous_clear_sec = 0.0

        token_valid = (
            self.s2_latch_token is not None and self.operator_confirmed_token == self.s2_latch_token
        )
        if (
            self.state == Task4CollabState.S3_VERIFY_CLEAR_2S_AND_PAPER
            and token_valid
            and self.continuous_clear_sec >= self.clear_debounce_sec
            and cassette_has_paper
        ):
            self.state = Task4CollabState.S4_REDOCK_SUBSKILL_4B
        return self.state


TASK_SUBSKILL_CHAINS: dict[CoreTaskCode, tuple[str, ...]] = {
    CoreTaskCode.TASK_1_EJECT: ("1-A", "1-C"),
    CoreTaskCode.TASK_2_ADF_COPY: ("2-A", "2-C", "1-A", "1-C"),
    CoreTaskCode.TASK_3_TONER_WEIGH: ("3-B", "3-D"),
    CoreTaskCode.TASK_4_CASSETTE_COLLAB: ("4-B",),
}


def verify_post_task_gate(
    task_code: CoreTaskCode,
    *,
    front_mutex_unlocked: bool,
    workcell_clear: bool,
    task_goal_satisfied: bool,
) -> bool:
    """Mandatory post-task hardware/state gate before Option-4 multi-job handover."""
    _ = task_code
    return bool(front_mutex_unlocked and workcell_clear and task_goal_satisfied)
