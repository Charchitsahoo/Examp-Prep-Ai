"""Local embedding, keyword and reranking models (downloaded once, then offline)."""

import logging
import threading
import time
from functools import lru_cache
from typing import Protocol

from .. import llm
from ..config import get_settings

SPARSE_MODEL = "Qdrant/bm25"
log = logging.getLogger(__name__)


class Embedder(Protocol):
    name: str

    def dense(self, texts: list[str]) -> list[list[float]]: ...
    def dense_query(self, query: str) -> list[float]: ...
    def sparse(self, texts: list[str]) -> list[dict]: ...
    def sparse_query(self, query: str) -> dict: ...
    def rerank(self, query: str, texts: list[str]) -> list[float]: ...


class FastEmbedder:
    def __init__(self, dense_model: str, reranker_model: str, cache_dir: str):
        from fastembed import SparseTextEmbedding, TextEmbedding
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self.name = dense_model
        self._dense = TextEmbedding(dense_model, cache_dir=cache_dir)
        self._sparse = SparseTextEmbedding(SPARSE_MODEL, cache_dir=cache_dir)
        self._reranker = TextCrossEncoder(reranker_model, cache_dir=cache_dir)

    def dense(self, texts):
        return [v.tolist() for v in self._dense.embed(texts)]

    def dense_query(self, query):
        return next(iter(self._dense.query_embed(query))).tolist()

    def sparse(self, texts):
        return [v.as_object() for v in self._sparse.embed(texts)]

    def sparse_query(self, query):
        return next(iter(self._sparse.query_embed(query))).as_object()

    def rerank(self, query, texts):
        return [float(score) for score in self._reranker.rerank(query, texts)]


class GeminiEmbedder:
    """Dense vectors from the Gemini API; only the small BM25 keyword model runs locally."""

    BATCH = 50
    SIZE = 768

    def __init__(self, client, model: str, cache_dir: str, backoff_seconds: float = 5):
        from fastembed import SparseTextEmbedding

        self.name = model
        self._client = client
        self._backoff = backoff_seconds
        self._sparse = SparseTextEmbedding(SPARSE_MODEL, cache_dir=cache_dir)

    def dense(self, texts):
        vectors = []
        for start in range(0, len(texts), self.BATCH):
            vectors += self._embed(texts[start : start + self.BATCH], "RETRIEVAL_DOCUMENT")
        return vectors

    def dense_query(self, query):
        return self._embed([query], "RETRIEVAL_QUERY")[0]

    def _embed(self, texts, task):
        config = {"task_type": task, "output_dimensionality": self.SIZE}
        for attempt in range(1, llm.ROUNDS + 1):
            try:
                response = self._client.models.embed_content(
                    model=self.name, contents=texts, config=config
                )
                return [_unit(e.values) for e in response.embeddings]
            except Exception as exc:
                status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
                log.warning("embedding request failed: %s", exc)
                if status not in llm.RETRY_STATUS or attempt == llm.ROUNDS:
                    raise llm.LLMError(llm._explain(status)) from exc
                time.sleep(self._backoff * attempt**2)

    def sparse(self, texts):
        return [v.as_object() for v in self._sparse.embed(texts)]

    def sparse_query(self, query):
        return next(iter(self._sparse.query_embed(query))).as_object()

    def rerank(self, query, texts):
        # No local reranker: keep the hybrid search order and judge relevance by
        # similarity alone (these scores are below any rerank threshold).
        return [-1000.0 - position for position in range(len(texts))]


def _unit(vector):
    # Shortened Gemini vectors are not unit length, and comparisons assume they are.
    norm = sum(x * x for x in vector) ** 0.5 or 1.0
    return [x / norm for x in vector]


_lock = threading.Lock()


def get_embedder() -> Embedder:
    # lru_cache alone would let two threads load the models at the same moment.
    with _lock:
        return _load()


@lru_cache
def _load() -> Embedder:
    settings = get_settings()
    cache = str(settings.model_cache_dir)
    if settings.embedding_provider == "gemini":
        key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else ""
        if not key:
            raise llm.LLMError("GEMINI_API_KEY is needed for document search.")
        return GeminiEmbedder(llm.gemini_client(key), settings.gemini_embedding_model, cache)
    return FastEmbedder(settings.embedding_model, settings.reranker_model, cache)
