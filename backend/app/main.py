import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .config import get_settings
from .ingestion.worker import Worker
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
        worker = Worker() if settings.worker_enabled else None
        if worker:
            worker.start()
        yield
        if worker:
            worker.stop()

    app = FastAPI(title="ExamPrep AI", lifespan=lifespan)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.method not in SAFE_METHODS:
            # Other sites cannot send a custom header without a CORS preflight, and
            # this API allows no cross-origin requests.
            if CSRF_HEADER not in request.headers:
                return JSONResponse({"detail": "Missing request header"}, status_code=403)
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
