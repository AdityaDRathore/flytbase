# Rivet Yard Daybook

Coverage-aware security analyst for one docked drone. Milestone 1 is the backend, tests, and ablation.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pytest -q
.venv/bin/python scripts/run_ablation.py
.venv/bin/uvicorn daybook.app:app --reload
```

Optional: set `GEMINI_API_KEY` for live summaries, Q&A, and `/api/analyze-image`. Without it, the API returns `mode: deterministic_fallback`.
