from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from daybook.analyst import answer, attach_recommendations, day_summary
from daybook.llm import analyze_image, mode
from daybook.perception import parse_caption
from daybook.pipeline import DaybookEngine
from daybook.scenario import day_ticks

DB_PATH = Path(os.getenv("DAYBOOK_DB", "data/daybook.db"))


class AskBody(BaseModel):
    question: str


def create_app(db_path: Path | None = None, autorun: bool = True) -> FastAPI:
    engine = DaybookEngine(db_path or DB_PATH)
    if autorun:
        engine.run_day(day_ticks())
        attach_recommendations(engine)

    app = FastAPI(title="Rivet Yard Daybook", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.engine = engine

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "mode": mode(), "site": "rivet_yard"}

    @app.post("/api/run-day")
    def run_day() -> dict[str, Any]:
        state = engine.run_day(day_ticks())
        attach_recommendations(engine)
        return {"mode": mode(), "stats": state["stats"]}

    @app.get("/api/state")
    def state() -> dict[str, Any]:
        payload = engine.state()
        payload["mode"] = mode()
        payload["summary"] = day_summary(engine)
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
        return day_summary(engine)

    @app.post("/api/ask")
    def ask(body: AskBody) -> dict[str, Any]:
        if not body.question.strip():
            raise HTTPException(400, "question is required")
        return answer(engine, body.question)

    @app.post("/api/analyze-image")
    async def analyze(file: UploadFile = File(...)) -> dict[str, Any]:
        raw = await file.read()
        live = analyze_image(raw, file.content_type or "image/jpeg")
        if live:
            caption = live.get("caption") or "uploaded frame"
            parsed = parse_caption(caption)
            return {
                "mode": "live_ai",
                "caption": caption,
                "objects": live.get("objects") or parsed["indexed_objects"],
                "observations": parsed["observations"],
            }
        return {
            "mode": "deterministic_fallback",
            "caption": None,
            "objects": [],
            "observations": [],
            "detail": "No GEMINI_API_KEY or the vision call failed. Provide a caption to the text pipeline, or retry with a key.",
        }

    return app


app = create_app(autorun=True)
