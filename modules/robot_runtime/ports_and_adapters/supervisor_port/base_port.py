"""Abstract Supervisor Port contract keeping `robot_runtime` operational even when `Control Tower` & `vLLM` are OFF."""
from __future__ import annotations

from abc import ABC, abstractmethod

from modules.common.contracts.tier1_schemas import AdvisoryResponse, SceneSafetyStatus
from modules.common.workcell.zones import ZoneId


class SupervisorPort(ABC):
    port_name: str = "base"

    @abstractmethod
    def request_exception_advisory(
        self,
        *,
        dispatch_id: str,
        active_task: str,
        trigger_zone: ZoneId,
        first_line_status: SceneSafetyStatus,
    ) -> AdvisoryResponse:
        """Request asynchronous scene exception advisory while enforcing 1st-line One-Way Fail-Safe."""
