"""Runs the real local models. Deselect with: pytest -m "not models"."""

import pytest

from app.config import get_settings
from app.rag.embeddings import FastEmbedder

PASSAGES = [
    "Explain AVL tree rotations with a suitable example.",
    "Unit 3 Graphs: graph representations, BFS, DFS, shortest paths",
    "Explain the collision resolution techniques used in hashing.",
    "Write a program to reverse a singly linked list.",
]


@pytest.mark.models
def test_real_models_rank_the_right_passage_first():
    settings = get_settings.__wrapped__()
    embedder = FastEmbedder(
        settings.embedding_model, settings.reranker_model, str(settings.model_cache_dir)
    )
    vectors = embedder.dense(PASSAGES)

    def best(query):
        wanted = embedder.dense_query(query)
        # These vectors are unit length, so the dot product is the cosine similarity.
        kept = [
            (score, passage)
            for score, passage, vector in zip(
                embedder.rerank(query, PASSAGES), PASSAGES, vectors, strict=True
            )
            if score >= settings.min_rerank_score
            or sum(a * b for a, b in zip(wanted, vector, strict=True)) >= settings.min_similarity
        ]
        return max(kept)[1] if kept else None

    assert best("how are hash clashes handled") == PASSAGES[2]
    assert best("graph traversal algorithms") == PASSAGES[1]
    assert best("balancing a binary search tree") == PASSAGES[0]
    assert best("causes of the French revolution") is None
