import json

from app.services.capture import Segment

from .conftest import ADMIN, FakeLLM


def test_capture(client):
    assert client.get("/api/capture").status_code == 403
    demos = client.get("/api/capture", headers=ADMIN).json()
    assert len(demos) == 2
    for demo in demos:
        assert all("start" in seg for seg in demo["segments"]) and "(synthetic)" in demo["speaker"]
        data = client.post("/api/capture", headers=ADMIN, json={"text": demo["text"]}).json()
        assert data["model"].startswith("replay") and data["prompt"] == "capture-v1"
        good = [i for i in data["items"] if "error" not in i]
        bad = [i for i in data["items"] if "error" in i]
        # every proposal quotes the transcript and points back to the moment it was said
        for item in data["items"]:
            assert item["source"] in demo["text"]
            seg = next(x for x in demo["segments"] if x["start"] == item["at"])
            assert item["source"] == seg["text"]
        # the unsupported suggestion (unknown option or rate) is flagged, never guessed
        assert len(bad) == 1 and "Needs a new option or rate" in bad[0]["error"]
        assert len({i["rule"]["id"] for i in data["items"]}) == len(data["items"])
        decisions = [dict(i, decision="accept") for i in good] + [dict(i, decision="reject") for i in bad]
        draft = client.post("/api/capture/review", headers=ADMIN, json=decisions).json()
        url = f"/api/knowledge/rules/{draft['version']}"
        version = client.get(url).json()
        assert version["status"] == "draft"
        assert {r["id"] for r in version["payload"]["rules"]} >= {i["rule"]["id"] for i in good}
        assert client.get(url + "/impact").is_success
    # nothing went live: approval still needs a second person
    assert client.get("/api/knowledge/rules/live").json()["version"] == 1
    log = client.get("/api/audit", headers=ADMIN).json()
    assert any(e["action"] == "rules_proposed" for e in (log["items"] if isinstance(log, dict) else log))


def test_capture_without_ai_rejects_free_text(client):
    data = client.post("/api/capture", headers=ADMIN, json={"text": "Always add a ribbon to A3 books."}).json()
    assert "AI unavailable" in data["error"]


def test_speech_capture(client):
    class Stub:
        name = "stub"

        def transcribe(self, audio, extension):
            return [Segment(start=12, text="Check the special cover.")]

    client.app.state.speech = Stub()
    seg = client.post("/api/transcribe/wav", content=b"wave", headers={"Content-Type": "application/octet-stream"}).json()[0]
    rule = {"name": "Special", "condition": {"==": [{"var": "spec.cover"}, "unknown"]}, "effect": {"action": "warn"}, "message": "Check", "type": "warning"}
    ai = FakeLLM({"items": [{"source": seg["text"], "rule_json": json.dumps(rule)}]})
    client.app.state.llm = ai

    def run():
        return client.post("/api/capture", headers=ADMIN, json={"text": seg["text"]}).json()

    assert seg["start"] == 12 and "new option" in run()["items"][0]["error"]
    ai.payload = {"bad": True}
    assert "Invalid" in run()["error"]


def test_enquiries(client):
    from .test_ai import good_payload

    ai = FakeLLM(good_payload())
    client.app.state.llm = ai
    original = "Please make 60 sample books"
    client.post("/api/contact", json={"text": original})
    entry = client.get("/api/enquiries").json()[0]
    for src in ["email", "form", "phone"]:
        origin = {"text": original, "source": src}
        if src == "form":
            origin["id"] = entry["id"]
        data = client.post("/api/intake", json=origin).json()
        assert data["spec"]["books"] == 60
        assert "price_per_metre" not in data["spec"]["fabrics"][0]
        q = client.post("/api/quotes", json={"spec": client.get("/api/example-spec").json(), "origin": origin}).json()
        origin = client.get(f"/api/quotes/{q['id']}").json()["origin"]
        assert {"text": origin["text"], "source": origin["source"]} == {"text": original, "source": src}
    assert len(ai.calls) == 3 and not client.get("/api/enquiries").json()


def test_offline_call(client):
    audio = client.get("/api/sample-call").content
    data = client.post("/api/transcribe/wav", headers={"Content-Type": "application/octet-stream"}, content=audio).json()
    assert len(data) > 3 and all(b["start"] >= a["start"] for a, b in zip(data, data[1:], strict=False))
    text = " ".join(x["text"] for x in data)
    assert client.post("/api/intake", json={"source": "phone", "text": text}).json()["spec"]["books"] == 60


def test_actuals(client):
    from app.services.actuals import pattern

    assert pattern([20] * 4) is None and pattern([2] * 10) is None
    assert pattern([20] * 6 + [-4] * 4) is None and pattern([-5] * 7 + [3] * 3) == -5
    row = client.get("/api/actuals").json()[0]
    assert row["pct"] == 15 and row["stage"]
    draft = client.post("/api/actuals/draft", json=row, headers=ADMIN).json()
    assert client.get(f"/api/knowledge/rates/{draft['version']}").json()["status"] == "draft"
    q = client.get("/api/quotes?status=accepted").json()["items"][0]
    url = f"/api/quotes/{q['id']}/actuals"
    values = client.get(url).json()["values"]
    for minutes in (80, 87):
        values["machine_min"] = minutes
        assert client.put(url, json=values).is_success
        assert client.get(url).json()["values"] == values


def _walk(client, fields=None, picks=None, typed=None):
    """Answer every question: a chosen button, typed text, or the first button offered."""
    picks, typed = picks or {}, typed or {}
    data = {"fields": fields or {}}
    for _ in range(40):
        if data.get("ready") or data.get("sent") or data.get("fixes"):
            return data
        key = data.get("asking")
        if key in typed:
            msg = typed[key]
        elif key in picks:
            msg = picks[key]
        elif data.get("choices"):
            msg = data["choices"][0]["value"]
        else:
            msg = "swatch_book"
        data = client.post("/api/chat", json={"fields": data["fields"], "message": msg}).json()
        assert "detail" not in data, data
    raise AssertionError("conversation did not finish")


CONTACT = {"delivery_postcode": "LS1 4AP", "contact_name": "Priya Test", "company": "Hartley Home (synthetic)", "email": "priya@example.com"}


def test_chat(client):
    from .test_ai import good_payload

    def send(**kwargs):
        return client.post("/api/chat", json=kwargs).json()

    client.app.state.llm = FakeLLM({"fields": [], "fabrics": [], "notes": ""})  # finds nothing
    assert "only" in send(message="sports")["notice"]
    client.app.state.llm = FakeLLM(good_payload())
    assert "pricing" in send(message="give me a discount")["reply"]
    assert send(message="human")["sent"]
    assert client.get("/api/enquiries").json()[0]["source"] == "chat"
    # One free-text message fills several answers at once.
    first = send(message="Please make 60 sample books for us")
    assert first["fields"]["books"] == 60 and first["fields"]["fabric_count"] >= 1 and "price" not in str(first)
    client.app.state.llm = None
    ready = _walk(client, first["fields"], picks={"cover": "bookcloth_wrapped"}, typed=CONTACT)
    assert ready["ready"] and "price" not in str(ready)
    fields = ready["fields"]
    assert fields["email"] == "priya@example.com"
    blocked = send(fields={**fields, "book_size": "a5", "swatch_size": "200x300"})
    assert blocked["fixes"] and "price" not in str(blocked)
    assert send(fields=fields, confirm=True) == {"sent": True, "reply": "Your quote request has been sent to our team."}
    q = client.get("/api/quotes?search=chat%20enquiry").json()["items"][0]
    assert q["status"] == "draft" and q["books"] == 60


def test_offline_chat_every_question_has_buttons_or_an_input(client):
    client.app.state.llm = None
    data = {"fields": {}}
    seen = []
    typed = {**CONTACT, "notes": "none"}
    for _ in range(40):
        msg = typed.get(data.get("asking"), (data.get("choices") or [{"value": "swatch_book"}])[0]["value"])
        data = client.post("/api/chat", json={"fields": data["fields"], "message": msg}).json()
        if data.get("ready"):
            break
        seen.append(data["asking"])
        assert data.get("choices") or data.get("input") in ("text", "email"), data["asking"]
    assert data["ready"]
    for step in ("books", "fabric_count", "fabric_kind", "colours", "fabric_weight", "supply", "edge_finish",
                 "eco_build", "cover", "cover_graphics", "date_required", "shipping", "contact_name", "company", "email", "notes"):  # fmt: skip
        assert step in seen
    assert data["progress"]["done"] == data["progress"]["total"]


def test_chat_asks_per_fabric_and_builds_named_fabrics(client):
    from app.services.chat import build_spec

    client.app.state.llm = None
    data = _walk(client, picks={"fabric_count": "2", "fabric_weight": "heavy", "supply": "pike", "shipping": "collection"},
                 typed={**CONTACT, "fabric_kind": "Velvet", "colours": "6", "notes": "Range name Linden"})  # fmt: skip
    f = data["fields"]
    assert f["fabric_kinds"] == ["Velvet", "Velvet"] and f["colours"] == [6, 6] and "delivery_postcode" not in f
    spec = build_spec(f)
    assert [x.name for x in spec.fabrics] == ["Velvet", "Velvet"] and spec.fabrics[0].weight_gsm == 550 and "source the fabric" in spec.notes
    assert "priya@example.com" in spec.notes and "Linden" in spec.notes


def test_chat_not_sure_leaves_it_to_the_team(client):
    from app.services.chat import build_spec

    client.app.state.llm = None
    data = _walk(client, picks={"edge_finish": "advise", "eco_build": "advise", "cover": "advise", "cover_graphics": "advise"}, typed=CONTACT)
    spec = build_spec(data["fields"])
    assert spec.edge_finish == "pinked" and "advise on: edge finish, cover, cover graphics, eco build" in spec.notes


def test_chat_rejects_a_bad_email_and_asks_again(client):
    client.app.state.llm = None
    data = {"fields": {}}
    for _ in range(40):
        if data.get("asking") == "email":
            break
        key = data.get("asking")
        msg = CONTACT.get(key) or (data.get("choices") or [{"value": "swatch_book"}])[0]["value"]
        data = client.post("/api/chat", json={"fields": data["fields"], "message": msg}).json()
    again = client.post("/api/chat", json={"fields": data["fields"], "message": "not-an-email"}).json()
    assert again["asking"] == "email" and "look right" in again["notice"] and "email" not in again["fields"]


def test_chat_eco_build_hides_pvc_cover(client):
    client.app.state.llm = None
    data = {"fields": {}}
    for _ in range(30):
        if data.get("asking") == "cover":
            break
        key = data.get("asking")
        msg = "yes" if key == "eco_build" else (data.get("choices") or [{"value": "swatch_book"}])[0]["value"]
        data = client.post("/api/chat", json={"fields": data["fields"], "message": msg}).json()
    assert data["asking"] == "cover" and "pvc_coated" not in {c["value"] for c in data["choices"]}


class WriterLLM:
    """Extraction finds nothing; reply text is whatever the test sets."""

    name = "writer"

    def __init__(self, text: str):
        self.text = text

    def complete_json(self, system, user, schema):
        return {"fields": [], "fabrics": [], "notes": ""}

    def complete_text(self, system, user, max_tokens=400):
        self.last = user
        return self.text


def test_chat_reply_is_reworded_by_the_model(client):
    llm = WriterLLM("Lovely, a swatch book it is. What book size would suit you?")
    client.app.state.llm = llm
    r = client.post("/api/chat", json={"message": "a swatch book for our sofa range"}).json()
    assert r["ai"] and r["reply"] == llm.text and r["choices"]
    assert "STEP: How many books do you need?" in llm.last
    assert any(e["action"] == "chat_reply" for e in client.get("/api/audit").json())


def test_chat_reply_with_money_or_new_numbers_falls_back_to_script(client):
    for bad in ("That will be about £300.", "We can do 10% off.", "Delivery in 9 days, what size?"):
        client.app.state.llm = WriterLLM(bad)
        r = client.post("/api/chat", json={"message": "a swatch book please"}).json()
        assert "ai" not in r and r["reply"] == "How many books do you need?"


def test_chat_works_without_a_model(client):
    client.app.state.llm = None
    r = client.post("/api/chat", json={"message": "swatch_book"}).json()
    assert r["reply"] == "How many books do you need?" and r["choices"] and "ai" not in r


def test_new_requests_counter(client):
    client.app.state.llm = None
    assert client.get("/api/requests/new").json()["count"] == 0
    # A finished chat request and a "talk to a person" message are both new.
    data = _walk(client, typed={**CONTACT, "company": "Private customer"})
    assert client.post("/api/chat", json={"fields": data["fields"], "confirm": True}).json()["sent"]
    client.post("/api/chat", json={"message": "talk to a person please"})
    new = client.get("/api/requests/new").json()
    assert new["count"] == 2
    chat_item = next(i for i in new["items"] if i["kind"] == "quote")
    # A private customer is listed under their own name.
    assert chat_item["customer"] == "Priya Test (chat enquiry)" and chat_item["quote_number"]
    # The quote shows where it came from, and History can filter to website quotes.
    full = client.get(f"/api/quotes/{chat_item['quote_id']}").json()
    assert full["origin"]["source"] == "chat" and full["origin"]["reviewed_at"] is None
    web = client.get("/api/quotes?source=web").json()
    assert web["total"] == 1 and web["items"][0]["web_source"] == "chat"
    assert client.get("/api/quotes?limit=5").json()["items"][0]["web_source"] in ("chat", None)
    # Reviewing removes it from the count and is audited.
    r = client.post(f"/api/requests/{chat_item['id']}/reviewed", headers={"X-Pike-User": "sam.designer"}).json()
    assert r["remaining"] == 1 and r["reviewed_by"] == "sam.designer"
    assert any(e["action"] == "request_reviewed" for e in client.get("/api/audit").json())
    assert client.get(f"/api/quotes/{chat_item['quote_id']}").json()["origin"]["reviewed_by"] == "sam.designer"
    assert client.post("/api/requests/99999/reviewed").status_code == 404


def test_chat_request_stops_being_new_once_the_quote_moves_on(client):
    client.app.state.llm = None
    data = _walk(client, typed=CONTACT)
    client.post("/api/chat", json={"fields": data["fields"], "confirm": True})
    item = client.get("/api/requests/new").json()["items"][0]
    from app.db import Quote

    with client.app.state.db.session() as s:
        s.get(Quote, item["quote_id"]).status = "issued"
    assert client.get("/api/requests/new").json()["count"] == 0
