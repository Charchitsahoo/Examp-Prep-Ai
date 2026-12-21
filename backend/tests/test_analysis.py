import pytest

from app import llm
from app.analysis.mapping import map_questions
from app.analysis.stats import Record, Weights, cluster, score_groups, summarise
from app.extraction.schemas import PaperOut, SyllabusOut

from .conftest import pdf_bytes
from .fakes import FakeEmbedder
from .test_documents import upload
from .test_processing import run_all


def record(id, doc, year, marks):
    return Record(id, doc, f"{doc}.pdf", year, 1, "1", "text", marks, "long_answer")


def test_summary_is_computed_from_records():
    # The third question is shared between two topics, so half its marks count.
    stats = summarise(
        [(record("a", "p1", 2022, 10), 1), (record("b", "p2", 2024, 5), 1),
         (record("c", "p2", 2024, 8), 0.5), (record("d", "p3", None, None), 1)]
    )  # fmt: skip
    assert (stats["appearances"], stats["papers"], stats["years"]) == (4, 3, [2022, 2024])
    assert (stats["total_marks"], stats["average_marks"], stats["last_year"]) == (19, 7.6, 2024)


def test_score_formula():
    groups = {
        "often": summarise([(record(str(i), f"p{i}", 2024, 10), 1) for i in range(4)]),
        "once": summarise([(record("x", "p1", 2022, 10), 1)]),
        "never": summarise([]),
    }
    score_groups(groups, total_papers=4, latest_year=2024, weights=Weights())
    assert (groups["often"]["score"], groups["often"]["priority"]) == (100.0, "Very High")
    # frequency .25, marks .25, recency .5 (one half-life old), coverage .25
    expected = 100 * (0.35 * 0.25 + 0.25 * 0.25 + 0.2 * 0.5 + 0.2 * 0.25)
    assert groups["once"]["score"] == round(expected, 1)
    assert (groups["never"]["score"], groups["never"]["priority"]) == (0, "Not yet asked")


def test_clustering_groups_repeats_only():
    vectors = [[1, 0], [0.99, 0.05], [0, 1]]
    assert cluster(vectors, ["a", "b", "c"], 0.95) == [[0, 1], [2]]
    assert cluster([[1, 0], [0, 1]], ["Same  text", "same text"], 0.99) == [[0, 1]]


class Model:
    """Stands in for Gemini: knows the sample papers and syllabus."""

    def generate(self, system, prompt, schema):
        if schema is SyllabusOut:
            topics = [{"name": n, "page": 1} for n in ("AVL trees", "Hashing", "Heaps")]
            unit = {"number": "1", "title": "Structures", "topics": topics}
            return SyllabusOut.model_validate({"courses": [{"name": "DSA", "units": [unit]}]})
        if schema is PaperOut:
            q = {"question_type": "long_answer", "page": 1}
            questions = [{**q, "number": "1", "text": "Explain AVL trees", "marks": 10}]
            if "hashing" in prompt:
                questions.append({**q, "number": "2", "text": "Explain hashing", "marks": 5})
            return PaperOut.model_validate({"questions": questions})
        # Topic mapping: question i -> AVL or hashing, plus an invented topic number.
        lines = prompt.split("QUESTIONS\n")[1].splitlines()
        return schema.model_validate(
            {
                "mappings": [
                    {"question": i, "topics": [0 if "AVL" in line else 1, 99]}
                    for i, line in enumerate(lines)
                ]
            }
        )


@pytest.fixture
def subject(client, monkeypatch):
    monkeypatch.setattr(llm, "get_llm", Model)
    subject = client.post("/subjects", json={"name": "DSA"}).json()
    return subject["id"]


def add(client, subject_id, text, **data):
    upload(client, pdf_bytes(text), subject_id=subject_id, **data)


def add_papers(client, subject_id):
    add(client, subject_id, "Syllabus AVL trees Hashing Heaps", doc_type="syllabus")
    add(client, subject_id, "Explain AVL trees (10) 2023", doc_type="question_paper", year="2023")
    add(
        client,
        subject_id,
        "Explain AVL trees (10) Explain hashing (5) 2024",
        doc_type="question_paper",
        year="2024",
    )
    run_all()


def analyse(client, subject_id):
    assert client.post(f"/subjects/{subject_id}/analysis").status_code == 202
    run_all()
    return client.get(f"/subjects/{subject_id}/analysis").json()


def test_end_to_end_analysis(client, subject):
    add_papers(client, subject)
    body = analyse(client, subject)
    assert (body["status"], body["stale"], body["error"]) == ("done", False, None)
    result = body["result"]
    assert (result["papers"], result["questions"], result["method"]) == (2, 3, "language model")

    avl, hashing, heaps = result["topics"]
    assert (avl["name"], avl["appearances"], avl["total_marks"]) == ("AVL trees", 2, 20)
    assert (hashing["name"], hashing["papers"], hashing["last_year"]) == ("Hashing", 1, 2024)
    assert (heaps["priority"], heaps["score"], heaps["evidence"]) == ("Not yet asked", 0, [])
    assert {e["year"] for e in avl["evidence"]} == {2023, 2024}

    [unit] = result["units"]
    assert unit["marks_by_year"] == {"2023": 10, "2024": 15}
    assert unit["marks_share"] == 100
    [repeat] = result["repeated"]
    assert repeat["papers"] == 2
    assert any("rankings are weak" in w for w in result["warnings"])


def test_dashboard_lists_recently_analysed_subjects(client, subject):
    assert client.get("/dashboard").json()["recent_analyses"] == []
    add_papers(client, subject)
    analyse(client, subject)
    analyse(client, subject)  # analysing twice still lists the subject once
    [recent] = client.get("/dashboard").json()["recent_analyses"]
    assert (recent["subject_id"], recent["name"]) == (subject, "DSA")


def test_new_paper_marks_the_result_stale(client, subject):
    add_papers(client, subject)
    analyse(client, subject)
    add(client, subject, "Explain AVL trees (10) 2025", doc_type="question_paper", year="2025")
    run_all()
    assert client.get(f"/subjects/{subject}/analysis").json()["stale"] is True


def test_analysis_needs_papers_and_keeps_old_result_on_failure(client, subject):
    assert client.get(f"/subjects/{subject}/analysis").json()["status"] == "none"
    failed = analyse(client, subject)
    assert failed["status"] == "failed"
    assert "question papers" in failed["error"]


def test_analysis_is_private(client, make_client, subject):
    eve = make_client("eve@example.com")
    assert eve.get(f"/subjects/{subject}/analysis").status_code == 404
    assert eve.post(f"/subjects/{subject}/analysis").status_code == 404


def test_similarity_is_used_without_a_model():
    assigned, method, warning = map_questions(
        FakeEmbedder(), ["hashing collisions", "french revolution"], ["hashing collisions", "heaps"]
    )
    assert (assigned, method) == ([[0], []], "similarity")
    assert "less accurate" in warning
