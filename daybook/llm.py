from __future__ import annotations

import json
import os
from typing import Any

import httpx

# gemini-2.0-flash is retired. Prefer a current Flash model, then fall back if it is overloaded.
GEMINI_MODELS = (
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
)


def api_key() -> str | None:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    return key or None


def mode() -> str:
    return "live_ai" if api_key() else "deterministic_fallback"


def _generate(parts: list[dict[str, Any]], timeout: float) -> str | None:
    key = api_key()
    if not key:
        return None
    payload = {"contents": [{"parts": parts}]}
    for model in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        try:
            response = httpx.post(url, params={"key": key}, json=payload, timeout=timeout)
            if response.status_code in {404, 429, 503}:
                continue
            response.raise_for_status()
            data = response.json()
            return data["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception:
            continue
    return None


def generate_text(prompt: str) -> str | None:
    return _generate([{"text": prompt}], timeout=25.0)


def analyze_image(image_bytes: bytes, mime_type: str = "image/jpeg") -> dict[str, Any] | None:
    import base64

    prompt = (
        "Extract a security observation from this drone frame. "
        "Return JSON only with keys caption, objects (array of strings), zone_guess. "
        "Caption should be one sentence."
    )
    text = _generate(
        [
            {"text": prompt},
            {
                "inline_data": {
                    "mime_type": mime_type,
                    "data": base64.b64encode(image_bytes).decode("ascii"),
                }
            },
        ],
        timeout=30.0,
    )
    if not text:
        return None
    try:
        cleaned = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        parsed = json.loads(cleaned)
        parsed["mode"] = "live_ai"
        return parsed
    except Exception:
        return None
