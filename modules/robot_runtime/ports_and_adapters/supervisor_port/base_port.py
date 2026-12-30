"""Abstract Supervisor Port contract keeping `robot_runtime` operational even when `Control Tower` & `vLLM` are OFF."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Sequence

from modules.common.contracts.tier1_schemas import (
    AdvisoryResponse,
    GroundingAndTuningResponse,
    SceneSafetyStatus,
)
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
        roi_image_path: str | None = None,
        image_b64: str | None = None,
    ) -> AdvisoryResponse:
        """Request asynchronous scene exception advisory while enforcing 1st-line One-Way Fail-Safe."""

    @abstractmethod
    def request_grounding_and_tuning(
        self,
        *,
        dispatch_id: str,
        subskill_id: str,
        target_hint: str = "",
        camera_role: str = "d405_gripper",
        retry_attempt: int = 0,
        failure_context: str = "",
        first_line_status: SceneSafetyStatus = SceneSafetyStatus.CLEAR,
        roi_image_path: str | None = None,
        image_b64: str | None = None,
    ) -> GroundingAndTuningResponse:
        """Request 1-Pass Level 3 `[0, 1000]` 2D visual grounding and tighten-only skill parameter tuning (`C01 v1`)."""

    @abstractmethod
    def request_scale_lcd_ocr(
        self,
        *,
        dispatch_id: str,
        toner_slot: str = "K",
        image_paths: Sequence[str] | None = None,
        images_b64: Sequence[str] | None = None,
        frame_readings_g: Sequence[float] | None = None,
    ) -> dict[str, Any]:
        """Request Task 3-C `Zone_L` 5-frame majority-voting digital scale LCD VLM-OCR."""
