# ExamPrep AI

AI exam preparation from university syllabi and previous-year question papers (PDF only).

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design and phase plan.

## Status

**All 9 phases are built:** accounts, PDF library, background text extraction with OCR fallback, automatic
classification, syllabus and question extraction, topic analysis and a study assistant that cites
file and page, plus a study planner, practice questions and timed mock tests with AI marking.

Extraction, topic matching and the assistant use Google Gemini: add `GEMINI_API_KEY` to
`backend/.env`. The text of your syllabi and question papers, and the passages and questions used
to answer a chat message, and your mock test answers, are sent to Google.

Search runs on your machine by default: the first document processed downloads about 150 MB of embedding
and reranking models into `backend/data/models`. Passage vectors are kept in the database: pgvector
on PostgreSQL, or a plain Python search on the local SQLite file.

## Deploy and evaluate

[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) covers Docker Compose and what to do before exposing the
app. Evaluation results, on a small synthetic dataset, are in
[backend/eval/RESULTS.md](backend/eval/RESULTS.md).

## Run locally (Windows PowerShell)

Requires Python 3.12+ and Node 22+.

Backend (first time):

```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
Copy-Item .env.example .env
.venv\Scripts\python -c "import secrets; print(secrets.token_hex(32))"
```

Put the printed value after `SECRET_KEY=` in `backend\.env`, then:

```powershell
.venv\Scripts\alembic upgrade head
.venv\Scripts\uvicorn app.main:app --port 8000
```

Frontend, in a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. API docs are at http://127.0.0.1:8000/docs.

## Checks

```powershell
cd backend; .venv\Scripts\ruff check .; .venv\Scripts\python -m pytest
```

```powershell
cd frontend; npm run lint; npm run build
```
