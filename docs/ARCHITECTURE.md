# ExamPrep AI: Architecture

> The study planner and mock tests built in phases 7 and 8 have since been removed. Their
> database tables remain, unused.

## 1. System overview

```mermaid
flowchart LR
  UI[Next.js + TypeScript + Tailwind] -->|/api proxy, httpOnly cookie| API[FastAPI]
  API --> DB[(PostgreSQL / SQLite in dev)]
  API --> FS[(PDF file storage)]
  API --> Q[[Job worker]]
  Q --> P[Parse + OCR] --> X[Structured extraction] --> E[Chunk + embed] --> V[(pgvector)]
  API --> A[LangGraph orchestrator]
  A --> T[Specialised tools]
  T --> DB
  T --> V
  X --> G[Gemini API]
  A --> G
```

The browser only talks to the Next.js origin, which proxies `/api/*` to FastAPI. API keys exist
only in the backend environment.

## 2. Technology choices

| Concern | Choice | Reason |
|---|---|---|
| LLM | Google Gemini, model set by `GEMINI_MODEL` | Selected for this project; behind an interface so it can be swapped |
| Embeddings | Local `fastembed` model (default `BAAI/bge-small-en-v1.5`), configurable | Free, private |
| Vector search | pgvector in PostgreSQL; computed in Python on SQLite in dev | One database to run and back up |
| Keyword search | PostgreSQL full-text search, fused with vector results (RRF) | Hybrid search without another service |
| Reranking | Local cross-encoder | No per-query cost |
| PDF / OCR | PyMuPDF; RapidOCR fallback for scanned pages | pip-installable |
| Database | SQLAlchemy 2 + Alembic; PostgreSQL in production and CI, SQLite for local dev | Runs without a database server |
| Background work | Job table in the database with an in-process worker | Survives restarts without Redis |
| Auth | Argon2 password hashes, JWT in an httpOnly SameSite cookie, custom-header CSRF check | Token never readable by scripts |

## 3. Repository layout

```
backend/app/        FastAPI app (config, db, models, security, routers/)
backend/app/        later: ingestion/, extraction/, rag/, analysis/, agent/, planning/
backend/alembic/    migrations, one or more per phase
backend/tests/      pytest suite
frontend/src/       Next.js app router pages, components, API client
docs/               this file
.github/workflows/  CI
```

## 4. Data model

Every user-owned row carries `user_id`; every query filters on it. A missing row and another
user's row both return 404.

- Phase 1: `users`, `subjects`, `documents`
- Phase 2: `document_pages`, `processing_jobs`
- Phase 3: `syllabus_units`, `syllabus_topics`, `extracted_questions`
- Phase 5: `question_topic_mappings`, `topic_statistics`, `analysis_history`
- Phase 7: `study_plans`, `student_progress`
- Phase 8: `mock_tests`, `mock_test_questions`, `student_answers`

PDFs live on disk (`STORAGE_DIR/<user_id>/<document_id>.pdf`), never in the database. Vectors live
on the `document_chunks` rows in the database, next to each passage's text.

## 5. RAG pipeline

1. **Parse**: per-page text blocks with column-aware ordering; OCR pages with little extractable text.
2. **Classify**: syllabus, question paper or study material; the user can override.
3. **Extract**: schema-validated (Pydantic) LLM output; invalid output is retried, then flagged.
4. **Chunk**: by structure (unit, topic, question), keeping page numbers.
5. **Retrieve**: query rewrite → metadata filter (always `user_id`) → dense + BM25 → RRF →
   rerank → drop low-scoring chunks.
6. **Answer**: each claim cites a retrieved chunk; citations are checked against the retrieved set
   and resolved to file name and page. With no adequate evidence, the assistant says so.

PDF text is untrusted input: it is passed to the model as delimited data, and the model's tools
cannot act outside the signed-in user's data.

## 6. Priority score

Statistics are computed in code from extracted question records. The LLM never produces numbers.

```
score = w_f * frequency + w_m * marks + w_r * recency + w_c * coverage
```

Each term is normalised to 0..1 within a subject; recency uses exponential decay by exam year.
Weights are configuration. Every ranking links to the questions and pages behind it. Historical
frequency does not guarantee future questions, and the UI says so.

## 7. Agent (LangGraph)

One orchestrator, explicit state (`user_id`, `subject_id`, request, intent, tool results, errors),
conditional edges to the tools: `syllabus_analyzer`, `question_paper_analyzer`, `topic_mapper`,
`historical_frequency_analyzer`, `marks_distribution_analyzer`, `important_question_generator`,
`knowledge_retriever`.
`user_id` is injected by the server, never chosen by the model.

## 8. Delivery plan

| Phase | Scope | Done when |
|---|---|---|
| 1 | Setup, auth, subjects, PDF upload library, CI | Tests pass, app runs |
| 2 | Parsing, OCR, classification, job worker | Pages and status stored for real PDFs |
| 3 | Syllabus and question extraction | Schema-valid records from sample papers |
| 4 | Chunking, embeddings, vector store, hybrid retrieval | Retrieval tests pass |
| 5 | Topic mapping and analysis engine | Statistics verified by unit tests |
| 6 | LangGraph agent and cited chat | Citations verified |
| 7 | Study planner and question generator | Plans respect hours and date |
| 8 | Mock exams and performance | Attempt, grade, weak topics |
| 9 | Evaluation set, metrics, deployment | Evaluation report |

Each phase is one branch (`phase-N-...`) and one pull request into `main`, merged only when CI is
green and GitHub reports no conflicts.
