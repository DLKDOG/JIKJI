"""Task 4 `[용지 보충 완료]` Sequence Token Mirror & Pre-Filter (`/jikji/mission_control/operator_confirm`, ADR-002 Gate 4-B).

SSOT Rule:
`Robot Runtime` (`Task4DualGateMachine`) is the SOLE authoritative issuer of `s2_latch_token`.
`Control Tower` mirrors the latest token received from `/jikji/mission_control/status_stream` (`10Hz`),
performs fast pre-filtering on Web UI clicks, and forwards the token to `Robot Runtime` for final verification.
"""
from __future__ import annotations

import uuid

from modules.common.contracts.tier1_schemas import SceneSafetyStatus


class OperatorConfirmGate:
    """Mirrors `Robot Runtime` `s2_latch_token` SSOT and rejects stale or `HUMAN_PRESENT` Web UI clicks."""

    CONFIRM_SRV_TOPIC = "/jikji/mission_control/operator_confirm"

    def __init__(self) -> None:
        self.active_s2_token: str | None = None
        self.confirmed_token: str | None = None

    def sync_from_runtime_ssot(self, runtime_s2_token: str | None, zone_h_status: SceneSafetyStatus) -> str | None:
        """Synchronize current valid `s2_latch_token` published by `Robot Runtime` (`10Hz MissionStatus`)."""
        if zone_h_status == SceneSafetyStatus.HUMAN_PRESENT:
            self.confirmed_token = None
        if runtime_s2_token != self.active_s2_token:
            self.active_s2_token = runtime_s2_token
            self.confirmed_token = None
        return self.active_s2_token

    def arm_for_s2(self, runtime_token: str | None = None) -> str:
        """Sync with runtime token (or mint standalone fallback token when unit-tested without runtime)."""
        self.active_s2_token = runtime_token or f"s2_{uuid.uuid4().hex[:10]}"
        self.confirmed_token = None
        return self.active_s2_token

    def invalidate_on_human_present(self, replacement_runtime_token: str | None = None) -> str | None:
        if self.active_s2_token is not None:
            self.active_s2_token = replacement_runtime_token
            self.confirmed_token = None
        return self.active_s2_token

    def submit_click(self, token: str, zone_h_status: SceneSafetyStatus) -> tuple[bool, str]:
        if not self.active_s2_token:
            return False, "REJECTED_NOT_IN_S2_WAIT_STATE"
        if zone_h_status == SceneSafetyStatus.HUMAN_PRESENT:
            self.confirmed_token = None
            return False, "REJECTED_HUMAN_PRESENT_IN_ZONE_H"
        if token != self.active_s2_token:
            return False, "REJECTED_STALE_OR_MISMATCHED_S2_TOKEN"
        self.confirmed_token = token
        return True, "ACCEPTED_FORWARDING_TO_RUNTIME_SSOT"
