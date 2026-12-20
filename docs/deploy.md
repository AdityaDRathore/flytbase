# Deployment

Hugging Face Spaces Docker SDK now requires a paid plan, so the review demo should go on a host that can run one container.

**Chosen target: Render web service.** It can build the repo Dockerfile, expose a public HTTPS URL, and keep the FastAPI app plus the built React dashboard in one process. Reviewers only need the link.

Fallback if Render asks for a card: Fly.io or Railway, same Dockerfile. The container binds `0.0.0.0` and `${PORT:-8000}`.

## Local

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cd frontend && npm install && npm run build && cd ..
.venv/bin/uvicorn daybook.app:app --host 0.0.0.0 --port 8000
```

Open `http://127.0.0.1:8000`.

Optional: put `GEMINI_API_KEY=...` in `.env`. The file is gitignored.

## Render

1. New Web Service from this repo.
2. Runtime: Docker.
3. Health check: `/api/health`. On boot the app creates SQLite and replays the Rivet Yard day.
4. Add `GEMINI_API_KEY` only if live vision/summary is wanted. The demo still runs without it.

Keep the service up through review. Free instances may sleep; open the URL once before sending it.
