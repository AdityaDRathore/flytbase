from __future__ import annotations

import re
from typing import Any

FRAME_PREFIX = re.compile(r"^frame\s*\d+\s*[:\-]\s*", re.I)

ZONE_PATTERNS = [
    (re.compile(r"\bloading bay\b", re.I), "loading_bay"),
    (re.compile(r"\bwarehouse east\b", re.I), "warehouse_east"),
    (re.compile(r"\bnorth fence\b", re.I), "north_fence"),
    (re.compile(r"\bsouth fence\b", re.I), "south_fence"),
    (re.compile(r"\bmain gate\b", re.I), "main_gate"),
    (re.compile(r"\bgarage\b", re.I), "garage"),
    (re.compile(r"\bdock\b", re.I), "dock"),
    (re.compile(r"\bgate\b", re.I), "main_gate"),
]


def claim_zone(caption: str) -> str | None:
    text = strip_frame_prefix(caption)
    if re.search(r"\bgate motion\b", text, re.I) and not re.search(r"\bmain gate\b", text, re.I):
        # Launch captions mention the gate trigger, not the camera zone.
        text_wo = re.sub(r"\bgate motion\b", "", text, flags=re.I)
    else:
        text_wo = text
    for pattern, zone_id in ZONE_PATTERNS:
        if pattern.search(text_wo):
            return zone_id
    return None

COLOR_PATTERNS = [
    (re.compile(r"\bdark blue\b", re.I), "dark blue", "blue"),
    (re.compile(r"\bblue\b", re.I), "blue", "blue"),
    (re.compile(r"\bwhite\b", re.I), "white", "white"),
    (re.compile(r"\bred\b", re.I), "red", "red"),
    (re.compile(r"\bdark\b", re.I), "dark", "dark"),
]


def strip_frame_prefix(caption: str) -> str:
    return FRAME_PREFIX.sub("", caption or "").strip()


def _color(text: str) -> tuple[str | None, str | None]:
    for pattern, raw, norm in COLOR_PATTERNS:
        if pattern.search(text):
            return raw, norm
    return None, None


def _action(text: str) -> str | None:
    lowered = text.lower()
    mapping = [
        ("loitering", "loitering"),
        ("entering", "entering"),
        ("leaving", "leaving"),
        ("parking", "parked"),
        ("parked", "parked"),
        ("driving", "driving"),
        ("unloading", "unloading"),
        ("waiting", "standing"),
        ("standing", "standing"),
        ("walking", "walking"),
        ("still", "standing"),
    ]
    for needle, action in mapping:
        if needle in lowered:
            return action
    return "unknown"


def parse_caption(caption: str) -> dict[str, Any]:
    text = strip_frame_prefix(caption)
    lowered = text.lower()
    observations: list[dict[str, Any]] = []
    color_raw, color_norm = _color(text)
    action = _action(text)

    empty = any(
        phrase in lowered
        for phrase in (
            "no activity",
            "no vehicles",
            "no people",
            "no traffic",
            "empty",
            "clear",
            "quiet",
            "no camera coverage",
        )
    )

    person_hit = bool(re.search(r"\b(person|worker|workers|people)\b", lowered))
    van_hit = bool(re.search(r"\bvan\b", lowered))
    pickup_hit = bool(re.search(r"\bpickup\b", lowered))
    f150_hit = bool(re.search(r"\bf-?150\b", lowered))
    truck_hit = bool(re.search(r"\btruck\b", lowered))
    sedan_hit = bool(re.search(r"\b(sedan|car)\b", lowered))
    ford_hit = bool(re.search(r"\bford\b", lowered))

    if person_hit:
        clothing = None
        if "hi-vis" in lowered or "hi vis" in lowered:
            clothing = "hi-vis"
        elif "dark clothing" in lowered or (color_norm == "dark"):
            clothing = "dark clothing"
        observations.append(
            {
                "obs_id": "obs_person",
                "object_class": "person",
                "subclass": "worker" if "worker" in lowered else "person",
                "color_raw": color_raw if clothing == "dark clothing" else None,
                "color_norm": "dark" if clothing == "dark clothing" else None,
                "make_raw": None,
                "make_norm": None,
                "model_raw": None,
                "model_norm": None,
                "action": action if action != "unknown" else "standing",
                "attributes": {"clothing": clothing} if clothing else {},
                "confidence": 0.86,
            }
        )

    vehicle_subclass = None
    if f150_hit or pickup_hit or truck_hit:
        vehicle_subclass = "pickup" if pickup_hit or f150_hit else "truck"
    elif van_hit:
        vehicle_subclass = "van"
    elif sedan_hit:
        vehicle_subclass = "sedan"

    if vehicle_subclass:
        model_raw = "F-150" if re.search(r"\bf-150\b", lowered) else ("F150" if f150_hit else None)
        observations.append(
            {
                "obs_id": "obs_vehicle",
                "object_class": "vehicle",
                "subclass": vehicle_subclass,
                "color_raw": color_raw,
                "color_norm": color_norm if color_norm != "dark" else color_norm,
                "make_raw": "Ford" if ford_hit or f150_hit else None,
                "make_norm": "ford" if ford_hit or f150_hit else None,
                "model_raw": model_raw,
                "model_norm": "f150" if f150_hit else None,
                "action": action,
                "attributes": {},
                "confidence": 0.9,
            }
        )

    if not observations and empty:
        observations.append(
            {
                "obs_id": "obs_none",
                "object_class": "none",
                "subclass": None,
                "color_raw": None,
                "color_norm": None,
                "make_raw": None,
                "make_norm": None,
                "model_raw": None,
                "model_norm": None,
                "action": None,
                "attributes": {},
                "confidence": 0.8,
            }
        )

    tokens: set[str] = set()
    for obs in observations:
        if obs["object_class"] == "person":
            tokens.add("person")
        if obs["object_class"] == "vehicle":
            tokens.add("vehicle")
            if obs["subclass"] in {"pickup", "truck"} or obs["model_norm"] == "f150":
                tokens.add("truck")
                tokens.add("pickup")
            if obs["subclass"] == "van":
                tokens.add("van")
                tokens.add("truck")
            if obs["subclass"] == "sedan":
                tokens.add("sedan")
            if obs["make_norm"]:
                tokens.add(obs["make_norm"])
            if obs["model_norm"]:
                tokens.add(obs["model_norm"])
            if obs["color_norm"]:
                tokens.add(obs["color_norm"])

    return {
        "caption_clean": text,
        "caption_zone_claim": claim_zone(caption),
        "observations": observations,
        "indexed_objects": sorted(tokens),
        "finding": "activity" if any(o["object_class"] != "none" for o in observations) else "clear",
    }


def canonical_label(obs: dict[str, Any]) -> str:
    if obs["object_class"] == "person":
        clothing = (obs.get("attributes") or {}).get("clothing")
        if clothing == "hi-vis":
            return "Worker in hi-vis vest"
        if clothing == "dark clothing":
            return "Person in dark clothing"
        return "Person"
    parts = []
    if obs.get("color_norm") == "blue":
        parts.append("Blue")
    elif obs.get("color_raw"):
        parts.append(obs["color_raw"].title())
    if obs.get("make_norm") == "ford":
        parts.append("Ford")
    if obs.get("model_norm") == "f150":
        parts.append("F150")
    elif obs.get("subclass") == "pickup":
        parts.append("pickup")
    elif obs.get("subclass") == "van":
        parts.append("van")
    elif obs.get("subclass") == "truck":
        parts.append("truck")
    elif obs.get("subclass") == "sedan":
        parts.append("sedan")
    else:
        parts.append("vehicle")
    return " ".join(parts)
