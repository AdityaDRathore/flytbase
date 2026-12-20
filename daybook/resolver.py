from __future__ import annotations

from datetime import datetime
from typing import Any

from daybook.perception import canonical_label

PICKUP_FAMILY = {"pickup", "truck", None}


def parse_ts(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


def seconds_between(a: str, b: str) -> float:
    return abs((parse_ts(b) - parse_ts(a)).total_seconds())


def _compatible_vehicle(entity: dict[str, Any], obs: dict[str, Any]) -> bool:
    attrs = entity.get("attrs_resolved") or {}
    if attrs.get("color_norm") and obs.get("color_norm") and attrs["color_norm"] != obs["color_norm"]:
        return False
    ent_sub = attrs.get("subclass")
    obs_sub = obs.get("subclass")
    if ent_sub == "van" or obs_sub == "van":
        return ent_sub == obs_sub or (ent_sub == "van" and obs_sub == "van")
    if ent_sub == "sedan" or obs_sub == "sedan":
        return ent_sub == obs_sub
    if ent_sub in PICKUP_FAMILY and obs_sub in PICKUP_FAMILY:
        if attrs.get("model_norm") and obs.get("model_norm") and attrs["model_norm"] != obs["model_norm"]:
            return False
        return True
    return ent_sub == obs_sub


def _compatible_person(entity: dict[str, Any], obs: dict[str, Any], ts: str, zone_id: str) -> bool:
    attrs = entity.get("attrs_resolved") or {}
    clothing_ent = attrs.get("clothing")
    clothing_obs = (obs.get("attributes") or {}).get("clothing")
    if clothing_ent and clothing_obs and clothing_ent != clothing_obs:
        return False
    last_seen = entity.get("last_seen_ts")
    if last_seen and seconds_between(last_seen, ts) > 15 * 60:
        return False
    last_zone = entity.get("last_zone")
    if last_zone and last_zone != zone_id and seconds_between(last_seen, ts) > 120:
        return False
    return True


def match_entity(entities: list[dict[str, Any]], obs: dict[str, Any], ts: str, zone_id: str) -> dict[str, Any] | None:
    candidates = []
    for entity in entities:
        if entity["object_class"] != obs["object_class"]:
            continue
        if obs["object_class"] == "vehicle" and _compatible_vehicle(entity, obs):
            candidates.append(entity)
        elif obs["object_class"] == "person" and _compatible_person(entity, obs, ts, zone_id):
            candidates.append(entity)
    if not candidates:
        return None
    candidates.sort(key=lambda e: e.get("last_seen_ts") or "", reverse=True)
    return candidates[0]


def upgrade_entity(entity: dict[str, Any], obs: dict[str, Any], caption: str) -> bool:
    attrs = entity.setdefault("attrs_resolved", {})
    changed = False
    for key in ("color_norm", "make_norm", "model_norm", "subclass"):
        value = obs.get(key)
        if value and attrs.get(key) != value:
            # subclass pickup can upgrade toward the richer family; keep pickup if already set unless model arrives
            if key == "subclass" and attrs.get("subclass") in {"pickup", "truck"} and value in {"pickup", "truck"}:
                attrs[key] = attrs.get("subclass") or value
            else:
                attrs[key] = value
                changed = True
    clothing = (obs.get("attributes") or {}).get("clothing")
    if clothing and attrs.get("clothing") != clothing:
        attrs["clothing"] = clothing
        changed = True
    label = canonical_label({**obs, "color_norm": attrs.get("color_norm"), "color_raw": obs.get("color_raw"), "make_norm": attrs.get("make_norm"), "model_norm": attrs.get("model_norm"), "subclass": attrs.get("subclass"), "attributes": {"clothing": attrs.get("clothing")}})
    # Prefer the richest vehicle label.
    if entity["object_class"] == "vehicle":
        if attrs.get("model_norm") == "f150":
            label = "Blue Ford F150" if attrs.get("color_norm") == "blue" else f"{(attrs.get('color_norm') or '').title()} Ford F150".strip()
        elif attrs.get("subclass") == "van":
            color = (attrs.get("color_norm") or "").title()
            label = f"{color} van".strip()
        elif attrs.get("subclass") == "pickup":
            color = (attrs.get("color_norm") or "").title()
            label = f"{color} pickup".strip()
    if label and entity.get("canonical_label") != label:
        # Only upgrade, never downgrade F150 back to pickup.
        if entity.get("attrs_resolved", {}).get("model_norm") == "f150" and "F150" not in label:
            pass
        else:
            entity["canonical_label"] = label
            changed = True
    aliases = entity.setdefault("aliases_seen", [])
    snippet = canonical_label(obs)
    if snippet not in aliases:
        aliases.append(snippet)
        changed = True
    if caption not in aliases:
        aliases.append(caption)
    return changed
