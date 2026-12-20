# Process log

Running notes for the report and the video. Aditya will rewrite the final report and record the voiceover.

## 2026-12-19

- Read the FlytBase brief. The scored work is thinking, a live demo, a report, and a voiced walkthrough. Code is not reviewed.
- Sat with the two sample sentences. Both need memory: re-entry across the day, and loitering as dwell at a place and time.
- Locked the thesis: **Coverage-Aware Site Daybook**. Unobserved or docked is not clear. Visits, dwell, and re-entries replace raw frame spam.

## 2026-12-20

- Aditya approved the thesis and added three upgrades: entity-drift stress test, Baseline vs Daybook ablation, hybrid Live Frame Mode with a safe fallback.
- Stack chosen: **Python FastAPI + React**, later Hugging Face Spaces. Reason: one language for the agent, SQLite index, eval script, and tests; no GPU; Spaces can keep the demo up. Next.js on Vercel would split or serverless-wrap the Python pipeline.
- Wrote review-only docs. No app scaffold yet.
  - `docs/spec.md`
  - `docs/architecture.md`
  - `docs/schemas/*.json`
  - `docs/story-24h.md`
- Site for the story: Rivet Yard, 19 December 2026. Drift timestamps kept exactly as specified: 09:12, 12:00, 17:40.
- Stopped for schema and story review before any prototype code.
- Aditya approved the stack, Rivet Yard, and the core schemas, then locked five story adjustments before coding:
  1. Keep F150 visit 2 open at 23:59 and state the unmonitored-window uncertainty. Visit 1 must merge `blue pickup` into `blue Ford F150` on the same entity.
  2. Add a red pickup decoy so entity resolution cannot over-merge on subclass alone.
  3. Make the daytime hi-vis worker dwell at the main gate for more than 90 seconds, proving dwell alone does not fire a daytime loiter alert.
  4. Escalate midnight from `after_hours_person` MEDIUM to `loiter_after_hours` CRITICAL on one `incident_id`. Keep `vehicle_reentry` as MEDIUM.
  5. Add one caption/telemetry `zone_mismatch` frame, and record `delta_skipped` on static frames.
- Started Milestone 1: backend engine, tests, and ablation. No React UI yet.
- Implemented the FastAPI ingest pipeline, SQLite index, entity resolver, coverage ledger, rule engine, analyst fallback, and optional Gemini hooks.
- Pytest: 13 passed. Ablation written to `docs/eval_results.json` from a live run, not hand-filled numbers.
- Honest ablation note: Daybook skipped 6/45 unchanged frames, but wall-clock time is higher than the stateless baseline because it writes memory, coverage, and SQLite. The saving is work skipped, not a claim that the richer pipeline is cheaper than keyword matching.
- Milestone 1b: Baseline now reports TP/FP/FN and precision/recall on the same four expected events. `docs/eval_results.json` also carries a VLM projection: 1 hour at 1 FPS, 85% static frames, 600 ms per call, naive vs delta-gated, next to the measured local wall-clock numbers.
- Added `/api/inject` and a pytest case for an emergency frame whose caption says loading bay while telemetry says south fence. Pytest: 14 passed.
- Milestone 2: React + Vite + Tailwind mission-control dashboard served by FastAPI. Hugging Face Spaces Docker now needs a paid plan, so the deploy target moved to a single Docker web service, with Render as the first choice. See `docs/deploy.md`.
- Pre-commit dashboard check: Dock marker no longer covers the zone status; warehouse east labels the 16:10 miss as battery abort. Image Inspector shows two clickable sample frames. Dockerfile binds `0.0.0.0` and `${PORT:-8000}`, `/api/health` stays the probe, and boot replays the day into SQLite. `.env` in this workspace had no `GEMINI_API_KEY`, so Live AI success could not be confirmed here; a present-but-failing key falls back to `deterministic_fallback` without a 500. Report draft: `docs/report-draft.md`.
