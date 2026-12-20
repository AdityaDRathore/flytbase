#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from daybook.baseline import run_baseline
from daybook.coverage import status_at
from daybook.pipeline import DaybookEngine
from daybook.scenario import day_ticks, scaled_ticks


def _prf(tp: int, fp: int, fn: int) -> dict:
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "precision": round(precision, 3), "recall": round(recall, 3)}


def score_daybook(engine: DaybookEngine) -> dict:
    alerts = engine.rules.alerts
    titles = [a["title"] for a in alerts]
    rules = [a["rule_id"] for a in alerts]
    expected = {"after_hours_person", "loiter_after_hours", "vehicle_reentry", "low_battery"}
    fired = set(rules)
    tp = len(expected & fired)
    fp = len([r for r in rules if r not in expected])
    fn = len(expected - fired)
    worker = next(e for e in engine.entities if e["canonical_label"] == "Worker in hi-vis vest")
    daytime_fp = any(a.get("entity_id") == worker["entity_id"] for a in alerts)
    midnight_hit = "Person loitering at main gate, 00:01." in titles
    f150 = next(e for e in engine.entities if e["canonical_label"] == "Blue Ford F150")
    visits = [v for v in engine.visits if v["entity_id"] == f150["entity_id"]]
    red = [e for e in engine.entities if e["canonical_label"] == "Red pickup"]
    north = status_at(engine.ledger["north_fence"], "2026-12-19T13:00:00+05:30")
    south = status_at(engine.ledger["south_fence"], "2026-12-19T13:00:00+05:30")
    warehouse = engine.ledger["warehouse_east"]["last_observed_ts"]
    stats = engine.state()["stats"]
    return {
        "alerts": _prf(tp, fp, fn),
        "daytime_worker_false_positive": daytime_fp,
        "midnight_loiter_detected": midnight_hit,
        "f150_visit_count": len(visits),
        "reentry_correct": len(visits) == 2,
        "decoy_separated": len(red) == 1 and red[0]["entity_id"] != f150["entity_id"],
        "north_fence_13_00": north,
        "south_fence_13_00": south,
        "blind_spot_honesty": south == "unobserved" and north == "stale",
        "warehouse_east_last_observed": warehouse,
        "frames": stats["frames"],
        "processed_full": stats["processed_full"],
        "delta_skipped": stats["delta_skipped"],
        "processing_savings": round(stats["delta_skipped"] / stats["frames"], 3) if stats["frames"] else 0,
    }


EXPECTED_EVENTS = (
    "after_hours_person",
    "loiter_after_hours",
    "vehicle_reentry",
    "low_battery",
)


def score_baseline(result: dict) -> dict:
    alerts = result["alerts"]
    daytime_fp = any(a["ts"][11:13] == "08" and "Person" in a["title"] for a in alerts)
    midnight_hit = any(a["ts"].startswith("2026-12-19T00:0") and "loiter" in a["title"].lower() for a in alerts)

    matched: set[str] = set()
    fp = 0
    for alert in alerts:
        hour = alert["ts"][11:16]
        rule = alert["rule_id"]
        event = None
        if rule == "low_battery":
            event = "low_battery"
        elif rule == "keyword_person_gate" and hour < "06:00":
            event = "after_hours_person"
        elif rule == "keyword_loiter" and hour < "06:00":
            event = "loiter_after_hours"
        if event and event not in matched:
            matched.add(event)
        else:
            fp += 1

    expected = set(EXPECTED_EVENTS)
    tp = len(matched & expected)
    fn = len(expected - matched)
    return {
        "alerts": _prf(tp, fp, fn),
        "alert_titles": [a["title"] for a in alerts],
        "daytime_worker_false_positive": daytime_fp,
        "midnight_loiter_detected": midnight_hit,
        "f150_visit_count": None,
        "reentry_correct": False,
        "decoy_separated": False,
        "vehicle_caption_count": result["vehicle_count_guess"],
        "south_fence_assumed_clear": result["south_fence_assumed_clear"],
        "blind_spot_honesty": not result["south_fence_assumed_clear"],
        "frames": result["frames"],
        "processed_full": result["processed_full"],
        "delta_skipped": result["delta_skipped"],
        "processing_savings": 0.0,
        "scoring_notes": (
            "Same four expected events as Daybook. First matching midnight or battery alert is a TP; "
            "duplicate midnight alerts and daytime gate-worker alerts are FP; missed re-entry is FN."
        ),
    }


def vlm_projection(daybook_stats: dict) -> dict:
    static_ratio = 0.85
    latency_ms = 600
    patrol_frames = 3600  # 1 hour at 1 FPS
    naive_calls = patrol_frames
    gated_calls = int(round(patrol_frames * (1 - static_ratio)))
    naive_s = round(naive_calls * latency_ms / 1000, 1)
    gated_s = round(gated_calls * latency_ms / 1000, 1)
    return {
        "assumption": "Realistic 1-hour patrol, 1 FPS, 85% static frames, ~600 ms cloud VLM latency per analysed frame.",
        "patrol_frames": patrol_frames,
        "static_ratio": static_ratio,
        "vlm_latency_ms": latency_ms,
        "naive_1fps": {
            "vlm_calls": naive_calls,
            "estimated_vlm_seconds": naive_s,
        },
        "delta_gated": {
            "vlm_calls": gated_calls,
            "estimated_vlm_seconds": gated_s,
            "calls_avoided": naive_calls - gated_calls,
        },
        "story_day_measured": {
            "frames": daybook_stats["frames"],
            "delta_skipped": daybook_stats["delta_skipped"],
            "processed_full": daybook_stats["processed_full"],
            "note": "Story day is sampled keyframes, so its skip rate is lower than a dense 1 FPS patrol.",
        },
    }


def time_stream(fn, streams) -> dict:
    start = time.perf_counter()
    frames = 0
    for stream in streams:
        fn(stream)
        frames += len(stream)
    elapsed = time.perf_counter() - start
    return {
        "days": len(streams),
        "frames": frames,
        "seconds": round(elapsed, 4),
        "ms_per_frame": round((elapsed / frames) * 1000, 3) if frames else 0,
    }


def main() -> None:
    ticks = day_ticks()
    engine = DaybookEngine(ROOT / "data" / "ablation.db")
    t0 = time.perf_counter()
    engine.run_day(ticks)
    daybook_s = time.perf_counter() - t0

    t1 = time.perf_counter()
    baseline = run_baseline(ticks)
    baseline_s = time.perf_counter() - t1

    streams = scaled_ticks(10)

    def run_daybook_stream(stream):
        DaybookEngine(ROOT / "data" / "ablation_scale.db").run_day(stream)

    scaled = {
        "daybook": time_stream(run_daybook_stream, streams),
        "baseline": time_stream(run_baseline, streams),
    }

    payload = {
        "dataset": "docs/story-24h.md",
        "site": "rivet_yard",
        "date": "2026-12-19",
        "daybook": {**score_daybook(engine), "seconds_one_day": round(daybook_s, 4)},
        "baseline": {**score_baseline(baseline), "seconds_one_day": round(baseline_s, 4)},
        "scaled_10x": scaled,
        "local_wall_clock": {
            "note": "Honest local timing on this machine. Daybook is slower than regex because it writes memory, coverage, and SQLite. This is not a VLM timing.",
            "daybook_seconds_one_day": round(daybook_s, 4),
            "baseline_seconds_one_day": round(baseline_s, 4),
            "daybook_ms_per_frame_10x": scaled["daybook"]["ms_per_frame"],
            "baseline_ms_per_frame_10x": scaled["baseline"]["ms_per_frame"],
        },
        "vlm_scalability": vlm_projection(engine.state()["stats"]),
        "notes": [
            "Baseline is a stateless caption matcher with no telemetry fusion, coverage ledger, or entity memory.",
            "Daybook metrics are computed from the implemented pipeline, not hand-filled.",
            "10x stream replays the same 45-frame day across 10 dated copies.",
            "VLM numbers are a projection, not a measured cloud bill.",
        ],
    }
    out = ROOT / "docs" / "eval_results.json"
    out.write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
