import os

import pymupdf
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("SECRET_KEY", "test-only-secret-key-0123456789abcdef")

from app import ratelimit  # noqa: E402
from app.analysis import service as analysis_service  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import Base, get_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.rag import indexer, retriever  # noqa: E402
from app.rag.store import get_store  # noqa: E402
from app.routers import auth  # noqa: E402

from .fakes import FakeEmbedder  # noqa: E402

HEADERS = {"X-Requested-With": "examprep"}


@pytest.fixture
def app(tmp_path, monkeypatch):
    # TEST_DATABASE_URL lets CI run the same tests against PostgreSQL.
    url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{(tmp_path / 't.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    # Tests run jobs explicitly with run_next_job().
    monkeypatch.setenv("WORKER_ENABLED", "false")
    # Never call the real model from tests, whatever is in .env.
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("QDRANT_PATH", ":memory:")
    monkeypatch.setenv("QDRANT_URL", "")
    # Word-overlap stand-in, so tests need no model downloads.
    embedder = FakeEmbedder()
    for module in (indexer, retriever, analysis_service):
        monkeypatch.setattr(module, "get_embedder", lambda: embedder)
    monkeypatch.setenv("MIN_RERANK_SCORE", "0.5")
    monkeypatch.setenv("MIN_SIMILARITY", "0.6")
    get_store.cache_clear()
    get_settings.cache_clear()
    get_engine.cache_clear()
    auth._failures.clear()
    Base.metadata.drop_all(get_engine())
    Base.metadata.create_all(get_engine())
    yield create_app()
    Base.metadata.drop_all(get_engine())
    get_engine().dispose()


@pytest.fixture
def make_client(app):
    def make(email: str | None = None) -> TestClient:
        client = TestClient(app, headers=HEADERS)
        if email:
            body = {"email": email, "name": "Test", "password": "test-password-123"}
            assert client.post("/auth/register", json=body).status_code == 201
        return client

    return make


@pytest.fixture
def client(make_client):
    return make_client("alice@example.com")


def pdf_bytes(text: str = "Syllabus", pages: int = 1, **save_options) -> bytes:
    with pymupdf.open() as doc:
        for _ in range(pages):
            doc.new_page().insert_text((72, 72), text)
        return doc.tobytes(**save_options)


@pytest.fixture(autouse=True)
def _fresh_limits():
    ratelimit.reset()
