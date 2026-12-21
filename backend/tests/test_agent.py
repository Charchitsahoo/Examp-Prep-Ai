import pytest

from app import llm
from app.agent.graph import Answer, Plan, keyword_plan

from .conftest import pdf_bytes
from .test_analysis import Model, add_papers, analyse
from .test_documents import upload
from .test_processing import run_all


class Agent(Model):
    """Plans the given tools and replies with the given answers, recording prompts."""

    def __init__(self, tools, *answers):
        self.tools, self.answers, self.prompts = tools, list(answers), []

    def generate(self, system, prompt, schema):
        if schema is Plan:
            return Plan(tools=self.tools, search_query=prompt.rsplit("\n", 1)[-1])
        if schema is Answer:
            self.prompts.append(prompt)
            return Answer(answer=self.answers.pop(0), insufficient=False)
        return super().generate(system, prompt, schema)


def use(monkeypatch, model):
    monkeypatch.setattr(llm, "get_llm", lambda: model)
    return model


def ask(client, message, subject_id=None):
    response = client.post("/chat", json={"message": message, "subject_id": subject_id})
    assert response.status_code == 200, response.text
    return response.json()


def add_notes(client):
    upload(client, pdf_bytes("Hashing resolves collisions by chaining."), "notes.pdf")
    run_all()


def test_answer_cites_file_and_page(client, monkeypatch):
    add_notes(client)
    use(monkeypatch, Agent(["knowledge_retriever"], "Chaining handles collisions [S1]."))
    reply = ask(client, "hashing collisions")
    assert reply["content"] == "Chaining handles collisions [1]."
    [citation] = reply["citations"]
    assert (citation["filename"], citation["page"], citation["number"]) == ("notes.pdf", 1, 1)
    assert reply["tools"] == ["knowledge_retriever"]


def test_invented_citation_is_retried_then_removed(client, monkeypatch):
    add_notes(client)
    model = use(monkeypatch, Agent(["knowledge_retriever"], "Wrong [S9].", "Still wrong [S9][S1]."))
    reply = ask(client, "hashing collisions")
    assert len(model.prompts) == 2
    assert "FIX THIS" in model.prompts[1]
    assert reply["content"] == "Still wrong [1]."


def test_no_evidence_means_no_answer(client, monkeypatch):
    model = use(monkeypatch, Agent(["knowledge_retriever"]))
    add_notes(client)
    model.tools = []  # falls back to retrieval, which finds nothing and skips the model
    reply = ask(client, "french revolution causes")
    assert reply["citations"] == []
    assert "not contain enough" in reply["content"]
    assert model.prompts == []


def test_empty_answer_says_the_material_does_not_cover_it(client, monkeypatch):
    add_notes(client)
    use(monkeypatch, Agent(["knowledge_retriever"], "", ""))
    reply = ask(client, "hashing collisions")
    assert "not contain enough" in reply["content"]
    assert reply["citations"] == []


def test_spelled_out_line_breaks_become_real_ones(client, monkeypatch):
    add_notes(client)
    use(monkeypatch, Agent(["knowledge_retriever"], "First [S1].\\nSecond [S1]."))
    assert ask(client, "hashing collisions")["content"] == "First [1].\nSecond [1]."


def test_frequency_tool_supplies_computed_statistics(client, monkeypatch):
    use(monkeypatch, Model())
    subject = client.post("/subjects", json={"name": "DSA"}).json()["id"]
    add_papers(client, subject)
    analyse(client, subject)
    model = use(
        monkeypatch,
        Agent(
            ["historical_frequency_analyzer", "marks_distribution_analyzer", "nonsense"],
            "Start with AVL trees [S1].",
        ),
    )
    reply = ask(client, "What should I study first?", subject)
    assert reply["tools"] == ["historical_frequency_analyzer", "marks_distribution_analyzer"]
    facts = model.prompts[0]
    assert "Rank 1: AVL trees" in facts
    assert "Total marks 20, average 10." in facts
    assert "Unit 1: Structures: 25 marks in total" in facts
    assert reply["citations"][0]["filename"].endswith(".pdf")


def test_history_is_kept_per_user_and_can_be_cleared(client, make_client, monkeypatch):
    add_notes(client)
    model = use(monkeypatch, Agent(["knowledge_retriever"], "One [S1].", "Two [S1]."))
    ask(client, "hashing collisions")
    ask(client, "hashing chaining")
    assert "user: hashing collisions" in model.prompts[1]
    assert [m["role"] for m in client.get("/chat").json()] == ["user", "assistant"] * 2

    eve = make_client("eve@example.com")
    assert eve.get("/chat").json() == []
    assert client.delete("/chat").status_code == 204
    assert client.get("/chat").json() == []


def test_cannot_chat_about_another_users_subject(client, make_client):
    subject = client.post("/subjects", json={"name": "DSA"}).json()["id"]
    eve = make_client("eve@example.com")
    assert eve.post("/chat", json={"message": "hi there", "subject_id": subject}).status_code == 404
    assert eve.get(f"/chat?subject_id={subject}").status_code == 404


def test_without_a_model_passages_are_still_shown(client):
    add_notes(client)
    reply = ask(client, "hashing collisions")
    assert "GEMINI_API_KEY" in reply["content"]
    assert reply["citations"][0]["filename"] == "notes.pdf"


@pytest.mark.parametrize(
    ("question", "tool"),
    [
        ("Which topics are most important?", "historical_frequency_analyzer"),
        ("Explain the weightage of Unit 3", "marks_distribution_analyzer"),
        ("How does hashing work?", "knowledge_retriever"),
    ],
)
def test_keyword_routing(question, tool):
    assert keyword_plan(question)[0] == tool
