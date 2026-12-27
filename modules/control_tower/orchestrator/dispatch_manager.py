"""Mode A (One-Click, 100% vLLM-independent) / Mode B (Natural Language) / Mode C (Multi-Job Queue) Dispatcher."""
from __future__ import annotations

from typing import Any
import uuid

from modules.common.contracts.tier1_schemas import CommandMode, DispatchPayload, TaskQueueItem
from modules.common.workcell.zones import CoreTaskCode
from modules.control_tower.orchestrator.vllm_client import VllmHttpClient


class DispatchManager:
    """Central Tier-1 job dispatcher keeping Mode A 100% alive even when `vllm_service` is OFF."""

    def __init__(self, vllm_client: VllmHttpClient | None = None) -> None:
        self.vllm_client = vllm_client or VllmHttpClient()

    def build_mode_a_one_click(
        self,
        task_code: str | CoreTaskCode,
        parameters: dict[str, Any] | None = None,
    ) -> DispatchPayload:
        """Mode A (`Gate 2` primary): deterministic one-click dispatch requiring zero vLLM participation."""
        code = CoreTaskCode(task_code)
        did = f"disp_modeA_{uuid.uuid4().hex[:8]}"
        return DispatchPayload(
            dispatch_id=did,
            command_mode=CommandMode.SINGLE_TASK_STANDALONE,
            task_queue=[TaskQueueItem(task_code=code, parameters=dict(parameters or {}))],
            source_utterance=f"ONE_CLICK:{code.value}",
            status="READY",
        )

    def build_mode_b_natural_language(self, utterance: str) -> DispatchPayload:
        """Mode B: delegates Korean utterance parsing to `vllm_service` with safe offline hold fallback."""
        did = f"disp_modeB_{uuid.uuid4().hex[:8]}"
        return self.vllm_client.dispatch_natural_language(utterance=utterance, dispatch_id=did)

    def build_mode_c_sequence(self, ordered_tasks: list[tuple[str | CoreTaskCode, dict[str, Any]]]) -> DispatchPayload:
        """Mode C (`Option 4`): multi-job sequential queue gated by `post_task_verifier` between tasks."""
        did = f"disp_modeC_{uuid.uuid4().hex[:8]}"
        items = [
            TaskQueueItem(
                task_code=CoreTaskCode(tc),
                parameters=dict(params),
                post_task_verifier=["front_3zone_mutex == UNLOCKED", "workcell_safety_state == CLEAR"],
            )
            for tc, params in ordered_tasks
        ]
        return DispatchPayload(
            dispatch_id=did,
            command_mode=CommandMode.MULTI_JOB_SEQUENCE,
            task_queue=items,
            source_utterance="MULTI_JOB_SEQUENCE",
            status="READY",
        )
