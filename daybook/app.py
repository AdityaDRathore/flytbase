from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from daybook.analyst import answer, attach_recommendations, day_summary
from daybook.envload import load_dotenv
from daybook.llm import analyze_image, mode
from daybook.perception import parse_caption
from daybook.pipeline import DaybookEngine
from daybook.config import DOCK_ID, DRONE_ID, SITE_ID, ZONE_POSE
from daybook.scenario import build_tick, day_ticks

load_dotenv()
DB_PATH = Path(os.getenv("DAYBOOK_DB", "data/daybook.db"))
ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend" / "dist"
SAMPLES = ROOT / "frontend" / "public" / "samples"


class AskBody(BaseModel):
    question: str


class InjectBody(BaseModel):
    caption: str
    zone_id: str
    ts: str | None = None
    battery_pct: float = 64
    flight_state: str = "patrol"
    alt_m: float | None = None


def create_app(db_path: Path | None = None, autorun: bool = True) -> FastAPI:
    engine = DaybookEngine(db_path or DB_PATH)
    replay = {"ticks": day_ticks(), "cursor": 0}
    if autorun:
        engine.run_day(day_ticks())
        attach_recommendations(engine)
        replay["cursor"] = len(replay["ticks"])

    app = FastAPI(title="Rivet Yard Daybook", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.engine = engine
    summary_cache: dict[str, Any] = {"key": None, "payload": None}

    def current_summary() -> dict[str, Any]:
        key = (len(engine.store.query_frames()), len(engine.rules.alerts), mode())
        cached = summary_cache["payload"]
        stale_fallback = bool(cached) and mode() == "live_ai" and cached.get("mode") != "live_ai"
        if summary_cache["key"] != key or stale_fallback:
            summary_cache["payload"] = day_summary(engine)
            summary_cache["key"] = key
        return summary_cache["payload"]

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "mode": mode(), "site": "rivet_yard"}

    @app.post("/api/run-day")
    def run_day() -> dict[str, Any]:
        state = engine.run_day(day_ticks())
        attach_recommendations(engine)
        replay["ticks"] = day_ticks()
        replay["cursor"] = len(replay["ticks"])
        return {"mode": mode(), "stats": state["stats"]}

    @app.post("/api/reset")
    def reset() -> dict[str, Any]:
        engine.reset()
        replay["ticks"] = day_ticks()
        replay["cursor"] = 0
        return {"mode": mode(), "cursor": 0, "total": len(replay["ticks"])}

    @app.post("/api/step")
    def step() -> dict[str, Any]:
        if replay["cursor"] == 0 and not engine.store.query_frames():
            engine.reset()
        if replay["cursor"] >= len(replay["ticks"]):
            attach_recommendations(engine)
            return {"mode": mode(), "done": True, "cursor": replay["cursor"], "frame": None}
        tick = replay["ticks"][replay["cursor"]]
        frame = engine.ingest(tick)
        replay["cursor"] += 1
        if replay["cursor"] >= len(replay["ticks"]):
            engine._finalize()
            attach_recommendations(engine)
        return {
            "mode": mode(),
            "done": replay["cursor"] >= len(replay["ticks"]),
            "cursor": replay["cursor"],
            "total": len(replay["ticks"]),
            "frame": frame,
        }

    @app.post("/api/inject")
    def inject(body: InjectBody) -> dict[str, Any]:
        frames = engine.store.query_frames()
        next_index = (max((f["frame_index"] for f in frames), default=0) + 1)
        ts = body.ts or "2026-12-19T18:12:00+05:30"
        clock = ts[11:19]
        date = ts[:10]
        lat, lon, default_alt = ZONE_POSE.get(body.zone_id, ZONE_POSE["main_gate"])
        tick = {
            "frame_index": next_index,
            "ts": ts,
            "caption": body.caption,
            "source": "simulated_text",
            "telemetry": {
                "telemetry_id": f"tel_inject_{next_index:03d}",
                "site_id": SITE_ID,
                "drone_id": DRONE_ID,
                "dock_id": DOCK_ID,
                "ts": ts,
                "lat": lat,
                "lon": lon,
                "alt_m": body.alt_m if body.alt_m is not None else default_alt,
                "heading_deg": 180.0,
                "battery_pct": body.battery_pct,
                "flight_state": body.flight_state,
                "zone_id": body.zone_id,
                "waypoint_id": body.zone_id,
                "gps_ok": True,
                "looking_at_zone": body.flight_state == "patrol",
            },
        }
        # Keep clock formatting honest if a short timestamp is supplied.
        if len(clock) != 8:
            tick = build_tick((next_index, "18:12:00", body.zone_id, body.flight_state, body.battery_pct, body.caption), date)
        frame = engine.ingest(tick)
        attach_recommendations(engine)
        return {"mode": mode(), "frame": frame}

    @app.get("/api/state")
    def state() -> dict[str, Any]:
        payload = engine.state()
        payload["mode"] = mode()
        payload["summary"] = current_summary()
        return payload

    @app.get("/api/frames")
    def frames(
        object: str | None = None,
        zone: str | None = None,
        start: str | None = None,
        end: str | None = None,
    ) -> dict[str, Any]:
        return {"mode": mode(), "frames": engine.store.query_frames(object, zone, start, end)}

    @app.get("/api/alerts")
    def alerts() -> dict[str, Any]:
        return {"mode": mode(), "alerts": engine.rules.alerts, "incidents": list(engine.rules.incidents.values())}

    @app.get("/api/logs")
    def logs() -> dict[str, Any]:
        return {"mode": mode(), "logs": engine.logs}

    @app.get("/api/coverage")
    def coverage(at: str = "2026-12-19T13:00:00+05:30") -> dict[str, Any]:
        return {"mode": mode(), "at": at, "zones": engine.coverage_at(at)}

    @app.get("/api/summary")
    def summary() -> dict[str, Any]:
        return current_summary()

    @app.get("/api/eval")
    def eval_results() -> dict[str, Any]:
        path = Path("docs/eval_results.json")
        if not path.exists():
            raise HTTPException(404, "eval_results.json missing")
        import json

        return json.loads(path.read_text())

    @app.post("/api/ask")
    def ask(body: AskBody) -> dict[str, Any]:
        if not body.question.strip():
            raise HTTPException(400, "question is required")
        return answer(engine, body.question)

    @app.post("/api/analyze-image")
    async def analyze(file: UploadFile = File(...), caption: str | None = Form(None)) -> dict[str, Any]:
        raw = await file.read()
        live = analyze_image(raw, file.content_type or "image/jpeg")
        if live:
            text = live.get("caption") or caption or "uploaded frame"
            parsed = parse_caption(text)
            return {
                "mode": "live_ai",
                "caption": text,
                "objects": live.get("objects") or parsed["indexed_objects"],
                "observations": parsed["observations"],
            }
        if caption:
            parsed = parse_caption(caption)
            return {
                "mode": "deterministic_fallback",
                "caption": caption,
                "objects": parsed["indexed_objects"],
                "observations": parsed["observations"],
                "detail": "Vision model unavailable. Used the supplied sample caption through the same parser.",
            }
        return {
            "mode": "deterministic_fallback",
            "caption": None,
            "objects": [],
            "observations": [],
            "detail": "No GEMINI_API_KEY or the vision call failed. Provide a caption to the text pipeline, or retry with a key.",
        }

    if SAMPLES.exists():
        app.mount("/samples", StaticFiles(directory=SAMPLES), name="samples")
    if DIST.exists():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

        @app.get("/")
        def index() -> FileResponse:
            return FileResponse(
                DIST / "index.html",
                headers={
                    "Cache-Control": "no-store, no-cache, must-revalidate",
                    "Pragma": "no-cache",
                },
            )

    return app


app = create_app(autorun=True)
