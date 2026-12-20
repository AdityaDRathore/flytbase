from __future__ import annotations

from datetime import datetime
from typing import Any

from daybook.config import ALL_ZONES, COVERAGE_SLA_SECONDS, RESTRICTED_ZONES, SITE_ID, STORY_DATE


def empty_ledger(date: str = STORY_DATE) -> dict[str, dict[str, Any]]:
    ledger = {}
    for zone_id in ALL_ZONES:
        ledger[zone_id] = {
            "site_id": SITE_ID,
            "zone_id": zone_id,
            "date": date,
            "restricted": zone_id in RESTRICTED_ZONES,
            "windows": [],
            "last_observed_ts": None,
            "last_finding": None,
            "observed_seconds": 0,
            "sla_seconds": COVERAGE_SLA_SECONDS,
            "status": "unobserved",
            "query_ts": None,
        }
    return ledger


def observe(ledger: dict[str, dict[str, Any]], zone_id: str, ts: str, frame_id: str, finding: str, drone_id: str) -> None:
    record = ledger[zone_id]
    record["windows"].append(
        {
            "start_ts": ts,
            "end_ts": ts,
            "drone_id": drone_id,
            "frame_ids": [frame_id],
            "finding": finding if finding in {"clear", "activity"} else "unknown",
        }
    )
    record["last_observed_ts"] = ts
    record["last_finding"] = finding if finding in {"clear", "activity"} else "unknown"
    record["observed_seconds"] = record.get("observed_seconds", 0) + 1


def status_at(record: dict[str, Any], query_ts: str) -> str:
    last = record.get("last_observed_ts")
    if not last:
        return "unobserved"
    last_dt = datetime.fromisoformat(last)
    query_dt = datetime.fromisoformat(query_ts)
    if query_dt < last_dt:
        # Querying before this observation: treat as unobserved at that earlier time if no prior window.
        prior = [w for w in record["windows"] if datetime.fromisoformat(w["end_ts"]) <= query_dt]
        if not prior:
            return "unobserved"
        last = prior[-1]["end_ts"]
        last_dt = datetime.fromisoformat(last)
        finding = prior[-1]["finding"]
    else:
        finding = record.get("last_finding")
    age = (query_dt - last_dt).total_seconds()
    if age > record.get("sla_seconds", COVERAGE_SLA_SECONDS):
        return "stale"
    if finding == "activity":
        return "observed_activity"
    if finding == "clear":
        return "observed_clear"
    return "stale"


def snapshot(ledger: dict[str, dict[str, Any]], query_ts: str) -> list[dict[str, Any]]:
    out = []
    for zone_id in ALL_ZONES:
        record = dict(ledger[zone_id])
        record["status"] = status_at(record, query_ts)
        record["query_ts"] = query_ts
        out.append(record)
    return out
