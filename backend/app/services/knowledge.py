"""Versioned rule sets and rate sets: drafts, validation, approval, diff, import/export.

A live version is immutable. An admin edits a draft copy; a different user must
approve it before it goes live (WF-02). Each rule, rate, stage and shipping band
carries its own version number, bumped when a draft changes it, so a quote line
can say "rule R-001 v3".
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any, Literal

import yaml
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import KnowledgeVersion, utcnow
from ..engine.models import RateSet, RuleSet
from ..engine.validate import RuleSetInvalid, parse_rate_set, parse_rule_set, validate_rates, validate_rules
from ..seedload import seed_rates, seed_rules
from . import audit

Kind = Literal["rules", "rates"]


class KnowledgeError(ValueError):
    pass


class PermissionDenied(PermissionError):
    pass


# Items inside a payload that carry their own version numbers.
_ITEM_LISTS: dict[str, list[tuple[str, str]]] = {
    "rules": [("rules", "id")],
    "rates": [("rates", "key"), ("stages", "key"), ("shipping", "key")],
}


def ensure_seeded(s: Session) -> None:
    for kind, model in (("rules", seed_rules()), ("rates", seed_rates())):
        exists = s.scalar(select(func.count()).select_from(KnowledgeVersion).where(KnowledgeVersion.kind == kind))
        if not exists:
            s.add(
                KnowledgeVersion(
                    kind=kind,
                    version=1,
                    status="live",
                    payload=model.model_dump(mode="json", exclude_none=True),
                    author="seed",
                    approver="seed",
                    note="Seed estimates for the prototype",
                    effective_from=utcnow(),
                    decided_at=utcnow(),
                )
            )
    s.flush()
    # Older demo databases have no approval thresholds. Offer them as a
    # versioned draft so the existing rates stay intact until a human approves.
    live = live_row(s, "rates")
    keys = {r["key"] for r in live.payload["rates"]}
    additions = [r.model_dump(mode="json", exclude_none=True) for r in seed_rates().rates if r.category == "approval" and r.key not in keys]
    missing = {r["key"] for r in additions}
    if additions and not any(missing <= {r["key"] for r in v.payload["rates"]} for v in list_versions(s, "rates") if v.version != live.version):
        body = {**live.payload, "rates": [*live.payload["rates"], *additions]}
        create_draft(s, "rates", "seed", "admin", body, "Review demo quote approval thresholds")


def live_row(s: Session, kind: Kind) -> KnowledgeVersion:
    row = s.scalar(select(KnowledgeVersion).where(KnowledgeVersion.kind == kind, KnowledgeVersion.status == "live"))
    if row is None:
        raise KnowledgeError(f"no live {kind} version")
    return row


def get_row(s: Session, kind: Kind, version: int) -> KnowledgeVersion:
    row = s.scalar(select(KnowledgeVersion).where(KnowledgeVersion.kind == kind, KnowledgeVersion.version == version))
    if row is None:
        raise KnowledgeError(f"{kind} version {version} not found")
    return row


@lru_cache(maxsize=256)
def _parse_cached(kind: str, version: int, payload_json: str) -> RuleSet | RateSet:
    data = json.loads(payload_json)
    data["version"] = version
    return RuleSet.model_validate(data) if kind == "rules" else RateSet.model_validate(data)


def to_model(row: KnowledgeVersion) -> Any:
    if row.status in ("live", "retired"):
        # immutable versions can be cached safely
        return _parse_cached(row.kind, row.version, json.dumps(row.payload, sort_keys=True))
    data = dict(row.payload)
    data["version"] = row.version
    return RuleSet.model_validate(data) if row.kind == "rules" else RateSet.model_validate(data)


def live_rules(s: Session) -> RuleSet:
    m: RuleSet = to_model(live_row(s, "rules"))
    return m


def live_rates(s: Session) -> RateSet:
    m: RateSet = to_model(live_row(s, "rates"))
    return m


def rules_at(s: Session, version: int) -> RuleSet:
    m: RuleSet = to_model(get_row(s, "rules", version))
    return m


def rates_at(s: Session, version: int) -> RateSet:
    m: RateSet = to_model(get_row(s, "rates", version))
    return m


def list_versions(s: Session, kind: Kind | None = None) -> list[KnowledgeVersion]:
    q = select(KnowledgeVersion).order_by(KnowledgeVersion.kind, KnowledgeVersion.version.desc())
    if kind:
        q = q.where(KnowledgeVersion.kind == kind)
    return list(s.scalars(q))


# --------------------------------------------------------------------- validation


def validate_payload(s: Session, kind: Kind, payload: dict[str, Any], version: int) -> RuleSet | RateSet:
    """Parse and validate a payload. Raises RuleSetInvalid with every problem found."""
    data = dict(payload)
    data["version"] = version
    if kind == "rules":
        rules = parse_rule_set(data)
        errors = validate_rules(rules, live_rates(s))
        if errors:
            raise RuleSetInvalid(errors)
        return rules
    rates = parse_rate_set(data)
    errors = validate_rates(rates)
    # the live rules must still make sense against the new rates
    errors += [e for e in validate_rules(live_rules(s), rates) if "rate" in e or "variable" in e]
    if errors:
        raise RuleSetInvalid(errors)
    return rates


def _bump_item_versions(kind: Kind, base: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    out = dict(new)
    for list_name, key in _ITEM_LISTS[kind]:
        base_items = {it[key]: it for it in base.get(list_name, [])}
        items = []
        for it in new.get(list_name, []):
            it = dict(it)
            old = base_items.get(it.get(key))
            if old is None:
                it["version"] = 1
            else:
                old_cmp = {k: v for k, v in old.items() if k != "version"}
                new_cmp = {k: v for k, v in it.items() if k != "version"}
                it["version"] = old.get("version", 1) if _norm(old_cmp) == _norm(new_cmp) else old.get("version", 1) + 1
            items.append(it)
        out[list_name] = items
    return out


def _norm(v: Any) -> Any:
    """Normalise numbers so '18.5' and '18.50' compare equal."""
    if isinstance(v, dict):
        return {k: _norm(x) for k, x in v.items() if x is not None}
    if isinstance(v, list):
        return [_norm(x) for x in v]
    if isinstance(v, str):
        try:
            from decimal import Decimal

            return str(Decimal(v).normalize())
        except Exception:
            return v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        from decimal import Decimal

        return str(Decimal(str(v)).normalize())
    return v


# ------------------------------------------------------------------------ drafts


def _next_version(s: Session, kind: Kind) -> int:
    return int(s.scalar(select(func.max(KnowledgeVersion.version)).where(KnowledgeVersion.kind == kind)) or 0) + 1


def create_draft(s: Session, kind: Kind, user: str, role: str, payload: dict[str, Any] | None = None, note: str = "") -> KnowledgeVersion:
    if role != "admin":
        raise PermissionDenied("only a rules admin can create a draft")
    live = live_row(s, kind)
    version = _next_version(s, kind)
    body = payload if payload is not None else {k: v for k, v in live.payload.items() if k != "version"}
    model = validate_payload(s, kind, body, version)
    stored = _bump_item_versions(kind, live.payload, model.model_dump(mode="json", exclude_none=True))
    row = KnowledgeVersion(kind=kind, version=version, status="draft", payload=stored, based_on=live.version, author=user, note=note)
    s.add(row)
    s.flush()
    audit.log(s, user, role, "draft_created", f"{kind}_version", str(version), None, {"based_on": live.version}, note)
    return row


def update_draft(s: Session, kind: Kind, version: int, user: str, role: str, payload: dict[str, Any], note: str | None = None) -> KnowledgeVersion:
    if role != "admin":
        raise PermissionDenied("only a rules admin can edit a draft")
    row = get_row(s, kind, version)
    if row.status != "draft":
        raise KnowledgeError(f"{kind} v{version} is {row.status}; only drafts can be edited")
    base = get_row(s, kind, row.based_on) if row.based_on else live_row(s, kind)
    model = validate_payload(s, kind, payload, version)
    before = row.payload
    row.payload = _bump_item_versions(kind, base.payload, model.model_dump(mode="json", exclude_none=True))
    if note is not None:
        row.note = note
    s.flush()
    changes = diff_payloads(kind, before, row.payload)
    audit.log(s, user, role, "draft_edited", f"{kind}_version", str(version), {"changes": len(changes)}, {"changes": changes[:20]})
    return row


def submit(s: Session, kind: Kind, version: int, user: str, role: str) -> KnowledgeVersion:
    row = get_row(s, kind, version)
    if role != "admin":
        raise PermissionDenied("only a rules admin can submit a draft")
    if row.status != "draft":
        raise KnowledgeError(f"{kind} v{version} is {row.status}, not a draft")
    if kind == "rules":
        from .conflicts import checks

        if any(v.label == "conflicts_with" for _, v in checks(to_model(row), live_rules(s))):
            raise KnowledgeError("Resolve conflicting rules in the draft before submitting.")
    row.status = "pending"
    row.submitted_at = utcnow()
    audit.log(s, user, role, "submitted_for_approval", f"{kind}_version", str(version), {"status": "draft"}, {"status": "pending"})
    return row


def approve(s: Session, kind: Kind, version: int, user: str, role: str, note: str = "") -> KnowledgeVersion:
    if role not in ("approver", "admin"):
        raise PermissionDenied("only an approver or admin can approve a change")
    row = get_row(s, kind, version)
    if row.status != "pending":
        raise KnowledgeError(f"{kind} v{version} is {row.status}; only pending changes can be approved")
    if row.author == user:
        raise PermissionDenied("the author of a change cannot approve it")
    if kind == "rules":
        from .conflicts import checks

        if row.based_on != live_row(s, kind).version:
            raise KnowledgeError("The rule set has changed. Recreate this proposal against the current version.")
        if any(v.label == "conflicts_with" for _, v in checks(to_model(row), live_rules(s))):
            raise KnowledgeError("Resolve conflicting rules before approval. Edit the draft or choose a winner.")
    # re-validate against what is live now
    model = validate_payload(s, kind, {k: v for k, v in row.payload.items() if k != "version"}, version)
    del model
    live = live_row(s, kind)
    live.status = "retired"
    row.status = "live"
    row.approver = user
    row.review_note = note
    row.decided_at = utcnow()
    row.effective_from = utcnow()
    s.flush()
    audit.log(s, user, role, "approved", f"{kind}_version", str(version), {"live": live.version}, {"live": version}, note)
    return row


def reject(s: Session, kind: Kind, version: int, user: str, role: str, note: str) -> KnowledgeVersion:
    if role not in ("approver", "admin"):
        raise PermissionDenied("only an approver or admin can reject a change")
    row = get_row(s, kind, version)
    if row.status != "pending":
        raise KnowledgeError(f"{kind} v{version} is {row.status}; only pending changes can be rejected")
    row.status = "rejected"
    row.approver = user
    row.review_note = note
    row.decided_at = utcnow()
    audit.log(s, user, role, "rejected", f"{kind}_version", str(version), {"status": "pending"}, {"status": "rejected"}, note)
    return row


def discard(s: Session, kind: Kind, version: int, user: str, role: str) -> None:
    row = get_row(s, kind, version)
    if row.status not in ("draft", "rejected"):
        raise KnowledgeError("only a draft or rejected version can be discarded")
    if role != "admin":
        raise PermissionDenied("only a rules admin can discard a draft")
    audit.log(s, user, role, "draft_discarded", f"{kind}_version", str(version), {"status": row.status}, None)
    s.delete(row)


# -------------------------------------------------------------------------- diff


def diff_payloads(kind: Kind, a: dict[str, Any], b: dict[str, Any]) -> list[dict[str, Any]]:
    """Item-level differences between two payloads (ADM-05)."""
    out: list[dict[str, Any]] = []
    for list_name, key in _ITEM_LISTS[kind]:
        ia = {it[key]: it for it in a.get(list_name, [])}
        ib = {it[key]: it for it in b.get(list_name, [])}
        for k in ib.keys() - ia.keys():
            out.append({"section": list_name, "id": k, "change": "added", "after": ib[k]})
        for k in ia.keys() - ib.keys():
            out.append({"section": list_name, "id": k, "change": "removed", "before": ia[k]})
        for k in ia.keys() & ib.keys():
            ca = {x: y for x, y in ia[k].items() if x != "version"}
            cb = {x: y for x, y in ib[k].items() if x != "version"}
            if _norm(ca) != _norm(cb):
                fields = sorted({f for f in set(ca) | set(cb) if _norm(ca.get(f)) != _norm(cb.get(f))})
                out.append(
                    {
                        "section": list_name,
                        "id": k,
                        "change": "changed",
                        "fields": fields,
                        "before": {f: ca.get(f) for f in fields},
                        "after": {f: cb.get(f) for f in fields},
                    }
                )
    if kind == "rules" and _norm(a.get("options")) != _norm(b.get("options")):
        for field in sorted(set(a.get("options", {})) | set(b.get("options", {}))):
            oa = {o["key"]: o for o in a.get("options", {}).get(field, [])}
            ob = {o["key"]: o for o in b.get("options", {}).get(field, [])}
            for k in ob.keys() - oa.keys():
                out.append({"section": f"options.{field}", "id": k, "change": "added", "after": ob[k]})
            for k in oa.keys() - ob.keys():
                out.append({"section": f"options.{field}", "id": k, "change": "removed", "before": oa[k]})
            for k in oa.keys() & ob.keys():
                if _norm(oa[k]) != _norm(ob[k]):
                    out.append({"section": f"options.{field}", "id": k, "change": "changed", "before": oa[k], "after": ob[k]})
    out.sort(key=lambda d: (d["section"], str(d["id"])))
    return out


def diff_versions(s: Session, kind: Kind, a: int, b: int) -> list[dict[str, Any]]:
    return diff_payloads(kind, get_row(s, kind, a).payload, get_row(s, kind, b).payload)


# ------------------------------------------------------------------ import/export


def export_yaml(s: Session, kind: Kind, version: int) -> str:
    row = get_row(s, kind, version)
    data = dict(row.payload)
    data["version"] = row.version
    header = f"# Pikestaff {kind} set v{row.version} ({row.status})\n"
    return header + yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def import_yaml(s: Session, kind: Kind, text: str, user: str, role: str) -> KnowledgeVersion:
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise RuleSetInvalid([f"not valid YAML/JSON: {exc}"]) from exc
    if not isinstance(data, dict):
        raise RuleSetInvalid(["the file must hold a mapping"])
    data.pop("version", None)
    return create_draft(s, kind, user, role, data, note="Imported from file")
