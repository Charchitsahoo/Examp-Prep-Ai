"""Local embedding, keyword and reranking models (downloaded once, then offline)."""

from functools import lru_cache
from typing import Protocol

from ..config import get_settings

SPARSE_MODEL = "Qdrant/bm25"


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


@lru_cache
def get_embedder() -> Embedder:
    settings = get_settings()
    return FastEmbedder(
        settings.embedding_model, settings.reranker_model, str(settings.model_cache_dir)
    )
