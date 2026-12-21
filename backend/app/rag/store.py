"""Qdrant access. Every search is filtered by user and by an allowed document list."""

import re
import threading
from functools import lru_cache

from qdrant_client import QdrantClient, models

from ..config import get_settings


class VectorStore:
    def __init__(self, client: QdrantClient):
        self._client = client
        # The embedded (local) client is not thread-safe.
        self._lock = threading.RLock()

    @staticmethod
    def collection(model_name: str) -> str:
        # One collection per embedding model: vectors from different models do not mix.
        return "chunks_" + re.sub(r"\W+", "_", model_name).lower()

    def _ensure(self, name: str, size: int) -> None:
        if not self._client.collection_exists(name):
            self._client.create_collection(
                name,
                vectors_config={
                    "dense": models.VectorParams(size=size, distance=models.Distance.COSINE)
                },
                sparse_vectors_config={
                    "sparse": models.SparseVectorParams(modifier=models.Modifier.IDF)
                },
            )

    def delete_document(self, document_id: str) -> None:
        selector = models.FilterSelector(
            filter=models.Filter(must=[_match("document_id", document_id)])
        )
        with self._lock:
            for collection in self._client.get_collections().collections:
                self._client.delete(collection.name, points_selector=selector)

    def replace_document(self, model_name, document_id, ids, dense, sparse, payloads) -> None:
        with self._lock:
            self.delete_document(document_id)
            if not ids:
                return
            name = self.collection(model_name)
            self._ensure(name, len(dense[0]))
            self._client.upsert(
                name,
                points=[
                    models.PointStruct(
                        id=i,
                        vector={"dense": d, "sparse": models.SparseVector(**s)},
                        payload=p,
                    )
                    for i, d, s, p in zip(ids, dense, sparse, payloads, strict=True)
                ],
            )

    def search(
        self, model_name, dense, sparse, user_id, document_ids, limit, kind=None
    ) -> list[tuple[str, float]]:
        """Hybrid search (dense + BM25, reciprocal rank fusion).

        Returns (chunk_id, cosine similarity) in fused order. Pass sparse=None
        for meaning-only search.
        """
        name = self.collection(model_name)
        must = [
            _match("user_id", user_id),
            models.FieldCondition(key="document_id", match=models.MatchAny(any=document_ids)),
        ]
        if kind:
            must.append(_match("kind", kind))
        where = models.Filter(must=must)
        with self._lock:
            if not document_ids or not self._client.collection_exists(name):
                return []
            if sparse is None:
                query = {"query": dense, "using": "dense", "query_filter": where}
            else:
                query = {
                    "prefetch": [
                        models.Prefetch(query=dense, using="dense", filter=where, limit=30),
                        models.Prefetch(
                            query=models.SparseVector(**sparse),
                            using="sparse",
                            filter=where,
                            limit=30,
                        ),
                    ],
                    "query": models.FusionQuery(fusion=models.Fusion.RRF),
                }
            points = self._client.query_points(
                name, limit=limit, with_vectors=["dense"], **query
            ).points
        return [(str(p.id), _cosine(dense, p.vector["dense"])) for p in points]

    def close(self) -> None:
        self._client.close()


def _match(key: str, value: str) -> models.FieldCondition:
    return models.FieldCondition(key=key, match=models.MatchValue(value=value))


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = (sum(x * x for x in a) * sum(y * y for y in b)) ** 0.5
    return dot / norm if norm else 0.0


@lru_cache
def get_store() -> VectorStore:
    settings = get_settings()
    if settings.qdrant_url:
        key = settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
        return VectorStore(QdrantClient(url=settings.qdrant_url, api_key=key))
    if settings.qdrant_path == ":memory:":
        return VectorStore(QdrantClient(":memory:"))
    return VectorStore(QdrantClient(path=settings.qdrant_path))
