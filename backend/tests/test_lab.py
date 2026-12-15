from .conftest import ADMIN, APPROVER


def test_price_guard(client):
    spec = client.get("/api/example-spec").json()
    p = client.post("/api/price", json={"spec": spec}).json()
    assert not p["approval_check"]["required"] and len(p["ml_similar"]) == 5
    assert client.post("/api/lab/broken").json()["check"]["unusual"]
    assert client.post("/api/price", json={"spec": spec}).json()["result"]["totals"]["subtotal_ex_vat"] == "1330.55"
    spec["books"] = 5000
    p = client.post("/api/price", json={"spec": spec}).json()
    assert p["ml_check"]["novel"] and p["approval_check"]["required"]
    assert client.post("/api/quotes", json={"spec": spec, "status": "issued"}).status_code == 400


def test_review(client, rules):
    from app.services.review import sentence

    assert all(len(sentence(r)) > 20 for r in rules.rules)
    d = client.get("/api/lab/review").json()
    assert d["technical"] is None and d["example"]["before"] != d["example"]["after"]
    assert client.post("/api/lab/review", json={"answer": "correct", "note": "Use 12%"}).json()["amount"] == 12
    assert client.post("/api/lab/review", json={"answer": "no"}).is_success
    assert client.post("/api/lab/review", headers=ADMIN, json={"answer": "yes"}).json()["version"] == 2


def test_tree(client):
    url = "/api/lab/tree/labour"
    data = client.get(url, headers=ADMIN).json()["leaves"]
    assert len([x for x in data if x["value"] == 15]) == 2
    for leaf in data:
        if not leaf["eligible"]:
            assert client.post(url + "/" + leaf["key"], headers=ADMIN).status_code == 400
    leaf = next(x for x in data if x["eligible"] and x["value"] == 15)
    version = client.post(url + "/" + leaf["key"], headers=ADMIN).json()["version"]
    uri = f"/api/knowledge/rules/{version}"
    assert client.get(uri).json()["payload"]["rules"][-1]["condition"] == leaf["condition"]
    assert client.get(uri + "/impact").is_success


def test_patterns(client):
    url = "/api/lab/patterns"
    rows = client.get(url, headers=ADMIN).json()
    assert {"velvet", "rush"} <= {r["key"] for r in rows}
    assert all(len(r["quotes"]) >= 5 for r in rows)
    assert client.post(url + "/rush/dismiss", headers=ADMIN, json={"note": "Already charged"}).is_success
    assert all(r["key"] != "rush" for r in client.get(url, headers=ADMIN).json())
    v = client.post(url + "/velvet/draft", headers=ADMIN, json={}).json()["version"]
    assert client.get(f"/api/knowledge/rules/{v}/impact").json()["quotes_changed"] > 0


def test_conflict(client):
    for name, label in [("new", "new"), ("duplicate", "duplicate_of"), ("conflict", "conflicts_with")]:
        out = client.get("/api/lab/compare/" + name, headers=ADMIN).json()
        assert out["deterministic"]["label"] == out["retrieval"]["verdict"]["label"] == label
    body = client.get("/api/knowledge/rules/live").json()["payload"]
    r = next(r for r in body["rules"] if r["id"] == "R-009d")
    body["rules"].append({**r, "id": "R-901", "effect": {"action": "add_complexity", "amount": 0.2}})
    v = client.post("/api/knowledge/rules/drafts", headers=ADMIN, json={"payload": body}).json()["version"]
    url = f"/api/knowledge/rules/{v}"
    assert client.post(url + "/submit", headers=ADMIN).status_code == 400
    assert client.post(f"/api/lab/resolve/{v}/draft", headers=ADMIN).is_success
    assert client.post(url + "/submit", headers=ADMIN).is_success
    assert client.post(url + "/approve", json={}, headers=APPROVER).is_success


def test_benchmark(client):
    from app.services.evaluation import same

    assert same(1, 1.0001) and not same(1, 1.1)
    scores = [client.post("/api/lab/eval/" + mode, headers=ADMIN).json() for mode in ("standard", "weak")]
    print(scores)
    assert scores[0]["precision"] == 0.875 and scores[0]["recall"] > scores[1]["recall"]
    assert len(client.get("/api/lab/eval", headers=ADMIN).json()) == 2


def test_local(client, monkeypatch):

    import httpx

    from app.services import providers

    def offline(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(providers.httpx, "post", offline)
    url = "/api/lab/provider/local/save"
    assert client.post(url).status_code == 403
    assert client.post(url, headers=ADMIN).json()["provider"] == "replay"

    def mock(url, json, **kwargs):
        assert url.endswith("/api/generate") and "properties" in json["format"]
        return httpx.Response(
            200, request=httpx.Request("POST", url), json={"response": '{"ok":true}' if "ok" in json["format"]["properties"] else '{"items":[]}'}
        )

    monkeypatch.setattr(providers.httpx, "post", mock)
    assert client.post(url, headers=ADMIN).json()["provider"] == "local"
    assert client.post("/api/capture", headers=ADMIN, json={"text": "No rules today."}).json()["items"] == []


def test_schedule(client):
    from importlib.util import find_spec

    plans = []
    for rush in (0, 1):
        data = client.get(f"/api/lab/schedule?rush={rush}").json()
        if find_spec("ortools"):
            assert data["engine"].startswith("OR-Tools")
        plan = data["plan"]
        assert len(plan) == 3 * (10 + rush)
        assert any(r["start"] >= 480 for r in plan)
        assert all(0 <= r["start"] < r["end"] <= 960 and not r["start"] < 480 < r["end"] for r in plan)
        for key in ("number", "machine"):
            for val in {r[key] for r in plan}:
                group = sorted([r for r in plan if r[key] == val], key=lambda r: r["start"])
                if key == "number":
                    assert [r["machine"] for r in group] == ["Cutting", "Edge finishing", "Binding"]
                assert all(a["end"] <= b["start"] for a, b in zip(group, group[1:], strict=False))
        plans.append({r["number"]: r["start"] for r in plan if r["machine"] == "Cutting"})
    assert any(plans[1][n] != t for n, t in plans[0].items())


def test_offline_start_and_persisted_preference(tmp_path, monkeypatch):
    import httpx
    from fastapi.testclient import TestClient

    from app.main import create_app

    from .conftest import _settings

    def offline(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx, "post", offline)
    cfg = _settings(tmp_path, 0)
    with TestClient(create_app(cfg)) as c:
        assert c.get("/api/lab/provider", headers=ADMIN).json()["selected"] == "replay"
        assert c.post("/api/lab/provider/local/save", headers=ADMIN).json()["provider"] == "replay"
    with TestClient(create_app(cfg)) as c:
        info = c.get("/api/lab/provider", headers=ADMIN).json()
        assert info["selected"] == "local" and "replay" in info["notice"]


def test_admin_price_threshold(client):
    data = client.get("/api/knowledge/rates/live").json()["payload"]
    next(r for r in data["rates"] if r["key"] == "ml_delta_pct")["value"] = "0"
    v = client.post("/api/knowledge/rates/drafts", headers=ADMIN, json={"payload": data}).json()["version"]
    url = f"/api/knowledge/rates/{v}"
    assert client.get(url + "/impact").is_success
    assert client.post(url + "/submit", headers=ADMIN).is_success
    assert client.post(url + "/approve", headers=APPROVER, json={}).is_success
    data = client.post("/api/price", json={"spec": client.get("/api/example-spec").json()}).json()
    assert data["ml_check"]["unusual"] and data["approval_check"]["required"]
    assert data["result"]["totals"]["subtotal_ex_vat"] == "1330.55"
