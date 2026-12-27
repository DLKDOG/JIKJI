"""Task 4 `[용지 보충 완료]` Sequence Token Issuer & Verifier (`/jikji/mission_control/operator_confirm`)."""
from __future__ import annotations

import uuid

from modules.common.contracts.tier1_schemas import SceneSafetyStatus


class OperatorConfirmGate:
    """Prevents stale/accidental Web UI clicks before `S2` or while a human is inside `Zone_H`."""

    CONFIRM_SRV_TOPIC = "/jikji/mission_control/operator_confirm"

    def __init__(self) -> None:
        self.active_s2_token: str | None = None
        self.confirmed_token: str | None = None

    def arm_for_s2(self) -> str:
        self.active_s2_token = f"ct_s2_{uuid.uuid4().hex[:10]}"
        self.confirmed_token = None
        return self.active_s2_token

    def invalidate_on_human_present(self) -> str | None:
        if self.active_s2_token is not None:
            self.active_s2_token = f"ct_s2_{uuid.uuid4().hex[:10]}"
            self.confirmed_token = None
        return self.active_s2_token

    def submit_click(self, token: str, zone_h_status: SceneSafetyStatus) -> tuple[bool, str]:
        if self.active_s2_token is None:
            return False, "REJECTED_NOT_IN_S2_WAIT_STATE"
        if zone_h_status == SceneSafetyStatus.HUMAN_PRESENT:
            self.invalidate_on_human_present()
            return False, "REJECTED_HUMAN_PRESENT_IN_ZONE_H"
        if token != self.active_s2_token:
            return False, "REJECTED_STALE_OR_MISMATCHED_S2_TOKEN"
        self.confirmed_token = token
        return True, "ACCEPTED_AWAITING_2S_CLEAR_AND_PAPER_VERIFY"
