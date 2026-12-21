"""Behaviour that matters once the app is public."""

from types import SimpleNamespace

import pymupdf
import pytest
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_engine
from app.ingestion import ocr, worker
from app.models import AnalysisRun
from app.rag import embeddings

from .conftest import pdf_bytes
from .test_documents import upload


def test_neon_style_addresses_use_the_installed_driver():
    for scheme in ("postgres", "postgresql"):
        url = Settings(database_url=f"{scheme}://u:p@host/db?sslmode=require", secret_key="x")
        assert url.database_url == "postgresql+psycopg://u:p@host/db?sslmode=require"


def test_registration_can_be_closed(client, make_client, monkeypatch):
    monkeypatch.setattr(get_settings(), "registration_open", False)
    body = {"email": "new@example.com", "password": "long-enough-1", "name": "New"}
    response = client.post("/auth/register", json=body)
    assert response.status_code == 403


def test_expensive_requests_are_limited_per_user(client, make_client):
    codes = [client.post("/chat", json={"message": "hi"}).status_code for _ in range(31)]
    assert codes[-1] == 429
    assert set(codes[:-1]) == {200}
    assert make_client("eve@example.com").post("/chat", json={"message": "hi"}).status_code == 200


def test_only_the_configured_origin_may_change_data(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "allowed_origins", "https://mine.vercel.app/")
    subject = {"name": "DSA"}
    wrong = client.post("/subjects", json=subject, headers={"Origin": "https://evil.example"})
    assert wrong.status_code == 403
    right = client.post("/subjects", json=subject, headers={"Origin": "https://mine.vercel.app"})
    assert right.status_code == 201


def test_queued_work_wakes_the_worker(client):
    worker.wake.clear()
    upload(client, pdf_bytes("Hashing"))
    assert worker.wake.is_set()


def test_reading_does_not_wake_the_worker(client):
    worker.wake.clear()
    assert client.get("/documents").status_code == 200
    with Session(get_engine()) as db:
        db.query(AnalysisRun).all()
        db.commit()
    assert not worker.wake.is_set()


def test_ocr_engine_can_be_released():
    ocr._engine.cache_clear()
    ocr.release()
    assert ocr._engine.cache_info().currsize == 0


class _FakeGemini:
    def __init__(self):
        self.models = self
        self.batches = []

    def embed_content(self, model, contents, config):
        self.batches.append((len(contents), config["task_type"]))
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[3.0, 4.0]) for _ in contents])


def test_gemini_embeddings_are_batched_normalised_and_not_reranked():
    api = _FakeGemini()
    cache = str(get_settings().model_cache_dir)
    embedder = embeddings.GeminiEmbedder(api, "gemini-embedding-001", cache)
    vectors = embedder.dense(["x"] * 120)
    assert len(vectors) == 120 and vectors[0] == [0.6, 0.8]
    assert [size for size, _ in api.batches] == [50, 50, 20]
    embedder.dense_query("q")
    assert api.batches[-1] == (1, "RETRIEVAL_QUERY")
    scores = embedder.rerank("q", ["a", "b"])
    assert scores[0] > scores[1] and scores[0] < get_settings().min_rerank_score


def test_scanned_pdfs_can_be_turned_off(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_ocr_pages", 0)
    monkeypatch.setattr(ocr, "_engine", lambda: pytest.fail("OCR must not load"))
    with pymupdf.open() as text, pymupdf.open() as scan:
        page = text.new_page()
        page.insert_text((50, 80), "Hashing", fontsize=20)
        scan.new_page().insert_image(page.rect, stream=page.get_pixmap(dpi=100).tobytes("png"))
        content = scan.tobytes(deflate=True)
    upload(client, content)
    while worker.run_next_job():
        pass
    document = client.get("/documents").json()[0]
    assert document["status"] == "failed"
    assert "Scanned PDFs are not supported" in document["error"]
