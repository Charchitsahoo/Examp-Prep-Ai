# Deployment

For a free Oracle Cloud VM with Neon and Vercel, see [ORACLE.md](ORACLE.md).

The compose file runs the web app, the API with its document worker, PostgreSQL with pgvector.
Only the web app is exposed; it proxies `/api` to the backend.

## Start

```powershell
Copy-Item .env.example .env
```

Fill in `SECRET_KEY` and `POSTGRES_PASSWORD` (and `GEMINI_API_KEY`), then:

```powershell
docker compose up -d --build
```

Open http://localhost:3000. The first document takes longer while about 150 MB of search
models download. To check a running stack (bash, creates a test account):

```bash
bash deploy/smoke.sh
```

## Before putting it on the internet

- Serve it over HTTPS through a reverse proxy and set `COOKIE_SECURE=true`.
- The app limits failed sign-ins and expensive requests per user, counted in memory.
- **Registration is open** until you set `REGISTRATION_OPEN=false`.
- Run exactly one backend container. The background worker lives inside it.
- Back up the `postgres-data` and `backend-data` volumes. The database also
  holds the search index.
- Text from syllabi and papers, chat questions with retrieved passages, and mock test answers
  are sent to Google. Tell your users.

## Settings

See `.env.example` here and `backend/.env.example` for the rest (upload limits, models,
thresholds, priority weights). Database migrations run each time the backend starts.

## Evaluation

```powershell
cd backend; .venv\Scripts\python -m eval.run
```

`--offline` measures retrieval only, without calling Gemini. The results of the last full run
are in [backend/eval/RESULTS.md](../backend/eval/RESULTS.md).

## Render free plan (512 MB)

Docker web service, root directory `backend`, health check path `/health`. Environment:

```
EMBEDDING_PROVIDER=gemini
MAX_OCR_PAGES=20
DATABASE_URL=<Neon connection string>
SECRET_KEY=<32+ random characters>
GEMINI_API_KEY=<your key>
COOKIE_SECURE=true
ALLOWED_ORIGINS=<your Vercel address>
DOCS_ENABLED=false
```

- Up to 20 scanned pages are read per document (`0` turns scan reading off). The CI job
  `memory-512mb` reads a 10-page scan within 512 MB, with little margin.
- Document text is sent to Gemini for embeddings, and counts against its free quota.
- The disk is wiped whenever the service restarts or wakes from sleep: uploaded PDF files are
  lost. The search index is in Neon and survives.

