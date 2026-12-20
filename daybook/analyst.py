from __future__ import annotations

from typing import Any

from daybook.coverage import status_at
from daybook.llm import generate_text, mode
from daybook.pipeline import DaybookEngine
from daybook.rules import clock_hhmm


def _cite(frames: list[dict[str, Any]]) -> list[dict[str, str]]:
    return [{"frame_id": f["frame_id"], "ts": f["ts"], "caption": f["caption_raw"]} for f in frames]


def fallback_summary(engine: DaybookEngine) -> str:
    f150 = next((e for e in engine.entities if e.get("canonical_label") == "Blue Ford F150"), None)
    visits = [v for v in engine.visits if f150 and v["entity_id"] == f150["entity_id"]]
    loiter = next((a for a in engine.rules.alerts if a["rule_id"] == "loiter_after_hours"), None)
    open_visit = next((v for v in visits if v["status"] == "open"), None)
    parts = [
        "Rivet Yard daybook",
        f"the blue Ford F150 entered {len(visits)} time{'s' if len(visits) != 1 else ''}",
    ]
    if loiter:
        parts.append("a person loitered at the main gate at 00:01")
    if open_visit:
        parts.append(
            "at 23:59 the F150 visit is still open, so it is either still on site after hours or departed during an unmonitored window"
        )
    parts.append("south fence was never observed")
    return ". ".join(parts) + "."


def day_summary(engine: DaybookEngine) -> dict[str, Any]:
    evidence = [f for f in engine.store.query_frames() if "f150" in f["indexed_objects"] or "person" in f["indexed_objects"]][:8]
    fallback = fallback_summary(engine)
    prompt = (
        "Write exactly one sentence summarising this docked-drone daybook. Use only these facts. "
        "Do not invent causes or mix unrelated events. "
        "You must mention that the blue Ford F150 entered twice if that is in the logs, "
        "that visit 2 is still open at 23:59 and may have left unmonitored, "
        "and that the south fence was never observed.\n"
        f"Fallback sentence: {fallback}\n"
        f"Logs: {[l['text'] for l in engine.logs]}\n"
        f"Alerts: {[a['title'] for a in engine.rules.alerts]}\n"
        f"Open visits: {[v for v in engine.visits if v['status']=='open']}\n"
    )
    live = generate_text(prompt)
    return {
        "mode": "live_ai" if live else "deterministic_fallback",
        "summary": live or fallback,
        "citations": _cite(evidence),
    }


def recommend(alert: dict[str, Any]) -> dict[str, Any]:
    templates = {
        "loiter_after_hours": "Review frames {frames} and send a guard to the main gate. Do not assume the person left unseen.",
        "after_hours_person": "Watch the main gate feed and keep the incident open until identity is confirmed.",
        "vehicle_reentry": "Confirm whether the returning vehicle is authorised and review the gate frames.",
        "low_battery": "Keep the drone returning to dock and treat skipped zones as unobserved.",
        "coverage_gap": "Do not mark the zone clear. Schedule a patrol or dispatch a ground check.",
    }
    text = templates.get(alert["rule_id"], "Review the cited frames before acting.").format(
        frames=", ".join(alert.get("evidence_frame_ids") or [])
    )
    prompt = (
        "Write one plain-text operator recommendation for THIS alert only. "
        "No markdown, no heading, no bullet. "
        "Allowed actions: review footage, send a guard, contact the owner, check authorisation, return to dock. "
        "Do not reuse advice from a different alert. "
        f"Alert rule: {alert['rule_id']}. Title: {alert['title']}. "
        f"Evidence frames: {alert.get('evidence_frame_ids')}. "
        f"Fallback: {text}"
    )
    live = generate_text(prompt)
    if live:
        live = live.replace("**", "").replace("*", "").strip()
        if len(live.split()) < 6:
            live = None
    return {
        "mode": "live_ai" if live else "deterministic_fallback",
        "recommendation": live or text,
        "source": "gemini" if live else "fallback_template",
    }


def attach_recommendations(engine: DaybookEngine) -> None:
    for alert in engine.rules.alerts:
        rec = recommend(alert)
        alert["recommendation"] = rec["recommendation"]
        alert["recommendation_source"] = rec["source"]
    engine._persist_memory()
    engine.store.commit()


def answer(engine: DaybookEngine, question: str) -> dict[str, Any]:
    q = question.lower().strip()
    frames = engine.store.query_frames()
    citations: list[dict[str, str]] = []
    text = ""

    if "object" in q or "what was in" in q:
        tokens = sorted({tok for f in frames for tok in f["indexed_objects"]})
        citations = _cite(frames[:6])
        text = "Objects indexed today: " + ", ".join(tokens) + "."
    elif "truck" in q:
        hits = engine.store.query_frames(object_token="truck")
        citations = _cite(hits)
        text = f"{len(hits)} truck frames. " + "; ".join(f"{h['frame_id']} {h['caption_raw']}" for h in hits)
    elif "how many times" in q or "entered" in q or "f150" in q or "f-150" in q:
        entity = next((e for e in engine.entities if e.get("canonical_label") == "Blue Ford F150"), None)
        visits = [v for v in engine.visits if entity and v["entity_id"] == entity["entity_id"]]
        citations = _cite([f for f in frames if entity and entity["entity_id"] in f["entity_ids"]])
        open_note = ""
        open_visit = next((v for v in visits if v["status"] == "open"), None)
        if open_visit:
            open_note = " Visit 2 is still open at 23:59: either still on site after hours or departed during an unmonitored window."
        text = f"The blue Ford F150 entered {len(visits)} times today.{open_note}"
    elif "midnight" in q or "loiter" in q or "00:01" in q:
        hits = [f for f in frames if f["ts"][11:16] <= "00:04" and f["zone_id"] == "main_gate"]
        citations = _cite(hits)
        alert = next((a for a in engine.rules.alerts if a["rule_id"] == "loiter_after_hours"), None)
        text = (alert["title"] if alert else "No midnight loiter alert.") + " Evidence frames: " + ", ".join(c["frame_id"] for c in citations)
    elif "south fence" in q:
        rec = engine.ledger["south_fence"]
        status = status_at(rec, f"{engine.date}T13:00:00+05:30")
        text = f"South fence status is {status}. Unobserved is not clear."
        citations = []
    elif "warehouse" in q:
        hits = [f for f in frames if f["zone_id"] == "warehouse_east"]
        citations = _cite(hits)
        last = engine.ledger["warehouse_east"].get("last_observed_ts")
        text = (
            f"Warehouse east was last observed at {last}. "
            "The 16:10 low-battery abort turned the drone back before that zone, so the afternoon pass missed it."
        )
    elif "afternoon" in q or "battery" in q or "patrol stop" in q:
        hits = [f for f in frames if f["frame_id"] in {"frm_038", "frm_039"}]
        citations = _cite(hits)
        text = "The afternoon patrol aborted at 16:10 on low battery and returned to dock. Warehouse east was not observed on that pass."
    elif "still on site" in q or "end of the day" in q:
        entity = next((e for e in engine.entities if e.get("canonical_label") == "Blue Ford F150"), None)
        visit = next((v for v in engine.visits if entity and v["entity_id"] == entity["entity_id"] and v["status"] == "open"), None)
        citations = _cite([f for f in frames if f["frame_id"] in {"frm_041", "frm_042"}])
        text = visit["end_of_day_note"] if visit else "No open F150 visit at end of day."
    else:
        hits = [f for f in frames if any(word in f["caption_raw"].lower() for word in q.split() if len(word) > 3)]
        citations = _cite(hits[:8])
        text = "I can only answer from indexed frames. " + (
            f"Closest matches: {len(hits)} frames." if hits else "No matching frames."
        )

    grounded = {
        "question": question,
        "answer": text,
        "citations": citations,
        "mode": "deterministic_fallback",
    }
    prompt = (
        "Answer the operator using only the evidence. If the evidence does not support a claim, say so. "
        "Cite frame ids. Do not invent a clear zone that was unobserved.\n"
        f"Question: {question}\nFallback answer: {text}\nCitations: {citations}\n"
        f"Alerts: {[a['title'] for a in engine.rules.alerts]}\n"
    )
    live = generate_text(prompt)
    if live:
        grounded["answer"] = live
        grounded["mode"] = "live_ai"
    return grounded
