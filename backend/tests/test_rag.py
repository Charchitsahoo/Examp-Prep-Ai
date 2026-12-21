from types import SimpleNamespace

from app import llm
from app.rag import retriever
from app.rag.chunking import MAX_CHARS, page_chunks, question_chunks

from .conftest import pdf_bytes
from .test_documents import upload
from .test_extraction import FakeLLM
from .test_processing import only_document, run_all


def search(client, query, **body):
    response = client.post("/search", json={"query": query, **body})
    assert response.status_code == 200, response.text
    return response.json()


def add(client, text, name="notes.pdf", **data):
    doc = upload(client, pdf_bytes(text), name, **data).json()
    run_all()
    return doc


def test_page_chunks_are_bounded_and_keep_pages():
    chunks = page_chunks({1: "A sentence about heaps. " * 200, 2: "Short page."})
    assert all(len(c.text) <= MAX_CHARS + 200 for c in chunks)
    assert {c.page for c in chunks} == {1, 2}
    assert chunks[-1].text == "Short page."


def test_question_chunk_keeps_parts_and_drops_unverified_text():
    def q(id, number, text, parent=None, verified=True):
        return SimpleNamespace(
            id=id, number=number, text=text, parent_id=parent, verified=verified, marks=5.0, page=2
        )

    rows = [
        q("p", "1", ""),
        q("a", "1(a)", "Define a heap", "p"),
        q("b", "1(b)", "Invented", "p", verified=False),
    ]
    [chunk] = question_chunks(rows)
    assert (chunk.page, chunk.question_id) == (2, "p")
    assert chunk.text == "1(a). Define a heap (5 marks)"


def test_search_returns_relevant_passage_with_source(client):
    add(client, "Hashing resolves collisions by chaining.", "hashing.pdf")
    add(client, "Graph traversal uses breadth first search.", "graphs.pdf")
    [hit] = search(client, "hashing collisions")
    assert (hit["filename"], hit["page"], hit["kind"]) == ("hashing.pdf", 1, "text")
    assert only_document_status(client) == {"done"}


def only_document_status(client):
    return {d["index_status"] for d in client.get("/documents").json()}


def test_irrelevant_query_returns_nothing(client):
    add(client, "Hashing resolves collisions by chaining.")
    assert search(client, "french revolution causes") == []


def test_filters_by_subject_and_document(client):
    dsa = client.post("/subjects", json={"name": "DSA"}).json()
    one = add(client, "Trees store hierarchical data.", "a.pdf", subject_id=dsa["id"])
    add(client, "Trees are also plants with data.", "b.pdf")
    assert {h["filename"] for h in search(client, "trees data")} == {"a.pdf", "b.pdf"}
    assert [h["filename"] for h in search(client, "trees data", subject_id=dsa["id"])] == ["a.pdf"]
    assert [h["document_id"] for h in search(client, "trees data", document_id=one["id"])] == [
        one["id"]
    ]


def test_users_never_see_each_others_passages(client, make_client):
    subject = client.post("/subjects", json={"name": "DSA"}).json()
    doc = add(client, "Secret notes about heaps.", subject_id=subject["id"])
    eve = make_client("eve@example.com")
    assert search(eve, "heaps notes") == []
    for body in ({"subject_id": subject["id"]}, {"document_id": doc["id"]}):
        assert eve.post("/search", json={"query": "heaps", **body}).status_code == 404


def test_deleted_documents_disappear_from_search(client):
    doc = add(client, "Notes about heaps and priority queues.")
    assert search(client, "heaps")
    client.delete(f"/documents/{doc['id']}")
    assert search(client, "heaps") == []


def test_reindexing_does_not_duplicate_passages(client):
    doc = add(client, "Notes about heaps and priority queues.")
    client.post(f"/documents/{doc['id']}/process")
    run_all()
    assert len(search(client, "heaps priority queues")) == 1


def test_questions_are_indexed_and_similar_ones_found(client, monkeypatch):
    monkeypatch.setattr(llm, "get_llm", FakeLLM)
    for name, year in (("2023.pdf", "2023"), ("2024.pdf", "2024")):
        text = f"Time: 3 Hours Max. Marks: 70 Answer any five. Explain AVL trees. (10) {year}"
        add(client, text, name, doc_type="question_paper", year=year)
    hits = search(client, "explain AVL trees", doc_type="question_paper")
    questions = [h for h in hits if h["kind"] == "question"]
    assert {h["year"] for h in questions} == {2023, 2024}

    first = questions[0]
    [match] = client.get(f"/questions/{first['question_id']}/similar").json()
    assert match["document_id"] != first["document_id"]


def test_query_rewrite_falls_back_without_a_model():
    assert retriever.rewrite_query("what is BFS") == "what is BFS"


def test_indexing_failure_is_reported(client, monkeypatch):
    def boom():
        raise RuntimeError("model download failed")

    monkeypatch.setattr("app.rag.indexer.get_embedder", boom)
    upload(client)
    run_all()
    doc = only_document(client)
    assert (doc["status"], doc["index_status"]) == ("processed", "failed")
    assert doc["index_error"] == "The document could not be indexed for search."
