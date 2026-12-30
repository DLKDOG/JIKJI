"""Dependency-free OpenAI-compatible Multimodal Client for local `vllm serve` (`127.0.0.1:8001`)."""
from __future__ import annotations

import base64
import json
import mimetypes
import os
from pathlib import Path
import re
import struct
import tempfile
from typing import Any
import urllib.error
import urllib.request
import numpy as np

from modules.common.io_png import read_rgb8_png, write_rgb8_png

THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", flags=re.DOTALL | re.IGNORECASE)


def resolve_vllm_engine_url() -> str:
    return os.environ.get("JIKJI_VLLM_ENGINE_URL", "http://127.0.0.1:8001").rstrip("/")


def _resize_rgb8_bilinear(rgb: np.ndarray, new_h: int, new_w: int) -> np.ndarray:
    """Dependency-free vectorized bilinear downsampling preserving `[0, 1000]` normalized geometry."""
    h, w, _ = rgb.shape
    ys = np.linspace(0.0, max(h - 1, 0), new_h, dtype=np.float32)
    xs = np.linspace(0.0, max(w - 1, 0), new_w, dtype=np.float32)
    y0 = np.floor(ys).astype(np.int32)
    x0 = np.floor(xs).astype(np.int32)
    y1 = np.minimum(y0 + 1, h - 1)
    x1 = np.minimum(x0 + 1, w - 1)
    wy = (ys - y0)[:, None, None]
    wx = (xs - x0)[None, :, None]

    f = rgb.astype(np.float32)
    top = (1.0 - wx) * f[y0[:, None], x0[None, :]] + wx * f[y0[:, None], x1[None, :]]
    bot = (1.0 - wx) * f[y1[:, None], x0[None, :]] + wx * f[y1[:, None], x1[None, :]]
    out = np.clip(np.rint((1.0 - wy) * top + wy * bot), 0, 255).astype(np.uint8)
    return out


def _clamp_png_bytes_max_side(raw_bytes: bytes, max_side_px: int) -> bytes:
    """Clamp oversized PNG bytes to `max(H, W) <= max_side_px` with 0ms IHDR fast-path for small images."""
    if max_side_px <= 0 or len(raw_bytes) < 24 or raw_bytes[:8] != b"\x89PNG\r\n\x1a\n":
        return raw_bytes
    w, h = struct.unpack("!II", raw_bytes[16:24])
    longest = max(int(w), int(h))
    if longest <= max_side_px:
        return raw_bytes

    scale = float(max_side_px) / float(longest)
    new_w = max(32, int(round(w * scale)))
    new_h = max(32, int(round(h * scale)))
    try:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "src.png"
            dst = Path(td) / "dst.png"
            src.write_bytes(raw_bytes)
            try:
                rgb = read_rgb8_png(src)
                resized = _resize_rgb8_bilinear(rgb, new_h, new_w)
                write_rgb8_png(dst, resized)
                return dst.read_bytes()
            except ValueError:
                from PIL import Image  # Optional `.venv` fallback for interlaced/palette PNGs

                with Image.open(src) as im:
                    im_rgb = im.convert("RGB").resize((new_w, new_h))
                    im_rgb.save(dst, format="PNG")
                return dst.read_bytes()
    except Exception:
        return raw_bytes


def encode_image_to_data_url(
    image_b64_or_url: str | None = None,
    image_path: str | Path | None = None,
    *,
    max_side_px: int | None = 768,
) -> str:
    """Normalize either a raw base64 string, `data:image/...` URL, or local image file into a Data URL."""
    if image_b64_or_url:
        s = image_b64_or_url.strip()
        if s.startswith("data:image/"):
            if max_side_px and s.startswith("data:image/png;base64,"):
                raw = base64.b64decode(s.split(",", 1)[1])
                clamped = _clamp_png_bytes_max_side(raw, int(max_side_px))
                if clamped is not raw:
                    return f"data:image/png;base64,{base64.b64encode(clamped).decode('ascii')}"
            return s
        raw = base64.b64decode(s)
        if max_side_px:
            raw = _clamp_png_bytes_max_side(raw, int(max_side_px))
        return f"data:image/png;base64,{base64.b64encode(raw).decode('ascii')}"
    if image_path is not None:
        p = Path(image_path)
        mime, _ = mimetypes.guess_type(p.name)
        mime = mime or "image/png"
        raw = p.read_bytes()
        if max_side_px and mime == "image/png":
            raw = _clamp_png_bytes_max_side(raw, int(max_side_px))
        b64 = base64.b64encode(raw).decode("ascii")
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
