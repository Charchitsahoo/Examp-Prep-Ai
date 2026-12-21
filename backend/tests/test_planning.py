import pytest

from app import llm
from app.agent.graph import keyword_plan
from app.planning.questions import important_questions

from .test_analysis import Model, add_papers, analyse


class Writer(Model):
    def __init__(self, *questions):
        self.questions = list(questions)

    def generate(self, system, prompt, schema):
        if schema.__name__ == "_Questions":
            return schema.model_validate({"questions": self.questions})
        return super().generate(system, prompt, schema)


def question(text, based_on=None, topic=0, kind="long_answer"):
    return {"topic": topic, "type": kind, "text": text, "based_on": based_on}


def test_question_origins_are_checked(monkeypatch):
    past = {"question_id": "q", "text": "Explain AVL trees.", "year": 2024}
    model = Writer(
        question("explain  AVL trees"),  # a verbatim copy is dropped
        question("Describe how AVL trees balance.", based_on=0),
        question("Compare AVL and red-black trees.", based_on=9),  # invented reference
        question("Unknown topic", topic=5),
        question("Wrong type", kind="numerical"),
    )
    monkeypatch.setattr(llm, "get_llm", lambda: model)
    out = important_questions([{"name": "AVL", "evidence": [past]}], ["long_answer"], 5)
    assert [p["text"] for p in out["previous"]] == ["Explain AVL trees."]
    assert [(g["origin"], bool(g["source"])) for g in out["generated"]] == [
        ("rephrased", True),
        ("ai_generated", False),
    ]


def test_past_questions_survive_without_a_model():
    past = {"question_id": "q", "text": "Explain AVL trees.", "year": 2024}
    out = important_questions([{"name": "AVL", "evidence": [past]}], ["long_answer"], 3)
    assert out["previous"] and out["generated"] == []
    assert "GEMINI_API_KEY" in out["warning"]


@pytest.fixture
def subject(client, monkeypatch):
    monkeypatch.setattr(llm, "get_llm", Model)
    subject = client.post("/subjects", json={"name": "DSA"}).json()["id"]
    add_papers(client, subject)
    analyse(client, subject)
    return subject


def test_important_questions_are_private(client, make_client, subject):
    url = f"/subjects/{subject}/important-questions"
    eve = make_client("eve@example.com")
    assert eve.post(url, json={"types": ["long_answer"]}).status_code == 404


def test_important_questions_endpoint(client, subject, monkeypatch):
    monkeypatch.setattr(llm, "get_llm", lambda: Writer(question("Balance this AVL tree.")))
    body = client.post(
        f"/subjects/{subject}/important-questions", json={"types": ["long_answer"]}
    ).json()
    assert body["previous"][0]["filename"].endswith(".pdf")
    assert body["generated"][0]["origin"] == "ai_generated"


def test_keyword_routing_for_questions():
    assert "important_question_generator" in keyword_plan("Generate practice questions on trees")
