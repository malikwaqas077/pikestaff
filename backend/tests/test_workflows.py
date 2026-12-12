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
        assert client.get(f"/api/quotes/{q['id']}").json()["origin"] == {"text": original, "source": src}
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
    draft = send(message="Please make 60 sample books for us")
    assert draft["ready"] and "price" not in str(draft)
    fields = draft["fields"]
    blocked = send(fields={**fields, "book_size": "a5", "swatch_size": "200x300"})
    assert blocked["fixes"] and "price" not in str(blocked)
    assert send(fields=fields, confirm=True) == {"sent": True, "reply": "Your quote request has been sent to our team."}
    q = client.get("/api/quotes?search=Chat%20enquiry").json()["items"][0]
    assert q["status"] == "draft" and q["books"] == 60


def test_offline_chat(client):
    fields = {}
    for text in ("swatch_book", "a4", "100x100", "4, 6", "50", "2027-12-01", "uk_courier"):
        data = client.post("/api/chat", json={"fields": fields, "message": text}).json()
        fields = data["fields"]
    assert data["ready"] and fields["colours"] == [4, 6]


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
    assert "STEP: What book size?" in llm.last
    assert any(e["action"] == "chat_reply" for e in client.get("/api/audit").json())


def test_chat_reply_with_money_or_new_numbers_falls_back_to_script(client):
    for bad in ("That will be about £300.", "We can do 10% off.", "Delivery in 9 days, what size?"):
        client.app.state.llm = WriterLLM(bad)
        r = client.post("/api/chat", json={"message": "a swatch book please"}).json()
        assert "ai" not in r and r["reply"] == "What book size?"


def test_chat_works_without_a_model(client):
    client.app.state.llm = None
    r = client.post("/api/chat", json={"message": "swatch_book"}).json()
    assert r["reply"] == "What book size?" and "ai" not in r
