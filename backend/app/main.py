import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .config import get_settings
from .ingestion.worker import Worker
from .llm import LLMError
from .routers import (
    analysis,
    auth,
    chat,
    documents,
    extracted,
    mock_tests,
    planning,
    search,
    subjects,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

CSRF_HEADER = "x-requested-with"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        worker = Worker(settings.worker_idle_seconds) if settings.worker_enabled else None
        if worker:
            worker.start()
        yield
        if worker:
            worker.stop()

    docs = {} if settings.docs_enabled else {"docs_url": None, "redoc_url": None}
    if not settings.docs_enabled:
        docs["openapi_url"] = None
    app = FastAPI(title="ExamPrep AI", lifespan=lifespan, **docs)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.method not in SAFE_METHODS:
            # Other sites cannot send a custom header without a CORS preflight, and
            # this API allows no cross-origin requests.
            if CSRF_HEADER not in request.headers:
                return JSONResponse({"detail": "Missing request header"}, status_code=403)
            # Browsers name the calling site; other sites are refused if a list is set.
            allowed = {o.strip().rstrip("/") for o in settings.allowed_origins.split(",") if o}
            origin = request.headers.get("origin")
            if allowed and origin and origin not in allowed:
                return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
            # Reject oversized bodies before the multipart parser spools them to disk.
            length = request.headers.get("content-length")
            limit = (settings.max_upload_mb + 1) * 1024 * 1024
            if length and length.isdigit() and int(length) > limit:
                return JSONResponse(
                    {"detail": f"File is larger than {settings.max_upload_mb} MB"},
                    status_code=413,
                )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(LLMError)
    async def model_unavailable(_request, exc: LLMError):
        return JSONResponse({"detail": str(exc)}, status_code=503)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    app.include_router(auth.router)
    app.include_router(subjects.router)
    app.include_router(documents.router)
    app.include_router(extracted.router)
    app.include_router(search.router)
    app.include_router(analysis.router)
    app.include_router(chat.router)
    app.include_router(planning.router)
    app.include_router(mock_tests.router)
    return app


app = create_app()
