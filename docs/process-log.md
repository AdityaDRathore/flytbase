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
