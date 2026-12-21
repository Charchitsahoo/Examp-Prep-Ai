"""Deterministic word-based stand-in for the embedding and reranking models."""

import hashlib
import re

SIZE = 256


def _words(text: str) -> list[int]:
    return [
        int(hashlib.md5(w.encode()).hexdigest()[:8], 16) for w in re.findall(r"\w+", text.lower())
    ]


class FakeEmbedder:
    name = "fake-model"

    def dense(self, texts):
        vectors = []
        for text in texts:
            vector = [0.0] * SIZE
            for word in _words(text):
                vector[word % SIZE] += 1
            vectors.append(vector)
        return vectors

    def dense_query(self, query):
        return self.dense([query])[0]

    def rerank(self, query, texts):
        wanted = set(_words(query))
        return [len(wanted & set(_words(t))) / max(len(wanted), 1) for t in texts]
