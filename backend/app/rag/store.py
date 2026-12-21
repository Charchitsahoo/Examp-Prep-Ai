"""Hybrid search over passage vectors kept in the database.

On PostgreSQL this uses pgvector and full-text search. SQLite, used for local
development and tests, has neither, so the same ranking is computed in Python.
Every search is filtered by user and by an allowed document list.
"""

import math
import re
from collections import Counter, defaultdict

from sqlalchemy import Float, Text, cast, func, literal_column, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.orm import Session

from ..models import Document, DocumentChunk, Vector

KEEP = 30  # candidates taken from each of the two rankings
RRF_K = 60


def search(
    db: Session,
    model_name: str,
    dense: list[float],
    text: str | None,
    user_id: str,
    document_ids: list[str],
    limit: int,
    kind: str | None = None,
) -> list[tuple[str, float]]:
    """Return (chunk_id, cosine similarity), best first.

    Meaning and keyword rankings are merged by reciprocal rank fusion. Pass
    text=None for meaning-only search.
    """
    if not document_ids:
        return []
    where = [
        DocumentChunk.user_id == user_id,
        DocumentChunk.document_id.in_(document_ids),
        DocumentChunk.embedding.is_not(None),
        # Vectors made by different models cannot be compared.
        Document.index_model == model_name,
    ]
    if kind:
        where.append(DocumentChunk.kind == kind)
    rank = _postgres if db.get_bind().dialect.name == "postgresql" else _in_python
    rankings, similarity = rank(db, where, dense, text)

    scores: dict[str, float] = defaultdict(float)
    for ranking in rankings:
        for position, chunk_id in enumerate(ranking):
            scores[chunk_id] += 1 / (RRF_K + position + 1)
    best = sorted(scores, key=scores.__getitem__, reverse=True)[:limit]
    return [(chunk_id, similarity[chunk_id]) for chunk_id in best]


def _postgres(db, where, dense, text):
    distance = DocumentChunk.embedding.op("<=>", return_type=Float)(cast(dense, Vector()))
    base = (
        select(DocumentChunk.id, (1 - distance).label("similarity"))
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(*where)
    )
    found = [db.execute(base.order_by(distance).limit(KEEP)).all()]
    if text:
        language = literal_column("'english'")
        # Any of the words may match, not necessarily all of them.
        every_word = cast(func.plainto_tsquery(language, text), Text)
        query = cast(func.replace(every_word, "&", "|"), TSQUERY)
        words = func.to_tsvector(language, DocumentChunk.text)
        by_words = base.where(words.op("@@")(query)).order_by(func.ts_rank(words, query).desc())
        found.append(db.execute(by_words.limit(KEEP)).all())
    similarity = {row.id: float(row.similarity) for rows in found for row in rows}
    return [[row.id for row in rows] for rows in found], similarity


def _in_python(db, where, dense, text):
    rows = db.execute(
        select(DocumentChunk.id, DocumentChunk.embedding, DocumentChunk.text)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(*where)
    ).all()
    similarity = {row.id: _cosine(dense, row.embedding) for row in rows}
    rankings = [sorted(similarity, key=similarity.__getitem__, reverse=True)[:KEEP]]
    if text:
        words = {row.id: set(_words(row.text)) for row in rows}
        holding = Counter(word for found in words.values() for word in found)
        scores = {
            chunk_id: sum(
                math.log(1 + len(rows) / holding[w]) for w in set(_words(text)) if w in found
            )
            for chunk_id, found in words.items()
        }
        matching = [chunk_id for chunk_id, score in scores.items() if score]
        rankings.append(sorted(matching, key=scores.__getitem__, reverse=True)[:KEEP])
    return rankings, similarity


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = (sum(x * x for x in a) * sum(y * y for y in b)) ** 0.5
    return dot / norm if norm else 0.0
