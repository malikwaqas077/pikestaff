"""Explainable insights from past quotes: no trained models.

* AI-02 unusual order flags: robust z-scores (median and MAD) against similar past
  quotes, plus plain rule checks.
* AI-03 rule suggestions: deterministic mining of designer overrides. An LLM may
  word the explanation; the numbers and the proposed rule come only from here.
* AI-04 similar past quotes: nearest neighbours on normalised spec features.

All history in the demo database is synthetic and labelled as such.
"""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import OverrideRecord, Quote, RuleSuggestion, utcnow
from ..engine.models import QuoteResult, QuoteSpec
from . import audit, knowledge
from .quotes import swatch_band

Z_LIMIT = 3.0
MIN_COMPARABLES = 8


# ------------------------------------------------------------------ statistics


def robust_z(x: float, sample: list[float]) -> tuple[float, float, float]:
    """Return (z, median, MAD). z uses the 0.6745 consistency constant."""
    med = statistics.median(sample)
    mad = statistics.median(abs(v - med) for v in sample)
    if mad == 0:
        mad = max(abs(med) * 0.05, 1e-9)  # avoid division by zero on identical samples
    return 0.6745 * (x - med) / mad, med, mad


def _band_label(band: str) -> str:
    return band.replace("-", " to ").replace("81+", "over 80")


def _fabric_metres(result: dict[str, Any]) -> float:
    fm = (result.get("derived") or {}).get("fabric_metres") or {}
    return float(sum(Decimal(str(v)) for v in fm.values()))


# ------------------------------------------------------------- AI-02: unusual


def unusual_flags(s: Session, spec: QuoteSpec, result: QuoteResult, exclude_id: int | None = None) -> list[dict[str, Any]]:
    if not result.ok or result.totals is None:
        return []
    flags: list[dict[str, Any]] = []
    distinct = int(result.derived["distinct_swatches"])
    band = swatch_band(distinct)
    ppb = float(result.totals.price_per_book)
    pps = float(result.totals.subtotal_ex_vat) / max(1, distinct * spec.books)
    metres = _fabric_metres(result.model_dump(mode="json"))

    past = [q for q in s.scalars(select(Quote).where(Quote.ok.is_(True))) if q.id != exclude_id]
    similar = [q for q in past if q.book_type == spec.book_type and swatch_band(q.distinct_swatches) == band]
    label = f"{_band_label(band)} swatch {spec.book_type.replace('_', ' ')}s"

    if len(similar) >= MIN_COMPARABLES:
        sample_ppb = [q.price_per_book_pence / 100 for q in similar]
        z, med, _ = robust_z(ppb, sample_ppb)
        if abs(z) > Z_LIMIT:
            ratio = ppb / med if med else 0
            flags.append({
                "code": "price_per_book",
                "kind": "statistical",
                "title": "Price per book is unusual",
                "message": f"Price per book is {ratio:.1f}x the usual for similar {label} "
                           f"(£{ppb:.2f} vs median £{med:.2f}, robust z = {z:.1f}, {len(similar)} past quotes).",
                "z": round(z, 2), "median": round(med, 2), "n": len(similar),
            })
        sample_pps = [q.total_pence / 100 / max(1, q.distinct_swatches * q.books) for q in similar]
        z2, med2, _ = robust_z(pps, sample_pps)
        if abs(z2) > Z_LIMIT:
            flags.append({
                "code": "price_per_swatch",
                "kind": "statistical",
                "title": "Price per swatch is unusual",
                "message": f"Price per swatch is {pps / med2 if med2 else 0:.1f}x the usual for similar {label} "
                           f"(£{pps:.3f} vs median £{med2:.3f}, robust z = {z2:.1f}).",
                "z": round(z2, 2), "median": round(med2, 4), "n": len(similar),
            })
        sample_m = [_fabric_metres(q.result) for q in similar]
        sample_m = [m for m in sample_m if m > 0]
        if metres > 0 and len(sample_m) >= MIN_COMPARABLES:
            z3, med3, _ = robust_z(metres, sample_m)
            if z3 > Z_LIMIT:
                flags.append({
                    "code": "fabric_metres",
                    "kind": "rule",
                    "title": "Fabric quantity far above similar jobs",
                    "message": f"{metres:.1f} m of fabric is {metres / med3 if med3 else 0:.1f}x the median {med3:.1f} m for similar {label}. "
                               "Check the book count and colourways.",
                    "z": round(z3, 2), "median": round(med3, 2), "n": len(sample_m),
                })

    rush = any(ln.id.startswith("rush_") for ln in result.lines)
    if rush and spec.books >= 500:
        flags.append({
            "code": "rush_large",
            "kind": "rule",
            "title": "Rush date with a very large run",
            "message": f"{spec.books} books on a rush date (short by {result.lead_time.shortfall_days if result.lead_time else '?'} working days). "
                       "Check capacity with production before issuing.",
        })
    if result.margin_below_floor:
        flags.append({
            "code": "margin_floor",
            "kind": "rule",
            "title": "Margin below the floor",
            "message": f"Effective margin {result.totals.margin_pct}% is below the floor. An approver should see this before it is issued.",
        })
    cust = [q.total_pence / 100 for q in past if q.customer_name.strip().lower() == spec.customer_name.strip().lower()]
    total = float(result.totals.subtotal_ex_vat)
    if len(cust) >= 2:
        med_c = statistics.median(cust)
        if med_c and total > 3 * med_c:
            flags.append({
                "code": "customer_size",
                "kind": "rule",
                "title": "Much larger than this customer's usual orders",
                "message": f"£{total:,.2f} is {total / med_c:.1f}x this customer's median order of £{med_c:,.2f} ({len(cust)} past quotes).",
            })
    return flags


def review_flag(s: Session, q: Quote, code: str, note: str, user: str, role: str) -> Quote:
    reviews = dict(q.flag_reviews or {})
    reviews[code] = {"status": "checked_ok", "note": note, "user": user, "at": utcnow().isoformat(timespec="seconds")}
    q.flag_reviews = reviews
    audit.log(s, user, role, "flag_checked", "quote", q.number, None, {"flag": code}, note)
    return q


# ------------------------------------------------------- AI-03: rule suggestions

ATTRS = ("binding", "edge_finish", "cover", "eco_build", "book_type", "swatch_band", "customer")
ATTR_LABEL = {
    "binding": "binding", "edge_finish": "edge finish", "cover": "cover", "eco_build": "eco build",
    "book_type": "book type", "swatch_band": "swatch-count band", "customer": "customer",
}


def _quote_level_overrides(s: Session) -> list[dict[str, Any]]:
    """One record per overridden quote: its attributes and the overall price change."""
    by_quote: dict[int, dict[str, Any]] = {}
    for rec in s.scalars(select(OverrideRecord).order_by(OverrideRecord.id)):
        by_quote[rec.quote_id] = {"quote_id": rec.quote_id, "attrs": rec.attrs, "pct": rec.pct_change, "category": rec.reason_category}
    return list(by_quote.values())


def _all_quote_attrs(s: Session) -> dict[int, dict[str, Any]]:
    out = {}
    for q in s.scalars(select(Quote)):
        spec = q.spec
        out[q.id] = {
            "cover": spec.get("cover"), "binding": spec.get("binding"), "eco_build": "yes" if spec.get("eco_build") else "no",
            "edge_finish": spec.get("edge_finish"), "book_type": spec.get("book_type"),
            "swatch_band": swatch_band(q.distinct_swatches), "customer": spec.get("customer_name"),
        }
    return out


def _label_value(rules: Any, attr: str, value: str) -> str:
    if attr in ("binding", "edge_finish", "cover", "book_type"):
        o = rules.option(attr, value)
        return o.label if o else value
    if attr == "eco_build":
        return "eco build" if value == "yes" else "non-eco"
    if attr == "swatch_band":
        return f"{_band_label(value)} swatch"
    return value


def _proposed_rule(attr: str, value: str, median_pct: float, rules: Any) -> dict[str, Any]:
    used = {r.id for r in rules.rules}
    n = 101
    while f"R-{n:03d}" in used:
        n += 1
    rid = f"R-{n:03d}"
    if attr == "swatch_band":
        lo, _, hi = value.partition("-")
        cond: Any = {">=": [{"var": "derived.distinct_swatches"}, int(lo.rstrip("+"))]}
        if hi:
            cond = {"and": [cond, {"<=": [{"var": "derived.distinct_swatches"}, int(hi)]}]}
    elif attr == "customer":
        cond = {"==": [{"var": "spec.customer_name"}, value]}
    elif attr == "eco_build":
        cond = {"==": [{"var": "spec.eco_build"}, value == "yes"]}
    else:
        cond = {"==": [{"var": f"spec.{attr}"}, value]}
    label = _label_value(rules, attr, value)
    if median_pct > 0:
        amount = round(min(max(median_pct / 100, 0.01), 1.0), 2)
        return {
            "id": rid, "name": f"Labour modifier: {label}", "type": "pricing_modifier", "condition": cond,
            "effect": {"action": "add_complexity", "amount": amount},
            "message": f"{label} adds {{amount}} to the complexity factor (suggested from override history)",
            "enabled": True,
        }
    return {
        "id": rid, "name": f"Check price: {label}", "type": "warning", "condition": cond,
        "effect": {"action": "warn"},
        "message": f"Designers usually lower the price by about {abs(median_pct):.0f}% for {label} quotes. Check before issuing.",
        "enabled": True,
    }


def mine_suggestions(
    s: Session, min_n: int = 5, min_share: float = 0.7, min_abs_pct: float = 3.0, min_lift: float = 2.0, min_rate: float = 0.3,
) -> list[dict[str, Any]]:
    """Find spec attributes that explain designer overrides.

    For each attribute value (binding = stitched, customer = X, ...):
    * at least ``min_n`` overridden quotes have it, and at least ``min_share`` of
      them moved the price the same way;
    * quotes with it are overridden at least ``min_rate`` of the time and at least
      ``min_lift`` times as often as quotes without it (so "most overrides are
      increases" does not make every attribute look like a pattern);
    * the median change in that direction is at least ``min_abs_pct``.
    A pattern mostly explained by a stronger one (same quotes) is dropped.
    """
    rules = knowledge.live_rules(s)
    records = _quote_level_overrides(s)
    if not records:
        return []
    all_attrs = _all_quote_attrs(s)
    n_all = len(all_attrs)
    n_over = len(records)
    population: dict[tuple[str, str], int] = defaultdict(int)
    for attrs in all_attrs.values():
        for a in ATTRS:
            if attrs.get(a) is not None:
                population[(a, str(attrs[a]))] += 1
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        for a in ATTRS:
            v = r["attrs"].get(a)
            if v is not None:
                groups[(a, str(v))].append(r)
    candidates: list[dict[str, Any]] = []
    for (attr, value), recs in groups.items():
        if len(recs) < min_n:
            continue
        pcts = [float(r["pct"]) for r in recs]
        ups = [r for r in recs if r["pct"] > 0]
        downs = [r for r in recs if r["pct"] < 0]
        same = ups if len(ups) >= len(downs) else downs
        share = len(same) / len(recs)
        if share < min_share:
            continue
        med = statistics.median(float(r["pct"]) for r in same)
        if abs(med) < min_abs_pct:
            continue
        pop = population.get((attr, value), len(recs))
        rate_in = len(recs) / pop if pop else 0
        rest_pop = n_all - pop
        rate_out = (n_over - len(recs)) / rest_pop if rest_pop else 0
        lift = rate_in / rate_out if rate_out else float("inf")
        if rate_in < min_rate or lift < min_lift:
            continue
        candidates.append({"attr": attr, "value": value, "recs": recs, "same": same, "pcts": pcts, "med": med, "share": share,
                           "rate_in": rate_in, "rate_out": rate_out, "lift": lift, "pop": pop})
    candidates.sort(key=lambda c: (-c["lift"], -len(c["same"])))
    kept: list[dict[str, Any]] = []
    for c in candidates:
        ids = {r["quote_id"] for r in c["same"]}
        if any(len(ids & {r["quote_id"] for r in k["same"]}) >= 0.7 * len(ids) for k in kept):
            continue
        kept.append(c)
    out = []
    for c in kept:
        attr, value, med = c["attr"], c["value"], c["med"]
        label = _label_value(rules, attr, value)
        verb = "increased" if med > 0 else "lowered"
        proposed = _proposed_rule(attr, value, med, rules)
        if med > 0:
            amt = proposed["effect"].get("amount")
            suggestion = f"add {amt} to the complexity factor (labour time) when {ATTR_LABEL[attr]} = {label}"
        else:
            suggestion = f"add a warning on {label} quotes so the designer checks the price before issuing"
        explanation = (
            f"Designers {verb} the price by a median {abs(med):.0f}% on {len(c['same'])} of {len(c['recs'])} overridden {label} quotes. "
            f"{c['rate_in'] * 100:.0f}% of {label} quotes were overridden, against {c['rate_out'] * 100:.0f}% of the rest. "
            f"Suggest: {suggestion}."
        )
        out.append({
            "key": f"{attr}={value}", "attribute": attr, "value": value, "matching": len(c["same"]), "total": len(c["recs"]),
            "median_pct": round(med, 2), "share": round(c["share"], 2), "override_rate": round(c["rate_in"], 3),
            "override_rate_rest": round(c["rate_out"], 3), "quotes_with_attribute": c["pop"],
            "proposed_rule": proposed, "explanation": explanation,
        })
    out.sort(key=lambda d: (-d["matching"], -abs(d["median_pct"])))
    return out


def refresh_suggestions(s: Session, explain: Any = None) -> list[RuleSuggestion]:
    """Store mined suggestions. ``explain`` may reword the text (LLM); numbers are never changed."""
    mined = mine_suggestions(s)
    existing = {r.key: r for r in s.scalars(select(RuleSuggestion))}
    for m in mined:
        row = existing.get(m["key"])
        text, by = m["explanation"], "template"
        if explain is not None:
            try:
                worded = explain(m)
                if worded:
                    text, by = worded, "llm"
            except Exception:  # noqa: S110 - the template text stays if the LLM fails
                pass
        if row is None:
            row = RuleSuggestion(key=m["key"], attribute=m["attribute"], value=m["value"], matching=m["matching"], total=m["total"],
                                 median_pct=m["median_pct"], proposed_rule=m["proposed_rule"], explanation=text, explanation_by=by)
            s.add(row)
        elif row.status == "open":
            row.matching, row.total, row.median_pct = m["matching"], m["total"], m["median_pct"]
            row.proposed_rule, row.explanation, row.explanation_by = m["proposed_rule"], text, by
    s.flush()
    return list(s.scalars(select(RuleSuggestion).order_by(RuleSuggestion.status, RuleSuggestion.matching.desc())))


def dismiss_suggestion(s: Session, sid: int, user: str, role: str, note: str = "") -> RuleSuggestion:
    row = s.get(RuleSuggestion, sid)
    if row is None:
        raise knowledge.KnowledgeError("suggestion not found")
    if role != "admin":
        raise knowledge.PermissionDenied("only a rules admin can dismiss a suggestion")
    row.status = "dismissed"
    audit.log(s, user, role, "suggestion_dismissed", "rule_suggestion", row.key, None, None, note)
    return row


def suggestion_to_draft(s: Session, sid: int, user: str, role: str) -> Any:
    row = s.get(RuleSuggestion, sid)
    if row is None:
        raise knowledge.KnowledgeError("suggestion not found")
    live = knowledge.live_row(s, "rules")
    payload = {k: v for k, v in live.payload.items() if k != "version"}
    rule = dict(row.proposed_rule)
    rules_list = list(payload["rules"])
    used = {r["id"] for r in rules_list}
    n = 101
    while rule["id"] in used:
        rule["id"] = f"R-{n:03d}"
        n += 1
    rules_list.append(rule)
    payload["rules"] = rules_list
    draft = knowledge.create_draft(s, "rules", user, role, payload, note=f"From override suggestion: {row.explanation}")
    row.status = "drafted"
    audit.log(s, user, role, "suggestion_drafted", "rule_suggestion", row.key, None, {"draft_version": draft.version})
    return draft


# ------------------------------------------------------------ AI-04: similar


def _features(spec: dict[str, Any], distinct: int) -> dict[str, float]:
    return {
        "books": math.log10(max(1, int(spec.get("books", 1)))) / 4,
        "swatches": min(distinct, 120) / 120,
        "eco": 1.0 if spec.get("eco_build") else 0.0,
        **{f"bt_{spec.get('book_type')}": 1.0, f"sz_{spec.get('book_size')}": 0.6, f"bd_{spec.get('binding')}": 0.5,
           f"ed_{spec.get('edge_finish')}": 0.5, f"cv_{spec.get('cover')}": 0.4},
    }


def similar_quotes(s: Session, spec: QuoteSpec, distinct: int, exclude_id: int | None = None, k: int = 3) -> list[dict[str, Any]]:
    target = _features(spec.model_dump(mode="json"), distinct)
    scored = []
    for q in s.scalars(select(Quote).where(Quote.ok.is_(True))):
        if q.id == exclude_id:
            continue
        f = _features(q.spec, q.distinct_swatches)
        keys = set(target) | set(f)
        dist = math.sqrt(sum((target.get(x, 0.0) - f.get(x, 0.0)) ** 2 for x in keys))
        scored.append((dist, q))
    scored.sort(key=lambda t: (t[0], t[1].id))
    out = []
    for dist, q in scored[:k]:
        out.append({
            "id": q.id, "number": q.number, "customer": q.customer_name, "status": q.status,
            "outcome": "won" if q.status == "accepted" else "lost" if q.status == "lost" else q.status,
            "books": q.books, "distinct_swatches": q.distinct_swatches, "book_type": q.book_type,
            "price_per_book": f"{q.price_per_book_pence / 100:.2f}", "total": f"{q.total_pence / 100:.2f}",
            "similarity": round(1 / (1 + dist), 3), "synthetic": q.synthetic, "date": q.as_of.isoformat(),
        })
    return out
