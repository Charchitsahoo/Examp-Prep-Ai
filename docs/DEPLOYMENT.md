# Deployment

The compose file runs the web app, the API with its document worker, PostgreSQL and Qdrant.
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
- **Add rate limiting at the proxy.** The app has none: sign-in can be guessed at, and every
  chat, question or mock test request spends your Gemini quota.
- **Registration is open** to anyone who can reach the site. Restrict access if it is private.
- Run exactly one backend container. The background worker lives inside it.
- Back up the `postgres-data` and `backend-data` volumes. Qdrant can be rebuilt by
  reprocessing documents.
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
