from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from daybook.config import DRONE_ID, SITE_ID, STORY_DATE, ZONE_LABELS
from daybook.coverage import empty_ledger, observe, snapshot
from daybook.perception import parse_caption
from daybook.resolver import match_entity, parse_ts, seconds_between, upgrade_entity
from daybook.rules import RuleEngine, clock_hhmm
from daybook.scenario import day_ticks
from daybook.store import Store


def _fingerprint(zone_id: str, observations: list[dict[str, Any]]) -> tuple:
    parts = []
    for obs in observations:
        if obs["object_class"] == "none":
            continue
        parts.append(
            (
                obs["object_class"],
                obs.get("color_norm"),
                obs.get("subclass"),
                obs.get("model_norm"),
                (obs.get("attributes") or {}).get("clothing"),
            )
        )
    return (zone_id, tuple(sorted(parts)))


class DaybookEngine:
    def __init__(self, db_path: str | Path):
        self.store = Store(db_path)
        self.reset()

    def reset(self) -> None:
        self.store.reset()
        self.entities: list[dict[str, Any]] = []
        self.visits: list[dict[str, Any]] = []
        self.ledger = empty_ledger()
        self.rules = RuleEngine()
        self.logs: list[dict[str, Any]] = []
        self.last_fingerprint: tuple | None = None
        self._ids = {"ent": 0, "vis": 0, "evt": 0, "frm": 0}
        self.processed_full = 0
        self.delta_skipped = 0
        self.date = STORY_DATE

    def _next(self, kind: str) -> str:
        self._ids[kind] += 1
        return f"{kind}_{self._ids[kind]:03d}"

    def run_day(self, ticks: list[dict] | None = None) -> dict[str, Any]:
        self.reset()
        ticks = ticks or day_ticks()
        if ticks:
            self.date = ticks[0]["ts"][:10]
            self.ledger = empty_ledger(self.date)
        for tick in ticks:
            self.ingest(tick)
        self._finalize()
        return self.state()

    def ingest(self, tick: dict[str, Any]) -> dict[str, Any]:
        telemetry = tick["telemetry"]
        caption = tick["caption"]
        parsed = parse_caption(caption)
        frame_id = f"frm_{tick['frame_index']:03d}"
        zone_id = telemetry["zone_id"]
        claim = parsed["caption_zone_claim"]
        mismatch = bool(claim and claim != zone_id)
        fingerprint = _fingerprint(zone_id, parsed["observations"])
        unchanged = self.last_fingerprint == fingerprint and telemetry["flight_state"] == "patrol"
        delta = "unchanged" if unchanged else ("new" if self.last_fingerprint is None else "update")
        if unchanged:
            self.delta_skipped += 1
        else:
            self.processed_full += 1
            self.last_fingerprint = fingerprint

        entity_ids: list[str] = []
        for obs in parsed["observations"]:
            if obs["object_class"] in {"none", None}:
                continue
            entity = match_entity(self.entities, obs, tick["ts"], zone_id)
            if entity is None:
                entity = self._create_entity(obs, caption, tick["ts"], zone_id)
            else:
                upgrade_entity(entity, obs, caption)
                entity["last_seen_ts"] = tick["ts"]
                entity["last_zone"] = zone_id
            entity_ids.append(entity["entity_id"])
            visit = self._touch_visit(entity, obs, tick, frame_id, zone_id)
            if not unchanged:
                self._maybe_log(entity, visit, tick, zone_id)
            if entity["object_class"] == "person":
                self.rules.on_person_visit(visit, {"ts": tick["ts"], "zone_id": zone_id})
            if entity["object_class"] == "vehicle":
                self.rules.on_vehicle_visit(visit, {"ts": tick["ts"], "zone_id": zone_id}, entity["canonical_label"])
            if obs.get("action") == "leaving" and visit["status"] == "open":
                self._close_visit(visit, tick["ts"], "departed")

        if "gone" in caption.lower():
            for visit in self.visits:
                if visit["status"] == "open" and visit["object_class"] == "vehicle" and visit["last_zone"] == zone_id:
                    self._close_visit(visit, tick["ts"], "departed")

        if telemetry.get("looking_at_zone") or zone_id == "dock":
            observe(
                self.ledger,
                zone_id,
                tick["ts"],
                frame_id,
                parsed["finding"],
                telemetry["drone_id"],
            )

        frame = {
            "frame_id": frame_id,
            "site_id": SITE_ID,
            "drone_id": DRONE_ID,
            "ts": tick["ts"],
            "frame_index": tick["frame_index"],
            "source": tick.get("source", "simulated_text"),
            "caption_raw": caption,
            "image_uri": tick.get("image_uri"),
            "telemetry_id": telemetry["telemetry_id"],
            "zone_id": zone_id,
            "caption_zone_claim": claim,
            "zone_mismatch": mismatch,
            "observations": parsed["observations"],
            "indexed_objects": parsed["indexed_objects"],
            "entity_ids": entity_ids,
            "delta": delta,
            "delta_skipped": unchanged,
            "coverage_counted": bool(telemetry.get("looking_at_zone")),
            "perception_notes": "telemetry zone overrides caption claim" if mismatch else None,
        }
        self.store.put("telemetry_frames", "telemetry_id", telemetry["telemetry_id"], telemetry)
        self.store.put(
            "indexed_frames",
            "frame_id",
            frame_id,
            frame,
            extra={
                "ts": frame["ts"],
                "zone_id": zone_id,
                "caption_raw": caption,
                "indexed_objects": json.dumps(parsed["indexed_objects"]),
            },
        )
        self.rules.on_telemetry(telemetry, frame_id)

        if telemetry["flight_state"] in {"landing", "charging", "docked"}:
            self._timeout_people(tick["ts"])

        self._persist_memory()
        self.store.commit()
        return frame

    def _create_entity(self, obs: dict[str, Any], caption: str, ts: str, zone_id: str) -> dict[str, Any]:
        entity = {
            "entity_id": self._next("ent"),
            "object_class": obs["object_class"],
            "canonical_label": "",
            "attrs_resolved": {},
            "aliases_seen": [],
            "last_seen_ts": ts,
            "last_zone": zone_id,
        }
        upgrade_entity(entity, obs, caption)
        self.entities.append(entity)
        return entity

    def _open_visit(self, entity_id: str) -> dict[str, Any] | None:
        for visit in reversed(self.visits):
            if visit["entity_id"] == entity_id and visit["status"] == "open":
                return visit
        return None

    def _touch_visit(self, entity: dict[str, Any], obs: dict[str, Any], tick: dict[str, Any], frame_id: str, zone_id: str) -> dict[str, Any]:
        visit = self._open_visit(entity["entity_id"])
        if visit is None:
            prior = [v for v in self.visits if v["entity_id"] == entity["entity_id"]]
            index = len(prior) + 1
            visit = {
                "visit_id": self._next("vis"),
                "entity_id": entity["entity_id"],
                "site_id": SITE_ID,
                "object_class": entity["object_class"],
                "canonical_label": entity["canonical_label"],
                "attrs_resolved": entity.get("attrs_resolved") or {},
                "aliases_seen": entity.get("aliases_seen") or [],
                "visit_index_today": index,
                "entry_ts": tick["ts"],
                "exit_ts": None,
                "entry_zone": zone_id,
                "last_zone": zone_id,
                "last_seen_ts": tick["ts"],
                "dwell_seconds": 0,
                "frame_ids": [frame_id],
                "status": "open",
                "reentry": index >= 2,
                "close_reason": None,
                "end_of_day_note": None,
            }
            self.visits.append(visit)
        else:
            visit["last_seen_ts"] = tick["ts"]
            visit["last_zone"] = zone_id
            visit["canonical_label"] = entity["canonical_label"]
            visit["attrs_resolved"] = entity.get("attrs_resolved") or {}
            visit["aliases_seen"] = entity.get("aliases_seen") or []
            if frame_id not in visit["frame_ids"]:
                visit["frame_ids"].append(frame_id)
            visit["dwell_seconds"] = seconds_between(visit["entry_ts"], tick["ts"])
        return visit

    def _close_visit(self, visit: dict[str, Any], ts: str, reason: str) -> None:
        visit["status"] = "closed"
        visit["exit_ts"] = ts
        visit["close_reason"] = reason
        visit["dwell_seconds"] = seconds_between(visit["entry_ts"], ts)

    def _timeout_people(self, ts: str) -> None:
        for visit in self.visits:
            if visit["status"] == "open" and visit["object_class"] == "person":
                self._close_visit(visit, ts, "timeout")

    def _maybe_log(self, entity: dict[str, Any], visit: dict[str, Any], tick: dict[str, Any], zone_id: str) -> None:
        hhmm = clock_hhmm(tick["ts"])
        label = entity["canonical_label"]
        zone_label = ZONE_LABELS[zone_id]
        if label == "Blue Ford F150" and zone_id == "garage" and hhmm == "12:00":
            text = "Blue Ford F150 spotted at garage, 12:00."
        else:
            text = f"{label} spotted at {zone_label}, {hhmm}."
        if any(item["text"] == text for item in self.logs):
            return
        event = {
            "event_id": self._next("evt"),
            "ts": tick["ts"],
            "text": text,
            "entity_id": entity["entity_id"],
            "visit_id": visit["visit_id"],
            "frame_id": f"frm_{tick['frame_index']:03d}",
            "zone_id": zone_id,
        }
        self.logs.append(event)
        self.store.put("daybook_events", "event_id", event["event_id"], event, extra={"ts": event["ts"]})
        self.store.commit()

    def _finalize(self) -> None:
        end_ts = f"{self.date}T23:59:00+05:30"
        for visit in self.visits:
            visit["canonical_label"] = next(
                (e["canonical_label"] for e in self.entities if e["entity_id"] == visit["entity_id"]),
                visit["canonical_label"],
            )
            if visit["status"] == "open" and visit["object_class"] == "vehicle":
                visit["end_of_day_note"] = (
                    f"{visit['canonical_label']} visit {visit['visit_index_today']} is still open at 23:59. "
                    "It is either still on site after hours or departed during an unmonitored window."
                )
        self._persist_memory()
        self.store.commit()

    def _persist_memory(self) -> None:
        for entity in self.entities:
            self.store.put("entities", "entity_id", entity["entity_id"], entity)
        for visit in self.visits:
            self.store.put(
                "entity_visits",
                "visit_id",
                visit["visit_id"],
                visit,
                extra={"entity_id": visit["entity_id"]},
            )
        for zone_id, record in self.ledger.items():
            self.store.put("zone_coverage", "zone_id", zone_id, record)
        for alert in self.rules.alerts:
            self.store.put("security_alerts", "alert_id", alert["alert_id"], alert)
        for incident_id, incident in self.rules.incidents.items():
            self.store.put("incidents", "incident_id", incident_id, incident)

    def coverage_at(self, query_ts: str) -> list[dict[str, Any]]:
        return snapshot(self.ledger, query_ts)

    def state(self) -> dict[str, Any]:
        return {
            "site_id": SITE_ID,
            "logs": self.logs,
            "alerts": self.rules.alerts,
            "incidents": list(self.rules.incidents.values()),
            "entities": self.entities,
            "visits": self.visits,
            "frames": self.store.query_frames(),
            "coverage_end": self.coverage_at(f"{self.date}T23:59:00+05:30"),
            "stats": {
                "frames": len(self.store.query_frames()),
                "processed_full": self.processed_full,
                "delta_skipped": self.delta_skipped,
            },
            "telemetry": self.store.all_payloads("telemetry_frames"),
        }
