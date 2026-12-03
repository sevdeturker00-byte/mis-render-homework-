# Interactive AI-Powered CV & Resume Assistant

MIS 251 – IT Infrastructures deployment lab project: a single-service **FastAPI** web application serving a clean, print-ready CV alongside a **Google Gemini** Resume Assistant, ready for cloud deployment on **Render PaaS**.

## Architecture

```
Browser (CV + Chat UI) ──▶ FastAPI Backend (Render PaaS) ──▶ Google Gemini API
                                 │
                                 └─ data/cv.json + Env Vars (GEMINI_API_KEY)
```

## Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | Interactive two-panel CV and Resume Assistant UI |
| `GET` | `/healthz` | Health-check endpoint (`{"status": "ok"}`) |
| `GET` | `/api/cv` | Structured CV data loaded from `data/cv.json` |
| `POST` | `/api/chat` | Gemini-powered Q&A grounded in `data/cv.json` |

## Local Development

1. Copy `.env.example` to `.env` and fill in your credentials (never commit `.env`):
   ```env
   GEMINI_API_KEY="<your-gemini-key>"
   GEMINI_PROJECT_NAME="projects/<id>"
   RENDER_API_KEY="rnd_<your-render-key>"
   ```
2. Create a virtual environment and install dependencies:
   ```powershell
   py -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
   ```
3. Run tests:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest -v
   ```
4. Start the local server:
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
   ```

## Personalizing Your CV

Edit `data/cv.json` with your own name, education, experience, projects, skills, and links. Commit and push to `main`—Render auto-deploys the updated site.

## Render Deployment Settings

- **Runtime:** Python 3
- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Health Check Path:** `/healthz`
- **Environment Variable:** `GEMINI_API_KEY` (set in Render Dashboard or via Render API — never in source code)
