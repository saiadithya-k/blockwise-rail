import json

import pytest
from fastapi.testclient import TestClient

from blockwise import api
from blockwise.explain import explain, facts, library, retrieve, verify

FACTS = [{"id": "F1", "kind": "outcome", "text": "ENG001 is planned in block B007, Mon 02:15 to Mon 03:45."},
         {"id": "F2", "kind": "risk", "text": "The chance of failure is 12.5%."}]


def test_template_is_always_grounded(week):
    inst, _, plan = week
    for j in inst.jobs:
        e = explain(inst, plan, j.id)
        assert e["source"] == "template" and verify(e["text"], e["facts"], e["documents"]) == []
        assert j.id in e["facts"][0]["text"]


def test_postponed_jobs_get_the_solver_reason(tiny, job):
    from blockwise.optimise import robust
    inst = tiny(job("A1", critical=True, deadline=30))
    p = robust(inst)
    assert p.unscheduled["A1"] in facts(inst, p, "A1")[0]["text"]


@pytest.mark.parametrize("text,problem", [
    ("ENG001 is planned in block B007 [F1].", None),
    ("The chance of failure is 12.5% [F2].", None),
    ("The chance of failure is 40% [F2].", "number"),
    ("ENG001 is planned in block B099 [F1].", "number|unknown name"),
    ("ENG001 is planned in block B007.", "no citation"),
    ("ENG001 is planned in block B007 [F9].", "unknown source"),
    ("ENG001 is approved for block B007 [F1].", "approval"),
    ("", "empty"),
])
def test_guard_catches_invented_content(text, problem):
    import re
    got = verify(text, FACTS, [])
    assert (got == []) if problem is None else re.search(problem, " ".join(got))


def test_bad_llm_text_is_replaced_by_the_template(week):
    inst, _, plan = week
    jid = inst.jobs[0].id
    e = explain(inst, plan, jid, llm=lambda p: "It will take 999 minutes [F1].")
    assert e["source"] == "template" and e["rejected"]
    e = explain(inst, plan, jid, llm=lambda p: facts(inst, plan, jid)[0]["text"] + " [F1]")
    assert e["source"] == "llm"

    def broken(_):
        raise OSError
    assert explain(inst, plan, jid, llm=broken)["source"] == "template"


def test_retrieval_finds_the_right_rule():
    assert retrieve("mega block longer than four hours", 1)[0]["id"] == "RB2024-1.1"
    assert retrieve("permit to work overhead equipment", 1)[0]["id"] == "ACTM-20334"
    assert retrieve("signal disconnection memo station master", 1)[0]["id"] == "JPO-SNT"
    assert all(d["url"].startswith("https://") and "railnet.gov.in" in d["url"] or "indianrailways.gov.in" in d["url"]
               for d in library())


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    api.STATE = tmp_path_factory.mktemp("state")
    return TestClient(api.app)


def test_api_round_trip(client):
    assert "<title>" in client.get("/").text
    assert "Simulated" in client.get("/api/meta").json()["notice"]
    p = client.post("/api/plan", json={"seed": 7, "planner": "greedy"}).json()
    assert p["violations"] == [] and p["blocks"] and p["explanations"]
    crew = next(j["crew"] for j in p["jobs"] if j["id"] in p["blocks"][-1]["jobs"])
    r = client.post("/api/replan", json={"plan_id": p["plan_id"], "resource": crew, "day": 2, "hours": 24,
                                         "method": "greedy"}).json()
    assert r["violations"] == [] and "changes" in r["diff"]
    q = {"plan_id": p["plan_id"], "block_id": p["blocks"][0]["id"], "decision": "approve", "officer": "Test Officer"}
    assert client.post("/api/decision", json=q).json()["simulated"] is True
    assert len(client.get("/api/decisions").json()) == 1
    json.dumps(p)


def test_api_refuses_bad_input(client):
    assert client.post("/api/plan", json={"planner": "magic"}).status_code == 422
    assert client.post("/api/plan", json={"seed": 1, "unavailable": "ENG-99"}).status_code == 422
    gone = {"plan_id": "x", "resource": "ENG-1", "day": 1, "hours": 5}
    assert client.post("/api/replan", json=gone).status_code == 404
    assert client.post("/api/check", json={"planner": "x"}).status_code == 422


def test_invalid_plan_cannot_be_accepted(client):
    p = client.post("/api/plan", json={"seed": 2, "planner": "greedy"}).json()
    _, plan = api.PLANS[p["plan_id"]]
    plan.blocks[0].end = plan.blocks[0].start + 600
    r = client.post("/api/decision", json={"plan_id": p["plan_id"], "block_id": plan.blocks[0].id,
                                           "decision": "approve", "officer": "Test Officer"})
    assert r.status_code == 409


def test_checker_endpoint(client, week):
    p = client.post("/api/plan", json={"seed": 7, "planner": "greedy"}).json()
    _, plan = api.PLANS[p["plan_id"]]
    assert client.post("/api/check", json=plan.to_dict()).json()["violations"] == []
