"""Runs the real local models. Deselect with: pytest -m "not models"."""

import pytest

from app.config import get_settings
from app.rag.embeddings import FastEmbedder
from app.rag.store import VectorStore

PASSAGES = [
    "Explain AVL tree rotations with a suitable example.",
    "Unit 3 Graphs: graph representations, BFS, DFS, shortest paths",
    "Explain the collision resolution techniques used in hashing.",
    "Write a program to reverse a singly linked list.",
]


@pytest.mark.models
def test_real_models_rank_the_right_passage_first():
    from qdrant_client import QdrantClient

    settings = get_settings.__wrapped__()
    embedder = FastEmbedder(
        settings.embedding_model, settings.reranker_model, str(settings.model_cache_dir)
    )
    store = VectorStore(QdrantClient(":memory:"))
    ids = [f"00000000-0000-0000-0000-00000000000{i}" for i in range(len(PASSAGES))]
    store.replace_document(
        embedder.name,
        "doc",
        ids,
        embedder.dense(PASSAGES),
        embedder.sparse(PASSAGES),
        [{"user_id": "u", "document_id": "doc", "kind": "text"} for _ in PASSAGES],
    )

    def best(query):
        found = store.search(
            embedder.name,
            embedder.dense_query(query),
            embedder.sparse_query(query),
            "u",
            ["doc"],
            4,
        )
        texts = [PASSAGES[ids.index(i)] for i, _ in found]
        scores = embedder.rerank(query, texts)
        kept = [
            (s, t, sim)
            for s, t, (_, sim) in zip(scores, texts, found, strict=True)
            if s >= settings.min_rerank_score or sim >= settings.min_similarity
        ]
        return max(kept)[1] if kept else None

    assert best("how are hash clashes handled") == PASSAGES[2]
    assert best("graph traversal algorithms") == PASSAGES[1]
    assert best("balancing a binary search tree") == PASSAGES[0]
    assert best("causes of the French revolution") is None
