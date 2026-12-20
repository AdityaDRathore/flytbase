from daybook.analyst import answer, day_summary
from daybook.coverage import status_at
from daybook.pipeline import DaybookEngine
from daybook.scenario import day_ticks


def test_sample_log_and_midnight_alert(engine: DaybookEngine) -> None:
    texts = [item["text"] for item in engine.logs]
    assert "Blue Ford F150 spotted at garage, 12:00." in texts
    titles = [alert["title"] for alert in engine.rules.alerts]
    assert "Person loitering at main gate, 00:01." in titles


def test_midnight_incident_escalation(engine: DaybookEngine) -> None:
    medium = next(a for a in engine.rules.alerts if a["rule_id"] == "after_hours_person")
    critical = next(a for a in engine.rules.alerts if a["rule_id"] == "loiter_after_hours")
    assert medium["severity"] == "medium"
    assert critical["severity"] == "critical"
    assert medium["incident_id"] == critical["incident_id"]
    assert critical["escalated_from"] == medium["alert_id"]
    assert critical["ts_raised"][11:19] == "00:02:30"


def test_f150_drift_merge_and_reentry(engine: DaybookEngine) -> None:
    f150 = [e for e in engine.entities if "F150" in e["canonical_label"] or any("pickup" in a.lower() and "red" not in a.lower() and "Blue" in a for a in e.get("aliases_seen", []))]
    labelled = [e for e in engine.entities if e["canonical_label"] == "Blue Ford F150"]
    assert len(labelled) == 1
    entity = labelled[0]
    aliases = " ".join(entity["aliases_seen"]).lower()
    assert "blue pickup" in aliases
    assert "f150" in aliases or "f-150" in aliases
    visits = [v for v in engine.visits if v["entity_id"] == entity["entity_id"]]
    assert len(visits) == 2
    assert visits[0]["status"] == "closed"
    assert visits[1]["status"] == "open"
    assert visits[1]["reentry"] is True
    assert visits[1]["end_of_day_note"]
    assert "unmonitored window" in visits[1]["end_of_day_note"]
    reentry = next(a for a in engine.rules.alerts if a["rule_id"] == "vehicle_reentry")
    assert reentry["severity"] == "medium"


def test_decoy_red_pickup_not_merged(engine: DaybookEngine) -> None:
    f150 = next(e for e in engine.entities if e["canonical_label"] == "Blue Ford F150")
    red = next(e for e in engine.entities if e["canonical_label"] == "Red pickup")
    assert f150["entity_id"] != red["entity_id"]
    red_visits = [v for v in engine.visits if v["entity_id"] == red["entity_id"]]
    assert len(red_visits) == 1


def test_daytime_worker_dwell_does_not_alert(engine: DaybookEngine) -> None:
    worker = next(e for e in engine.entities if e["canonical_label"] == "Worker in hi-vis vest")
    visits = [v for v in engine.visits if v["entity_id"] == worker["entity_id"]]
    gate_visit = next(v for v in visits if v["entry_zone"] == "main_gate")
    assert gate_visit["dwell_seconds"] >= 90
    loiter_entities = {a["entity_id"] for a in engine.rules.alerts if a["rule_id"] == "loiter_after_hours"}
    assert worker["entity_id"] not in loiter_entities
    person_alerts = [a for a in engine.rules.alerts if a["rule_id"] in {"loiter_after_hours", "after_hours_person"}]
    assert all(a["entity_id"] != worker["entity_id"] for a in person_alerts)


def test_coverage_honesty(engine: DaybookEngine) -> None:
    noon = engine.coverage_at("2026-12-19T13:00:00+05:30")
    by_zone = {row["zone_id"]: row for row in noon}
    assert by_zone["south_fence"]["status"] == "unobserved"
    assert by_zone["north_fence"]["status"] == "stale"
    after_abort = {row["zone_id"]: row for row in engine.coverage_at("2026-12-19T16:16:00+05:30")}
    assert after_abort["warehouse_east"]["last_observed_ts"].startswith("2026-12-19T08:12:00")
    assert after_abort["warehouse_east"]["status"] == "stale"
    south_answer = answer(engine, "Was the south fence clear today?")
    assert "unobserved" in south_answer["answer"].lower()
    assert "yes" not in south_answer["answer"].lower().split("unobserved")[0]


def test_zone_mismatch_telemetry_override(engine: DaybookEngine) -> None:
    frame = next(f for f in engine.store.query_frames() if f["frame_id"] == "frm_042")
    assert frame["zone_mismatch"] is True
    assert frame["caption_zone_claim"] == "loading_bay"
    assert frame["zone_id"] == "garage"


def test_delta_skipped_static_frame(engine: DaybookEngine) -> None:
    frame = next(f for f in engine.store.query_frames() if f["frame_id"] == "frm_027")
    assert frame["delta_skipped"] is True
    assert engine.state()["stats"]["delta_skipped"] >= 1


def test_index_queries(engine: DaybookEngine) -> None:
    trucks = engine.store.query_frames(object_token="truck")
    assert trucks
    assert all("truck" in f["indexed_objects"] for f in trucks)
    assert any("F150" in f["caption_raw"] or "pickup" in f["caption_raw"] for f in trucks)
    garage = engine.store.query_frames(zone_id="garage")
    assert garage and all(f["zone_id"] == "garage" for f in garage)
    midday = engine.store.query_frames(start="2026-12-19T12:00:00+05:30", end="2026-12-19T12:12:00+05:30")
    assert midday
    assert all("T12:" in f["ts"] for f in midday)


def test_grounded_qa_and_summary(engine: DaybookEngine) -> None:
    objects = answer(engine, "What objects were in the video?")
    assert objects["citations"]
    assert objects["mode"] == "deterministic_fallback"
    trucks = answer(engine, "Show all truck events.")
    assert trucks["citations"]
    entered = answer(engine, "How many times did the blue Ford F150 enter?")
    assert "2" in entered["answer"]
    assert "unmonitored window" in entered["answer"]
    summary = day_summary(engine)
    assert "F150" in summary["summary"] or "Ford" in summary["summary"]
    assert summary["citations"]


def test_low_battery_alert(engine: DaybookEngine) -> None:
    alert = next(a for a in engine.rules.alerts if a["rule_id"] == "low_battery")
    assert "16:10" in alert["title"]
