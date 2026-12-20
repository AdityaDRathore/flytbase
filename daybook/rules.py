from __future__ import annotations

from datetime import datetime, time
from typing import Any

from daybook.config import (
    AFTER_HOURS_END,
    AFTER_HOURS_START,
    LOITER_DWELL_SECONDS,
    LOW_BATTERY_PCT,
    RESTRICTED_ZONES,
    SITE_ID,
    ZONE_LABELS,
)


def is_after_hours(ts: str) -> bool:
    clock = datetime.fromisoformat(ts).timetz().replace(tzinfo=None)
    return clock >= AFTER_HOURS_START or clock < AFTER_HOURS_END


def clock_hhmm(ts: str) -> str:
    return datetime.fromisoformat(ts).strftime("%H:%M")


class RuleEngine:
    def __init__(self) -> None:
        self.alerts: list[dict[str, Any]] = []
        self.incidents: dict[str, dict[str, Any]] = {}
        self._keys: set[str] = set()
        self._seq = 0

    def _id(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}_{self._seq:03d}"

    def _add(self, alert: dict[str, Any]) -> dict[str, Any] | None:
        key = alert["dedupe_key"]
        if key in self._keys:
            return None
        self._keys.add(key)
        self.alerts.append(alert)
        incident = self.incidents.setdefault(
            alert["incident_id"],
            {
                "incident_id": alert["incident_id"],
                "title": alert["title"],
                "severity": alert["severity"],
                "alert_ids": [],
                "zone_id": alert.get("zone_id"),
                "status": "open",
            },
        )
        incident["alert_ids"].append(alert["alert_id"])
        incident["title"] = alert["title"]
        incident["severity"] = alert["severity"]
        return alert

    def on_person_visit(self, visit: dict[str, Any], frame: dict[str, Any]) -> list[dict[str, Any]]:
        raised = []
        zone_id = frame["zone_id"]
        ts = frame["ts"]
        if zone_id not in RESTRICTED_ZONES or not is_after_hours(ts):
            return raised
        incident_id = f"inc_person_{visit['entity_id']}_{zone_id}"
        medium = self._add(
            {
                "alert_id": self._id("al"),
                "site_id": SITE_ID,
                "incident_id": incident_id,
                "escalated_from": None,
                "rule_id": "after_hours_person",
                "severity": "medium",
                "title": f"Person at {ZONE_LABELS[zone_id]} after hours, {clock_hhmm(visit['entry_ts'])}.",
                "ts_event_start": visit["entry_ts"],
                "ts_raised": ts,
                "zone_id": zone_id,
                "entity_id": visit["entity_id"],
                "visit_id": visit["visit_id"],
                "evidence_frame_ids": list(visit["frame_ids"]),
                "recommendation": None,
                "recommendation_source": None,
                "decided_by": "rule_engine",
                "status": "open",
                "dedupe_key": f"after_hours_person:{visit['visit_id']}",
            }
        )
        if medium:
            raised.append(medium)
        if visit["dwell_seconds"] >= LOITER_DWELL_SECONDS:
            parent = next((a for a in self.alerts if a["rule_id"] == "after_hours_person" and a["visit_id"] == visit["visit_id"]), None)
            critical = self._add(
                {
                    "alert_id": self._id("al"),
                    "site_id": SITE_ID,
                    "incident_id": incident_id,
                    "escalated_from": parent["alert_id"] if parent else None,
                    "rule_id": "loiter_after_hours",
                    "severity": "critical",
                    "title": f"Person loitering at {ZONE_LABELS[zone_id]}, {clock_hhmm(visit['entry_ts'])}.",
                    "ts_event_start": visit["entry_ts"],
                    "ts_raised": ts,
                    "zone_id": zone_id,
                    "entity_id": visit["entity_id"],
                    "visit_id": visit["visit_id"],
                    "evidence_frame_ids": list(visit["frame_ids"]),
                    "recommendation": None,
                    "recommendation_source": None,
                    "decided_by": "rule_engine",
                    "status": "open",
                    "dedupe_key": f"loiter_after_hours:{visit['visit_id']}",
                }
            )
            if critical:
                raised.append(critical)
        return raised

    def on_vehicle_visit(self, visit: dict[str, Any], frame: dict[str, Any], label: str) -> dict[str, Any] | None:
        if not visit.get("reentry"):
            return None
        return self._add(
            {
                "alert_id": self._id("al"),
                "site_id": SITE_ID,
                "incident_id": f"inc_reentry_{visit['entity_id']}_{visit['visit_index_today']}",
                "escalated_from": None,
                "rule_id": "vehicle_reentry",
                "severity": "medium",
                "title": f"{label} entered again, {clock_hhmm(visit['entry_ts'])}.",
                "ts_event_start": visit["entry_ts"],
                "ts_raised": frame["ts"],
                "zone_id": frame["zone_id"],
                "entity_id": visit["entity_id"],
                "visit_id": visit["visit_id"],
                "evidence_frame_ids": list(visit["frame_ids"]),
                "recommendation": None,
                "recommendation_source": None,
                "decided_by": "rule_engine",
                "status": "open",
                "dedupe_key": f"vehicle_reentry:{visit['visit_id']}",
            }
        )

    def on_telemetry(self, telemetry: dict[str, Any], frame_id: str) -> dict[str, Any] | None:
        if telemetry["flight_state"] in {"docked", "charging"}:
            return None
        if telemetry["battery_pct"] > LOW_BATTERY_PCT:
            return None
        return self._add(
            {
                "alert_id": self._id("al"),
                "site_id": SITE_ID,
                "incident_id": f"inc_battery_{telemetry['drone_id']}",
                "escalated_from": None,
                "rule_id": "low_battery",
                "severity": "medium",
                "title": f"Low battery, returning to dock, {clock_hhmm(telemetry['ts'])}.",
                "ts_event_start": telemetry["ts"],
                "ts_raised": telemetry["ts"],
                "zone_id": telemetry["zone_id"],
                "entity_id": None,
                "visit_id": None,
                "evidence_frame_ids": [frame_id],
                "recommendation": None,
                "recommendation_source": None,
                "decided_by": "rule_engine",
                "status": "open",
                "dedupe_key": f"low_battery:{telemetry['drone_id']}:{telemetry['ts'][:10]}",
            }
        )
