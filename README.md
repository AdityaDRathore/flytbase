# Rivet Yard Daybook

Coverage-aware security analyst for one docked drone.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pytest -q
.venv/bin/python scripts/run_ablation.py
cd frontend && npm install && npm run build && cd ..
.venv/bin/uvicorn daybook.app:app --host 0.0.0.0 --port 8000
```

Open `http://127.0.0.1:8000`.

Optional: set `GEMINI_API_KEY` in `.env` for live summaries, Q&A, and image inspection. Without it, the API returns `mode: deterministic_fallback`.

Deployment notes: `docs/deploy.md`. Hugging Face Spaces Docker is no longer the target.

