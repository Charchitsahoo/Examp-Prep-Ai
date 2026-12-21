from datetime import date, timedelta

import pytest

from app import llm
from app.agent.graph import Answer, Plan, keyword_plan
from app.planning.questions import important_questions
from app.planning.scheduler import Topic, build_schedule

from .test_analysis import Model, add_papers, analyse

START = date(2026, 1, 1)


def minutes(plan, kind):
    totals = {}
    for day in plan["days"]:
        for block in day["blocks"]:
            if block["kind"] == kind:
                totals[block["title"]] = totals.get(block["title"], 0) + block["minutes"]
    return totals


def test_time_follows_priority_and_difficulty_and_fits_the_day():
    topics = [Topic("a", "AVL", 100), Topic("h", "Heaps", 0), Topic("s", "Stacks", 0, 3)]
    plan = build_schedule(topics, START, START + timedelta(7), 2)
    assert len(plan["days"]) == 7
    assert all(sum(b["minutes"] for b in d["blocks"]) <= 120 for d in plan["days"])
    study = minutes(plan, "study")
    assert study["AVL"] > study["Stacks"] > study["Heaps"] >= 30
    # The last day is for revision and mock practice, with no new study.
    assert {b["kind"] for b in plan["days"][-1]["blocks"]} == {"mock", "revision"}
    assert plan["not_scheduled"] == []
    revised = [b["title"] for b in plan["days"][-1]["blocks"] if b["kind"] == "revision"]
    assert revised[0] == "AVL"


def test_finished_topics_are_revised_not_studied():
    topics = [Topic("a", "AVL", 100, done=True), Topic("h", "Heaps", 10)]
    plan = build_schedule(topics, START, START + timedelta(5), 2)
    assert "AVL" not in minutes(plan, "study")
    assert "AVL" in minutes(plan, "revision")


def test_lowest_priority_topics_are_dropped_when_time_is_short():
    topics = [Topic(str(i), f"T{i}", i * 10) for i in range(8)]
    plan = build_schedule(topics, START, START + timedelta(1), 2)
    assert plan["not_scheduled"] == ["T0", "T1", "T2", "T3", "T4"]
    assert sum(b["minutes"] for b in plan["days"][0]["blocks"]) <= 120
    assert build_schedule(topics, START, START, 2)["days"] == []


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


def in_days(n):
    return (date.today() + timedelta(n)).isoformat()


def make_plan(client, subject, days=7):
    body = {"subject_id": subject, "exam_date": in_days(days), "daily_hours": 2}
    return client.post("/study-plans/generate", json=body)


def test_plan_updates_with_progress_and_counts_on_the_dashboard(client, subject):
    assert client.get(f"/study-plans?subject_id={subject}").json()["id"] is None
    assert client.get("/dashboard").json()["progress_percent"] is None
    plan = make_plan(client, subject).json()
    assert len(plan["days"]) == 7
    assert plan["topics"][0]["name"] == "AVL trees"
    top = plan["topics"][0]["topic_id"]

    updated = client.patch(
        f"/study-plans/{plan['id']}/progress", json={"topic_id": top, "done": True}
    ).json()
    assert updated["topics"][0]["done"] is True
    assert "AVL trees" not in minutes(updated, "study")
    assert client.get("/dashboard").json()["progress_percent"] == 33

    again = make_plan(client, subject, 3).json()  # regenerating keeps progress
    assert again["id"] == plan["id"]
    assert len(again["days"]) == 3


def test_plan_validation_and_isolation(client, make_client, subject):
    assert make_plan(client, subject, 0).status_code == 422
    plan = make_plan(client, subject).json()
    topic = plan["topics"][0]["topic_id"]
    eve = make_client("eve@example.com")
    patch = eve.patch(f"/study-plans/{plan['id']}/progress", json={"topic_id": topic, "done": True})
    assert patch.status_code == 404
    assert make_plan(eve, subject).status_code == 404
    url = f"/subjects/{subject}/important-questions"
    assert eve.post(url, json={"types": ["long_answer"]}).status_code == 404


def test_important_questions_endpoint(client, subject, monkeypatch):
    monkeypatch.setattr(llm, "get_llm", lambda: Writer(question("Balance this AVL tree.")))
    body = client.post(
        f"/subjects/{subject}/important-questions", json={"types": ["long_answer"]}
    ).json()
    assert body["previous"][0]["filename"].endswith(".pdf")
    assert body["generated"][0]["origin"] == "ai_generated"


def test_agent_can_prepare_a_seven_day_plan(client, subject, monkeypatch):
    prompts = []

    class Agent(Model):
        def generate(self, system, prompt, schema):
            if schema is Plan:
                return Plan(tools=["study_plan_generator"], search_query="plan", days=7)
            if schema is Answer:
                prompts.append(prompt)
                return Answer(answer="Start with AVL trees [S1].", insufficient=False)
            return super().generate(system, prompt, schema)

    monkeypatch.setattr(llm, "get_llm", Agent)
    reply = client.post(
        "/chat", json={"message": "Prepare me in seven days", "subject_id": subject}
    ).json()
    assert reply["tools"] == ["study_plan_generator"]
    assert "Day 7" in prompts[0]
    assert "assumed 3 hours" in prompts[0]
    assert client.get(f"/study-plans?subject_id={subject}").json()["id"] is None  # preview only


def test_keyword_routing_for_new_tools():
    assert "study_plan_generator" in keyword_plan("Make me a 7 day study plan")
    assert "important_question_generator" in keyword_plan("Generate practice questions on trees")
