"""Dependency-free OpenAI-compatible Multimodal Client for local `vllm serve` (`127.0.0.1:8001`)."""
from __future__ import annotations

import base64
import json
import mimetypes
import os
from pathlib import Path
import re
from typing import Any
import urllib.error
import urllib.request

THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", flags=re.DOTALL | re.IGNORECASE)


def resolve_vllm_engine_url() -> str:
    return os.environ.get("JIKJI_VLLM_ENGINE_URL", "http://127.0.0.1:8001").rstrip("/")


def encode_image_to_data_url(image_b64_or_url: str | None = None, image_path: str | Path | None = None) -> str:
    """Normalize either a raw base64 string, `data:image/...` URL, or local image file into a Data URL."""
    if image_b64_or_url:
        s = image_b64_or_url.strip()
        if s.startswith("data:image/"):
            return s
        return f"data:image/png;base64,{s}"
    if image_path is not None:
        p = Path(image_path)
        mime, _ = mimetypes.guess_type(p.name)
        mime = mime or "image/png"
        b64 = base64.b64encode(p.read_bytes()).decode("ascii")
        return f"data:{mime};base64,{b64}"
    raise ValueError("Either image_b64_or_url or image_path must be provided.")


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse JSON cleanly even if a reasoning model emits `<think>...</think>` or markdown code fences."""
    cleaned = THINK_BLOCK_RE.sub("", raw_text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        parsed = json.loads(cleaned[start : end + 1])
        if isinstance(parsed, dict):
            return parsed
    raise ValueError(f"Could not extract JSON object from VLM output: {raw_text!r}")


class LocalVllmEngineClient:
    """Talks to the internal `vllm serve` OpenAI endpoint (`127.0.0.1:8001`) over stdlib HTTP."""

    def __init__(self, engine_url: str | None = None, timeout_sec: float = 90.0) -> None:
        self.engine_url = (engine_url or resolve_vllm_engine_url()).rstrip("/")
        self.timeout_sec = float(timeout_sec)
        self._cached_model_id: str | None = None

    def get_active_model(self, timeout_sec: float = 1.0, *, refresh: bool = False) -> str | None:
        """Return the currently served model ID if `vllm serve` is online, else `None`."""
        if self._cached_model_id and not refresh:
            return self._cached_model_id
        try:
            with urllib.request.urlopen(f"{self.engine_url}/v1/models", timeout=timeout_sec) as res:
                if res.status != 200:
                    return None
                payload = json.loads(res.read().decode("utf-8"))
                models = payload.get("data") or []
                if models and isinstance(models[0], dict):
                    mid = str(models[0].get("id") or "")
                    if mid:
                        self._cached_model_id = mid
                        return mid
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            return None
        return None

    def is_online(self) -> bool:
        return self.get_active_model(timeout_sec=0.8, refresh=True) is not None

    def chat_structured_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_name: str,
        json_schema: dict[str, Any],
        image_data_urls: list[str] | None = None,
        max_tokens: int = 256,
        temperature: float = 0.0,
        model_override: str | None = None,
    ) -> dict[str, Any]:
        model_id = model_override or self.get_active_model(timeout_sec=2.0) or os.environ.get(
            "JIKJI_VLLM_MODEL", "Qwen/Qwen3-VL-4B-Instruct"
        )

        user_content: list[dict[str, Any]] | str
        if image_data_urls:
            blocks: list[dict[str, Any]] = [
                {"type": "image_url", "image_url": {"url": url}} for url in image_data_urls
            ]
            blocks.append({"type": "text", "text": user_prompt})
            user_content = blocks
        else:
            user_content = user_prompt

        req_body: dict[str, Any] = {
            "model": model_id,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            "temperature": float(temperature),
            "max_tokens": int(max_tokens),
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_name,
                    "schema": json_schema,
                },
            },
        }
        raw_resp = self._post_completions(req_body)
        content = str(raw_resp["choices"][0]["message"]["content"])
        return extract_json_object(content)

    def _post_completions(self, body: dict[str, Any]) -> dict[str, Any]:
        req = urllib.request.Request(
            f"{self.engine_url}/v1/chat/completions",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_sec) as res:
            return json.loads(res.read().decode("utf-8"))
