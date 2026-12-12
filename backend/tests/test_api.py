"""API: endpoints, roles, approval workflow, impact check, history and reproducibility."""

from __future__ import annotations

import copy
from decimal import Decimal

from .conftest import ADMIN, APPROVER, DESIGNER


def example(client):
    return client.get("/api/example-spec").json()


def save(client, spec, overrides=None, headers=DESIGNER, status=None):
    body = {"spec": spec, "overrides": overrides or []}
    if status:
        body["status"] = status
    r = client.post("/api/quotes", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def change_rate(client, key, value, headers=ADMIN):
    live = client.get("/api/knowledge/rates/live").json()
    payload = copy.deepcopy(live["payload"])
    payload.pop("version", None)
    for r in payload["rates"]:
        if r["key"] == key:
            r["value"] = value
    d = client.post("/api/knowledge/rates/drafts", json={"payload": payload, "note": f"{key} to {value}"}, headers=headers)
    assert d.status_code == 201, d.text
    return d.json()["version"]


def approve_flow(client, kind, version):
    assert client.post(f"/api/knowledge/{kind}/{version}/submit", headers=ADMIN).status_code == 200
    r = client.post(f"/api/knowledge/{kind}/{version}/approve", json={"note": "checked impact"}, headers=APPROVER)
    assert r.status_code == 200, r.text


# ----------------------------------------------------------------- meta / INT


def test_INT_01_openapi_docs_live(client):
    assert client.get("/docs").status_code == 200
    schema = client.get("/openapi.json").json()
    for path in ("/api/price", "/api/quotes", "/api/knowledge/{kind}/drafts", "/api/knowledge/{kind}/{version}/impact", "/api/intake"):
        assert path in schema["paths"]


def test_WF_01_demo_users_and_roles(client):
    meta = client.get("/api/meta").json()
    assert {u["role"] for u in meta["users"]} == {"designer", "admin", "approver"}
    assert "synthetic" in meta["notice"]
    assert client.get("/api/meta", headers={"X-Pike-User": "mallory"}).status_code == 200  # read endpoints ignore identity
    r = client.post("/api/knowledge/rates/drafts", json={}, headers={"X-Pike-User": "mallory"})
    assert r.status_code == 401


def test_price_validation_errors_are_422(client):
    spec = example(client)
    spec["books"] = 0
    r = client.post("/api/price", json={"spec": spec})
    assert r.status_code == 422
    spec = example(client)
    spec["fabrics"] = []
    assert client.post("/api/price", json={"spec": spec}).status_code == 422


def test_CFG_06_example_prices_via_api(client):
    r = client.post("/api/price", json={"spec": example(client), "as_of": "2026-12-01"}).json()
    assert r["result"]["ok"] is True
    assert r["result"]["totals"]["subtotal_ex_vat"] == "1330.55"
    assert isinstance(r["result"]["totals"]["subtotal_ex_vat"], str)  # money never travels as a float
    assert len(r["similar"]) == 3  # AI-04


# ---------------------------------------------------------------- quotes / HIS


def test_CFG_07_draft_saved_and_reopened(client):
    q = save(client, example(client))
    assert q["status"] == "draft" and q["number"].startswith("Q-")
    again = client.get(f"/api/quotes/{q['id']}").json()
    assert again["spec"] == q["spec"] and again["result"]["totals"] == q["result"]["totals"]


def test_CFG_07_blocked_spec_can_still_be_saved_as_draft(client):
    spec = example(client)
    spec["eco_build"] = True
    spec["cover"] = "pvc_coated"
    q = save(client, spec)
    assert q["ok"] is False
    r = client.post(f"/api/quotes/{q['id']}/status", json={"status": "issued"}, headers=DESIGNER)
    assert r.status_code == 400  # a blocked quote cannot be issued


def test_CFG_08_duplicate_opens_new_draft(client):
    q = save(client, example(client), status="issued")
    d = client.post(f"/api/quotes/{q['id']}/duplicate", headers=DESIGNER)
    assert d.status_code == 201
    dup = d.json()
    assert dup["id"] != q["id"] and dup["status"] == "draft" and dup["spec"]["fabrics"] == q["spec"]["fabrics"]


def test_HIS_01_saved_quote_stores_spec_versions_and_result(client):
    q = save(client, example(client))
    assert q["rules_version"] == 1 and q["rates_version"] == 1
    assert q["spec"]["customer_name"].endswith("(synthetic)")
    assert q["result"]["lines"]


def test_HIS_02_HIS_04_reopen_unchanged_and_reprice_shows_the_difference(client):
    q = save(client, example(client))
    before = q["result"]["totals"]["subtotal_ex_vat"]
    v = change_rate(client, "worker_rate", "24.00")
    approve_flow(client, "rates", v)
    assert client.get("/api/health").json()["rates_version"] == v
    rep = client.get(f"/api/quotes/{q['id']}/reproduce").json()
    assert rep["identical"] is True and rep["recalculated_total"] == before
    # re-pricing with the current rules does change it, and says why
    rp = client.get(f"/api/quotes/{q['id']}/reprice").json()
    assert Decimal(rp["new_total"]) > Decimal(before)
    assert rp["new_versions"]["rates"] == v
    assert any("worker_rate changed v1 to v2" in w for c in rp["changes"] for w in c["why"])


def test_HIS_03_list_with_search_and_filters(client):
    all_ = client.get("/api/quotes?limit=500").json()
    assert all_["total"] >= 210
    s = client.get("/api/quotes", params={"search": "marlow"}).json()
    assert s["total"] > 0 and all("Marlow" in i["customer"] for i in s["items"])
    lost = client.get("/api/quotes", params={"status": "lost", "limit": 500}).json()
    assert lost["total"] > 0 and all(i["status"] == "lost" and i["lost_reason"] for i in lost["items"])
    big = client.get("/api/quotes", params={"min_value": 5000, "limit": 500}).json()
    assert all(Decimal(i["total_ex_vat"]) >= 5000 for i in big["items"])
    dated = client.get("/api/quotes", params={"date_from": "2026-06-01", "date_to": "2026-06-30", "limit": 500}).json()
    assert all("2026-06" in i["as_of"] for i in dated["items"])
    golden = client.get("/api/quotes", params={"golden": True}).json()
    assert golden["total"] == 10


def test_QTE_05_status_changes_are_logged(client):
    q = save(client, example(client))
    assert client.post(f"/api/quotes/{q['id']}/status", json={"status": "issued"}, headers=DESIGNER).status_code == 200
    assert client.post(f"/api/quotes/{q['id']}/status", json={"status": "lost"}, headers=DESIGNER).status_code == 400  # needs reason
    r = client.post(f"/api/quotes/{q['id']}/status", json={"status": "lost", "lost_reason": "Competitor cheaper"}, headers=DESIGNER)
    assert r.json()["status"] == "lost"
    log = client.get("/api/audit").json()
    assert any(e["action"] == "status_changed" and e["after"] == {"status": "lost"} and e["note"] == "Competitor cheaper" for e in log)


def test_QTE_04_pdf_internal_and_customer(client):
    q = save(client, example(client))
    a = client.get(f"/api/quotes/{q['id']}/pdf?view=internal")
    b = client.get(f"/api/quotes/{q['id']}/pdf?view=customer")
    assert a.status_code == b.status_code == 200
    assert a.content.startswith(b"%PDF") and b.content.startswith(b"%PDF")
    assert len(a.content) > len(b.content)  # the internal view carries the costing


def test_INT_02_export_stable_schema(client):
    q = save(client, example(client))
    e = client.get(f"/api/quotes/{q['id']}/export").json()
    schema = client.get("/api/schema/quote-export").json()
    for k in schema["required"]:
        assert k in e
    assert e["schema_version"] == "1.0" and e["currency"] == "GBP"
    assert e["totals_pence"]["ex_vat"] == sum(ln["total_pence"] for ln in e["lines"])


# ------------------------------------------------------------------- overrides


def test_OVR_03_overrides_stored_and_queryable(client):
    spec = example(client)
    ov = [{"target": "total", "new_value": "1400.00", "reason_category": "complexity_underestimated", "reason": "Velvet needs careful cutting"}]
    q = save(client, spec, ov)
    assert q["result"]["totals"]["subtotal_ex_vat"] == "1400.00"
    rows = client.get("/api/overrides", params={"category": "complexity_underestimated"}).json()["items"]
    mine = [r for r in rows if r["quote_id"] == q["id"]]
    assert mine and mine[0]["pct_change"] > 0 and mine[0]["attrs"]["binding"] == "screw_post"
    by_rule = client.get("/api/overrides", params={"rule": "R-010a"}).json()["items"]
    assert any(r["quote_id"] == q["id"] for r in by_rule)
    assert any(e["action"] == "override" for e in client.get("/api/audit").json())


def test_OVR_02_save_blocked_without_reason(client):
    ov = [{"target": "total", "new_value": "1400.00", "reason_category": "other", "reason": ""}]
    r = client.post("/api/quotes", json={"spec": example(client), "overrides": ov}, headers=DESIGNER)
    assert r.status_code == 422


# ------------------------------------------------------------- admin / approvals


def test_ADM_01_rates_listed_by_category_with_versions(client):
    live = client.get("/api/knowledge/rates/live").json()
    cats = {r["category"] for r in live["payload"]["rates"]}
    assert {"labour", "machine", "material", "margin", "shipping"} <= cats
    assert all(r["version"] >= 1 and r["unit"] for r in live["payload"]["rates"])


def test_ADM_02_draft_never_changes_live(client):
    v = change_rate(client, "worker_rate", "30.00")
    assert client.get("/api/health").json()["rates_version"] == 1
    r = client.post("/api/price", json={"spec": example(client), "as_of": "2026-12-01"}).json()
    assert r["result"]["totals"]["subtotal_ex_vat"] == "1330.55"
    draft = client.get(f"/api/knowledge/rates/{v}").json()
    wr = next(x for x in draft["payload"]["rates"] if x["key"] == "worker_rate")
    assert wr["version"] == 2 and draft["status"] == "draft"


def test_ADM_03_invalid_change_rejected_via_api(client):
    live = client.get("/api/knowledge/rates/live").json()["payload"]
    for r in live["rates"]:
        if r["key"] == "margin_default":
            r["value"] = "500"
    r = client.post("/api/knowledge/rates/drafts", json={"payload": live}, headers=ADMIN)
    assert r.status_code == 422
    assert any("margin_default" in e for e in r.json()["detail"]["errors"])
    v = client.post("/api/knowledge/rates/validate", json={"payload": live}).json()
    assert v["ok"] is False


def test_ADM_04_non_programmer_rule_ring_max_pages_60(client):
    """The condition builder produces this payload: if binding = Ring then max pages = 60."""
    live = client.get("/api/knowledge/rules/live").json()["payload"]
    for r in live["rules"]:
        if r["id"] == "R-002b":
            r["effect"]["value"] = 60
    d = client.post("/api/knowledge/rules/drafts", json={"payload": live, "note": "Ring binders hold 60 pages"}, headers=ADMIN).json()
    approve_flow(client, "rules", d["version"])
    spec = example(client)
    spec.update(binding="ring", swatch_size="150x150")
    spec["fabrics"][0]["colourways"] = [f"C{i}" for i in range(36)]  # 36 + 16 swatches, 1 per page
    r = client.post("/api/price", json={"spec": spec}).json()["result"]
    assert r["derived"]["volumes"] == 2  # 52 swatches, over 40 per book, but pages no longer force a split beyond that
    assert all(f["rule_id"] != "R-002b" for f in r["rules_applied"])
    changes = client.get("/api/knowledge/rules/diff", params={"a": 1, "b": d["version"]}).json()["changes"]
    assert changes == [{"section": "rules", "id": "R-002b", "change": "changed", "fields": ["effect"],
                        "before": {"effect": {"action": "set_limit", "limit": "max_pages_per_volume", "value": 40}},
                        "after": {"effect": {"action": "set_limit", "limit": "max_pages_per_volume", "value": 60}}}]


def test_CFG_03_new_option_appears_without_code_change(client):
    live = client.get("/api/knowledge/rules/live").json()["payload"]
    live["options"]["edge_finish"].append({"key": "laser_cut", "label": "Laser cut", "attrs": {}})
    d = client.post("/api/knowledge/rules/drafts", json={"payload": live}, headers=ADMIN).json()
    approve_flow(client, "rules", d["version"])
    opts = client.get("/api/options").json()["options"]["edge_finish"]
    assert "laser_cut" in [o["key"] for o in opts]


def test_WF_02_author_cannot_approve_own_change(client):
    v = change_rate(client, "worker_rate", "19.00")
    assert client.post(f"/api/knowledge/rates/{v}/submit", headers=ADMIN).status_code == 200
    r = client.post(f"/api/knowledge/rates/{v}/approve", json={}, headers=ADMIN)
    assert r.status_code == 403 and "author" in r.json()["detail"]
    r = client.post(f"/api/knowledge/rates/{v}/approve", json={}, headers=DESIGNER)
    assert r.status_code == 403
    assert client.post(f"/api/knowledge/rates/{v}/approve", json={}, headers=APPROVER).status_code == 200


def test_WF_02_designer_cannot_create_or_submit(client):
    r = client.post("/api/knowledge/rates/drafts", json={}, headers=DESIGNER)
    assert r.status_code == 403


def test_WF_02_reject_needs_reason_and_keeps_live(client):
    v = change_rate(client, "worker_rate", "19.00")
    client.post(f"/api/knowledge/rates/{v}/submit", headers=ADMIN)
    assert client.post(f"/api/knowledge/rates/{v}/reject", json={"note": ""}, headers=APPROVER).status_code == 400
    r = client.post(f"/api/knowledge/rates/{v}/reject", json={"note": "Wait for payroll figures"}, headers=APPROVER)
    assert r.json()["status"] == "rejected"
    assert client.get("/api/health").json()["rates_version"] == 1


def test_WF_03_IMP_01_impact_report(client):
    v = change_rate(client, "worker_rate", "22.00")
    rep = client.get(f"/api/knowledge/rates/{v}/impact").json()
    assert rep["quotes_checked"] >= 210
    assert rep["quotes_changed"] > 0 and rep["increases"] == rep["quotes_changed"]
    assert Decimal(rep["total_value_shift"]) > 0
    assert rep["biggest_movers"] and rep["biggest_movers"][0]["why"]
    assert rep["changes"][0]["id"] == "worker_rate"


def test_IMP_02_golden_quotes_changed_are_listed(client):
    v = change_rate(client, "page_card_a4", "0.40")
    rep = client.get(f"/api/knowledge/rates/{v}/impact").json()
    assert rep["golden_changed"], "a rate every A4 golden quote uses must flag them"
    assert all(g["golden"] for g in rep["golden_changed"])


def test_IMP_02_change_that_blocks_quotes_is_reported(client):
    live = client.get("/api/knowledge/rules/live").json()["payload"]
    live["rules"].append({"id": "R-060", "name": "No foil", "type": "constraint", "condition": {"==": [{"var": "spec.cover_graphics"}, "foil_block"]},
                          "effect": {"action": "block"}, "message": "Foil press out of service"})
    d = client.post("/api/knowledge/rules/drafts", json={"payload": live}, headers=ADMIN).json()
    rep = client.get(f"/api/knowledge/rules/{d['version']}/impact").json()
    assert rep["quotes_newly_blocked"] > 0
    assert any(g["new"] is None for g in rep["golden_changed"])


def test_NFR_01_impact_check_is_fast(client):
    import time

    v = change_rate(client, "worker_rate", "22.00")
    t = time.perf_counter()
    rep = client.get(f"/api/knowledge/rates/{v}/impact").json()
    secs = time.perf_counter() - t
    per_quote = secs / rep["quotes_checked"]
    assert per_quote * 500 < 5.0, f"{per_quote * 500:.2f}s projected for 500 quotes"


def test_WF_04_audit_log_records_changes_and_is_append_only(client, tmp_path):
    v = change_rate(client, "worker_rate", "19.00")
    approve_flow(client, "rates", v)
    acts = [e["action"] for e in client.get("/api/audit").json()]
    assert {"draft_created", "submitted_for_approval", "approved"} <= set(acts)
    import pytest

    from app.db import AuditEvent

    db = client.app.state.db
    with pytest.raises(RuntimeError):
        with db.session() as s:
            e = s.query(AuditEvent).first()
            e.note = "tampered"
    with pytest.raises(RuntimeError):
        with db.session() as s:
            s.delete(s.query(AuditEvent).first())


def test_ADM_05_version_history_and_diff(client):
    v = change_rate(client, "fabric_wastage", "15")
    versions = client.get("/api/knowledge/rates/versions").json()
    assert [x["version"] for x in versions][:2] == [v, 1]
    diff = client.get("/api/knowledge/rates/diff", params={"a": 1, "b": v}).json()["changes"]
    assert diff[0]["id"] == "fabric_wastage" and diff[0]["before"]["value"] == "12" and diff[0]["after"]["value"] == "15"


def test_ADM_06_export_import_round_trip(client):
    y = client.get("/api/knowledge/rules/1/export?format=yaml").text
    r = client.post("/api/knowledge/rules/import", content=y, headers={**ADMIN, "Content-Type": "text/plain"})
    assert r.status_code == 201, r.text
    v = r.json()["version"]
    assert client.get("/api/knowledge/rules/diff", params={"a": 1, "b": v}).json()["changes"] == []
    j = client.get("/api/knowledge/rates/1/export?format=json").text
    r2 = client.post("/api/knowledge/rates/import", content=j, headers={**ADMIN, "Content-Type": "text/plain"})
    assert r2.status_code == 201
    assert client.get("/api/knowledge/rates/diff", params={"a": 1, "b": r2.json()["version"]}).json()["changes"] == []


def test_ADM_06_import_rejects_bad_file(client):
    r = client.post("/api/knowledge/rules/import", content="rules: [\n  - bad", headers={**ADMIN, "Content-Type": "text/plain"})
    assert r.status_code == 422


def test_golden_flag_needs_admin(client):
    q = save(client, example(client))
    assert client.post(f"/api/quotes/{q['id']}/golden", json={"golden": True}, headers=DESIGNER).status_code == 403
    assert client.post(f"/api/quotes/{q['id']}/golden", json={"golden": True}, headers=ADMIN).json()["golden"] is True


def test_discard_draft(client):
    v = change_rate(client, "worker_rate", "19.00")
    assert client.delete(f"/api/knowledge/rates/{v}", headers=ADMIN).status_code == 204
    assert client.get(f"/api/knowledge/rates/{v}").status_code == 400
