"""Task 1: approval for flagged quotes.

A normal quote issues directly. A flagged one (unusual, low margin, or overridden
beyond the threshold) needs someone other than its author to approve it first.
"""

from __future__ import annotations

from decimal import Decimal

from .conftest import ADMIN, APPROVER, DESIGNER
from .test_api import approve_flow, change_rate, example, save


def total_override(client, spec, pct):
    """An override that moves the engine total by ``pct`` percent."""
    p = client.post("/api/price", json={"spec": spec}).json()
    engine = Decimal(p["result"]["totals"]["subtotal_ex_vat"])
    new = (engine * (1 + Decimal(pct) / 100)).quantize(Decimal("0.01"))
    return [{"target": "total", "new_value": str(new), "reason_category": "complexity_underestimated", "reason": "Hand-finished edges"}]


def flagged(client, headers=DESIGNER, pct=20):
    spec = example(client)
    return save(client, spec, total_override(client, spec, pct), headers=headers)


def test_normal_quote_issues_directly(client):
    spec = example(client)
    p = client.post("/api/price", json={"spec": spec}).json()
    assert p["approval_check"] == {"required": False, "reasons": []}
    q = save(client, spec, status="issued")
    assert q["status"] == "issued"
    # and it cannot be sent for approval, because it does not need it
    d = save(client, spec)
    r = client.post(f"/api/quotes/{d['id']}/request-approval", json={}, headers=DESIGNER)
    assert r.status_code == 400 and "does not need approval" in r.text


def test_override_beyond_threshold_is_flagged_and_cannot_be_issued(client):
    spec = example(client)
    ovs = total_override(client, spec, 20)
    p = client.post("/api/price", json={"spec": spec, "overrides": ovs}).json()
    assert p["approval_check"]["required"]
    assert [r["code"] for r in p["approval_check"]["reasons"]] == ["override_beyond_threshold"]
    # issuing straight from a new quote is refused
    r = client.post("/api/quotes", json={"spec": spec, "overrides": ovs, "status": "issued"}, headers=DESIGNER)
    assert r.status_code == 400 and "needs approval" in r.text
    # and from a saved draft
    q = save(client, spec, ovs)
    r = client.post(f"/api/quotes/{q['id']}/status", json={"status": "issued"}, headers=DESIGNER)
    assert r.status_code == 400 and "needs approval" in r.text
    # a small override stays under the threshold
    p = client.post("/api/price", json={"spec": spec, "overrides": total_override(client, spec, 5)}).json()
    assert not p["approval_check"]["required"]


def test_low_margin_is_flagged(client):
    spec = example(client)
    ov = [{"target": "margin_pct", "new_value": "22", "reason_category": "customer_relationship", "reason": "Key account"}]
    p = client.post("/api/price", json={"spec": spec, "overrides": ov}).json()
    codes = [r["code"] for r in p["approval_check"]["reasons"]]
    assert "margin_below_approval" in codes


def test_approve_then_issue_and_everything_is_audited(client):
    q = flagged(client)
    r = client.post(f"/api/quotes/{q['id']}/request-approval", json={"note": "please check"}, headers=DESIGNER)
    assert r.status_code == 200 and r.json()["status"] == "awaiting_approval"
    waiting = client.get("/api/approvals/quotes").json()["waiting"]
    item = next(w for w in waiting if w["id"] == q["id"])
    assert item["approval"]["reasons"][0]["code"] == "override_beyond_threshold"
    # cannot issue while waiting
    assert client.post(f"/api/quotes/{q['id']}/status", json={"status": "issued"}, headers=DESIGNER).status_code == 400
    # a designer cannot decide
    assert client.post(f"/api/quotes/{q['id']}/approval", json={"decision": "approve"}, headers=DESIGNER).status_code == 403
    r = client.post(f"/api/quotes/{q['id']}/approval", json={"decision": "approve", "note": "fine for this customer"}, headers=APPROVER)
    assert r.status_code == 200 and r.json()["status"] == "approved" and r.json()["approved"]
    r = client.post(f"/api/quotes/{q['id']}/status", json={"status": "issued"}, headers=DESIGNER)
    assert r.status_code == 200 and r.json()["status"] == "issued"
    actions = [e["action"] for e in client.get("/api/audit?entity=quote").json() if e["entity_id"] == q["number"]]
    assert {"approval_requested", "quote_approved", "status_changed"} <= set(actions)
    ev = next(e for e in client.get("/api/audit?entity=quote").json() if e["action"] == "quote_approved" and e["entity_id"] == q["number"])
    assert ev["user"] == "jo.approver" and ev["note"] == "fine for this customer"


def test_self_approval_is_blocked(client):
    q = flagged(client, headers=ADMIN)  # built by an admin, who could otherwise approve
    client.post(f"/api/quotes/{q['id']}/request-approval", json={}, headers=ADMIN)
    r = client.post(f"/api/quotes/{q['id']}/approval", json={"decision": "approve"}, headers=ADMIN)
    assert r.status_code == 403 and "cannot approve" in r.text
    assert client.get(f"/api/quotes/{q['id']}").json()["status"] == "awaiting_approval"


def test_reject_needs_a_reason_and_blocks_issue(client):
    q = flagged(client)
    client.post(f"/api/quotes/{q['id']}/request-approval", json={}, headers=DESIGNER)
    r = client.post(f"/api/quotes/{q['id']}/approval", json={"decision": "reject"}, headers=APPROVER)
    assert r.status_code == 400 and "reason" in r.text
    r = client.post(f"/api/quotes/{q['id']}/approval", json={"decision": "reject", "note": "Price is too far above list"}, headers=APPROVER)
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    assert client.post(f"/api/quotes/{q['id']}/status", json={"status": "issued"}, headers=DESIGNER).status_code == 400
    ev = [e for e in client.get("/api/audit?entity=quote").json() if e["entity_id"] == q["number"] and e["action"] == "quote_rejected"]
    assert ev and ev[0]["note"] == "Price is too far above list"


def test_send_back_returns_a_draft_with_the_comment(client):
    q = flagged(client)
    client.post(f"/api/quotes/{q['id']}/request-approval", json={}, headers=DESIGNER)
    r = client.post(f"/api/quotes/{q['id']}/approval", json={"decision": "send_back", "note": "Split the override by line"}, headers=APPROVER)
    body = r.json()
    assert r.status_code == 200 and body["status"] == "draft"
    assert body["approval"]["state"] == "sent_back" and body["approval"]["decision_note"] == "Split the override by line"


def test_editing_an_approved_quote_voids_the_approval(client):
    q = flagged(client)
    client.post(f"/api/quotes/{q['id']}/request-approval", json={}, headers=DESIGNER)
    client.post(f"/api/quotes/{q['id']}/approval", json={"decision": "approve", "note": "ok"}, headers=APPROVER)
    spec = q["spec"]
    spec["books"] = 55
    r = client.put(f"/api/quotes/{q['id']}", json={"spec": spec, "overrides": q["overrides"]}, headers=DESIGNER)
    assert r.status_code == 200 and r.json()["status"] == "draft" and r.json()["approval"]["state"] == "voided"
    assert client.post(f"/api/quotes/{q['id']}/status", json={"status": "issued"}, headers=DESIGNER).status_code == 400


def test_threshold_change_goes_through_approval_and_changes_the_outcome(client):
    spec = example(client)
    ovs = total_override(client, spec, 20)
    assert client.post("/api/price", json={"spec": spec, "overrides": ovs}).json()["approval_check"]["required"]
    v = change_rate(client, "approval_override_max_pct", "25")
    # a draft changes nothing until it is approved
    assert client.post("/api/price", json={"spec": spec, "overrides": ovs}).json()["approval_check"]["required"]
    approve_flow(client, "rates", v)
    assert not client.post("/api/price", json={"spec": spec, "overrides": ovs}).json()["approval_check"]["required"]
    q = save(client, spec, ovs, status="issued")
    assert q["status"] == "issued"


def test_approval_statuses_cannot_be_set_directly(client):
    q = flagged(client)
    for status in ("approved", "awaiting_approval", "rejected"):
        r = client.post(f"/api/quotes/{q['id']}/status", json={"status": status}, headers=APPROVER)
        assert r.status_code == 422  # not an allowed value for the plain status endpoint


def test_seed_has_quotes_waiting(client):
    waiting = client.get("/api/approvals/quotes").json()["waiting"]
    assert len(waiting) >= 2 and all("(synthetic)" in w["customer"] for w in waiting)


def test_no_early_acceptance_or_customer_pdf(client):
    q = flagged(client)
    url = f"/api/quotes/{q['id']}"
    assert client.get(url + "/pdf?view=customer").status_code == 400
    assert client.post(url + "/status", json={"status": "accepted"}).status_code == 400
