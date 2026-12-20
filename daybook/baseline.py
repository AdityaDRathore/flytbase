from __future__ import annotations

from typing import Any

from daybook.perception import parse_caption
from daybook.scenario import day_ticks


def run_baseline(ticks: list[dict] | None = None) -> dict[str, Any]:
    ticks = ticks or day_ticks()
    logs = []
    alerts = []
    vehicles = []
    processed = 0
    south_mentions = 0
    for tick in ticks:
        processed += 1
        caption = tick["caption"]
        parsed = parse_caption(caption)
        hour = tick["ts"][11:16]
        zone_claim = parsed["caption_zone_claim"] or tick["telemetry"]["zone_id"]
        if "south fence" in caption.lower():
            south_mentions += 1
        for obs in parsed["observations"]:
            if obs["object_class"] == "vehicle":
                vehicles.append(caption)
                logs.append(f"{caption} @ {hour}")
            if obs["object_class"] == "person" and zone_claim == "main_gate":
                alerts.append(
                    {
                        "title": f"Person at main gate, {hour}.",
                        "rule_id": "keyword_person_gate",
                        "ts": tick["ts"],
                    }
                )
                if "loiter" in caption.lower() or hour >= "00:00" and hour < "06:00":
                    alerts.append(
                        {
                            "title": f"Person loitering at main gate, {hour}.",
                            "rule_id": "keyword_loiter",
                            "ts": tick["ts"],
                        }
                    )
        if tick["telemetry"]["battery_pct"] <= 20 and tick["telemetry"]["flight_state"] not in {"docked", "charging"}:
            alerts.append({"title": f"Low battery, {hour}.", "rule_id": "low_battery", "ts": tick["ts"]})
    unique_vehicle_captions = sorted(set(vehicles))
    south_clear = south_mentions == 0
    return {
        "logs": logs,
        "alerts": alerts,
        "vehicle_sightings": unique_vehicle_captions,
        "vehicle_count_guess": len(unique_vehicle_captions),
        "south_fence_assumed_clear": south_clear,
        "processed_full": processed,
        "delta_skipped": 0,
        "frames": len(ticks),
    }
