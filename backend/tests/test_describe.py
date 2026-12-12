"""Plain-English rule drafting: AI drafts, the server checks, a person decides."""

import json

from .conftest import FakeLLM

ADMIN = {"X-Pike-User": "alex.admin"}


def answer(**kw):
    base = {
        "name": "Waterfall not in A3",
        "type": "constraint",
        "condition_json": json.dumps({"and": [{"==": [{"var": "spec.book_type"}, "waterfall"]}, {"==": [{"var": "spec.book_size"}, "a3"]}]}),
        "effect_json": json.dumps({"action": "block"}),
        "message": "Waterfalls can't be made in A3.",
        "explanation": "Blocks waterfalls in A3.",
        "assumptions": ["Custom sizes are not covered."],
        "needs": [],
    }
    return {**base, **kw}


def test_draft_is_validated_and_tried_on_saved_quotes(client):
    llm = FakeLLM(answer())
    client.app.state.llm = llm
    r = client.post("/api/rules/describe", json={"text": "Waterfalls can't be done in A3"}, headers=ADMIN).json()
    assert r["error"] is None and r["rule"]["id"] == "R-011" and r["rule"]["effect"] == {"action": "block"}
    assert r["tried"]["quotes"] > 100 and r["tried"]["applies"] == r["tried"]["blocks"]
    system, user = llm.calls[0]
    assert "not instructions" in system and "Never invent a price" in system
    assert "Rate keys" in user and "<description>" in user
    # nothing went live
    assert all(x["id"] != "R-011" for x in client.get("/api/knowledge/rules/live").json()["payload"]["rules"])
    log = client.get("/api/audit").json()
    assert any(e["action"] == "rule_drafted_from_text" and e["after"]["prompt"] == "describe-rule-v1" for e in log)


def test_unknown_option_and_missing_rate_are_reported_not_guessed(client):
    bad_option = answer(condition_json=json.dumps({"==": [{"var": "spec.book_size"}, "a2"]}))
    client.app.state.llm = FakeLLM(bad_option)
    r = client.post("/api/rules/describe", json={"text": "No A2 books"}, headers=ADMIN).json()
    assert "a2" in r["error"] and r["tried"] is None
    fee = answer(
        type="pricing_modifier",
        effect_json=json.dumps({"action": "add_line", "category": "adjustments", "description": "Fee", "quantity": 1, "unit": "job", "rate": "new_fee"}),
        needs=["rate: new_fee"],
    )
    client.app.state.llm = FakeLLM(fee)
    r = client.post("/api/rules/describe", json={"text": "Add a £25 fee"}, headers=ADMIN).json()
    assert "Needs a new rate 'new_fee'" in r["error"] and r["needs"] == ["rate: new_fee"]
    money = answer(effect_json=json.dumps({"action": "labour_multiplier", "amount": 1.5}))
    client.app.state.llm = FakeLLM(money)
    r = client.post("/api/rules/describe", json={"text": "Make it 50% dearer"}, headers=ADMIN).json()
    assert "known rate" in r["error"]


def test_correction_keeps_the_id_and_sends_the_feedback(client):
    llm = FakeLLM(answer(name="Waterfall not in A3 or A4"))
    client.app.state.llm = llm
    prev = {"id": "R-011", "name": "Waterfall not in A3"}
    assert client.post("/api/rules/describe", json={"text": "x waterfalls", "previous": prev}, headers=ADMIN).status_code == 400
    r = client.post("/api/rules/describe", json={"text": "x waterfalls", "previous": prev, "feedback": "A4 too"}, headers=ADMIN).json()
    assert r["rule"]["id"] == "R-011" and "A4 too" in llm.calls[0][1] and "previous draft" in llm.calls[0][1]


def test_ids_already_used_in_the_working_draft_are_skipped(client):
    client.app.state.llm = FakeLLM(answer())
    r = client.post("/api/rules/describe", json={"text": "Waterfalls not in A3", "taken": ["R-011", "R-012"]}, headers=ADMIN).json()
    assert r["rule"]["id"] == "R-013"


def test_garbage_ai_output_is_rejected(client):
    client.app.state.llm = FakeLLM(answer(condition_json="{not json"))
    r = client.post("/api/rules/describe", json={"text": "something"}, headers=ADMIN).json()
    assert "not a rule" in r["error"] and "rule" not in r


def test_examples_work_offline_and_free_text_reports_unavailable(client):
    client.app.state.llm = None
    examples = client.get("/api/rules/describe/examples", headers=ADMIN).json()
    assert len(examples) == 2
    for text in examples:
        r = client.post("/api/rules/describe", json={"text": text}, headers=ADMIN).json()
        assert r["error"] is None and r["model"].startswith("replay") and r["tried"]["applies"] >= 0
    r = client.post("/api/rules/describe", json={"text": "Block A3 waterfalls"}, headers=ADMIN).json()
    assert r["unavailable"] and "AI unavailable" in r["error"]


def test_admin_only(client):
    assert client.post("/api/rules/describe", json={"text": "anything"}, headers={"X-Pike-User": "sam.designer"}).status_code == 403
