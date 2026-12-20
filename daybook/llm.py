from __future__ import annotations

import json
import os
from typing import Any

import httpx

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"


def api_key() -> str | None:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    return key or None


def mode() -> str:
    return "live_ai" if api_key() else "deterministic_fallback"


def generate_text(prompt: str) -> str | None:
    key = api_key()
    if not key:
        return None
    try:
        response = httpx.post(
            GEMINI_URL,
            params={"key": key},
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=12.0,
        )
        response.raise_for_status()
        data = response.json()
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:
        return None


def analyze_image(image_bytes: bytes, mime_type: str = "image/jpeg") -> dict[str, Any] | None:
    key = api_key()
    if not key:
        return None
    import base64

    prompt = (
        "Extract a security observation from this drone frame. "
        "Return JSON only with keys caption, objects (array of strings), zone_guess. "
        "Caption should be one sentence."
    )
    try:
        response = httpx.post(
            GEMINI_URL,
            params={"key": key},
            json={
                "contents": [
                    {
                        "parts": [
                            {"text": prompt},
                            {
                                "inline_data": {
                                    "mime_type": mime_type,
                                    "data": base64.b64encode(image_bytes).decode("ascii"),
                                }
                            },
                        ]
                    }
                ]
            },
            timeout=20.0,
        )
        response.raise_for_status()
        text = response.json()["candidates"][0]["content"]["parts"][0]["text"]
        cleaned = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        parsed = json.loads(cleaned)
        parsed["mode"] = "live_ai"
        return parsed
    except Exception:
        return None
