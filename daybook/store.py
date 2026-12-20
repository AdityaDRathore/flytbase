from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


SCHEMA = """
CREATE TABLE IF NOT EXISTS telemetry_frames (
    telemetry_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS indexed_frames (
    frame_id TEXT PRIMARY KEY,
    ts TEXT NOT NULL,
    zone_id TEXT NOT NULL,
    caption_raw TEXT NOT NULL,
    indexed_objects TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_frames_ts ON indexed_frames(ts);
CREATE INDEX IF NOT EXISTS idx_frames_zone ON indexed_frames(zone_id);
CREATE TABLE IF NOT EXISTS entities (
    entity_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS entity_visits (
    visit_id TEXT PRIMARY KEY,
    entity_id TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS zone_coverage (
    zone_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS security_alerts (
    alert_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS daybook_events (
    event_id TEXT PRIMARY KEY,
    ts TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS incidents (
    incident_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
"""


class Store:
    def __init__(self, path: str | Path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")

    def close(self) -> None:
        self.conn.close()

    def reset(self) -> None:
        for table in (
            "telemetry_frames",
            "indexed_frames",
            "entities",
            "entity_visits",
            "zone_coverage",
            "security_alerts",
            "daybook_events",
            "incidents",
        ):
            self.conn.execute(f"DELETE FROM {table}")
        self.conn.commit()

    def put(self, table: str, key_col: str, key: str, payload: dict[str, Any], extra: dict[str, Any] | None = None) -> None:
        extra = extra or {}
        cols = [key_col, *extra.keys(), "payload"]
        values = [key, *extra.values(), json.dumps(payload)]
        placeholders = ",".join("?" for _ in cols)
        assignments = ",".join(f"{c}=excluded.{c}" for c in cols if c != key_col)
        sql = (
            f"INSERT INTO {table} ({','.join(cols)}) VALUES ({placeholders}) "
            f"ON CONFLICT({key_col}) DO UPDATE SET {assignments}"
        )
        self.conn.execute(sql, values)

    def commit(self) -> None:
        self.conn.commit()

    def all_payloads(self, table: str, order: str | None = None) -> list[dict[str, Any]]:
        sql = f"SELECT payload FROM {table}"
        if order:
            sql += f" ORDER BY {order}"
        return [json.loads(row["payload"]) for row in self.conn.execute(sql)]

    def query_frames(
        self,
        object_token: str | None = None,
        zone_id: str | None = None,
        start: str | None = None,
        end: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses = []
        args: list[Any] = []
        if zone_id:
            clauses.append("zone_id = ?")
            args.append(zone_id)
        if start:
            clauses.append("ts >= ?")
            args.append(start)
        if end:
            clauses.append("ts <= ?")
            args.append(end)
        sql = "SELECT payload, indexed_objects FROM indexed_frames"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY ts"
        rows = []
        for row in self.conn.execute(sql, args):
            payload = json.loads(row["payload"])
            tokens = json.loads(row["indexed_objects"])
            if object_token and object_token.lower() not in tokens and object_token.lower() not in payload["caption_raw"].lower():
                continue
            rows.append(payload)
        return rows
