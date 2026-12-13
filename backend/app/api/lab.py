"""Interview extensions. All writes use the existing audited services."""

from datetime import date
from decimal import Decimal
from typing import Any, Literal

import yaml
from fastapi import APIRouter, Request
from pydantic import BaseModel

from ..engine.models import Rule
from ..seedload import example_spec
from ..services import audit, conflicts, knowledge, learning, patterns, quotes, review
from .routes import ActorDep, SessionDep, guard
from .workflows import admin

router = APIRouter(prefix="/api/lab")


@router.post("/broken")
def broken(s: SessionDep, actor: ActorDep) -> Any:
    rates = knowledge.live_rates(s).model_copy(deep=True)
    rates.rate("worker_rate").value = Decimal("100")
    spec = example_spec()
    result = quotes.run_price(spec, knowledge.live_rules(s), rates, date.today())
    if not result.totals:
        raise ValueError("Example blocked by current rules")
    check = learning.check(spec, result.as_of, result.totals.subtotal_ex_vat, rates)
    out = {"check": check.model_dump(), "price": str(result.totals.subtotal_ex_vat)}
    learning.record(s, actor.user, actor.role, "ml_simulation", out)
    return out


@router.get("/tree/{target}")
def tree(target: Literal["cost", "labour"], s: SessionDep, actor: ActorDep) -> Any:
    admin(actor)
    data = [x.model_dump() for x in learning.leaves(target)]
    learning.record(s, actor.user, actor.role, "tree_analysis", {"target": target, "leaves": data})
    return {"model": learning.model()["version"], "leaves": data}


@router.post("/tree/{target}/{key}")
def propose_leaf(target: Literal["cost", "labour"], key: str, s: SessionDep, actor: ActorDep) -> Any:
    admin(actor)
    leaf = next((x for x in learning.leaves(target) if x.key == key), None)
    if not leaf or not leaf.eligible:
        raise ValueError("At least ten jobs are required.")
    rule = review.candidate(
        s, leaf.condition, {"action": "warn"}, "Check " + ("labour allowance" if target == "labour" else "unit cost") + " against past jobs"
    )
    rule.message = leaf.sentence
    learning.record(s, actor.user, actor.role, "leaf_proposed", leaf.model_dump())
    return guard(review.draft, s, actor.user, actor.role, rule, leaf.sentence + " · " + learning.model()["version"])


class Decision(BaseModel):
    answer: Literal["yes", "correct", "no"]
    note: str = ""


def sample(s: SessionDep, amount: int = 15) -> Any:
    return review.candidate(
        s, {"==": [{"var": "spec.edge_finish"}, "pinked"]}, {"action": "add_complexity", "amount": amount / 100}, "Extra time for pinked edges"
    )


@router.get("/review")
def staff_review(s: SessionDep, actor: ActorDep, amount: int = 15) -> Any:
    if not 1 <= amount <= 100:
        raise ValueError("Use a percentage from 1 to 100")
    r = sample(s, amount)
    return {
        "sentence": review.sentence(r),
        "example": review.example(s, review.payload(s, r)),
        "technical": yaml.safe_dump(r.model_dump(mode="json", exclude_none=True)) if actor.role == "admin" else None,
    }


@router.post("/review")
def decide(req: Decision, s: SessionDep, actor: ActorDep, amount: int = 15) -> Any:
    import re

    if not 1 <= amount <= 100:
        raise ValueError("Invalid percentage")
    if req.answer == "correct" and not req.note.strip():
        raise ValueError("Explain what needs changing.")
    event = audit.log(s, actor.user, actor.role, "specialist_review", "rule", "pinked", after={"answer": req.answer, "amount": amount}, note=req.note)
    if req.answer == "correct":
        match = re.search(r"(?<![.\d-])(100|[1-9]\d?)\s*%", req.note)
        if match:
            return {"amount": int(match[1]), "message": "Check the revised percentage before accepting."}
        return {"message": "Correction recorded for Alex in Audit."}
    if req.answer == "yes" and actor.role == "admin":
        return guard(review.draft, s, actor.user, actor.role, sample(s, amount), f"Synthetic sampling note · specialist review {event.id} · {req.note}")
    return {"message": "Staff decision recorded in Audit. No live change."}


@router.get("/sentences/{version}")
def sentences(version: int, request: Request, s: SessionDep, actor: ActorDep) -> Any:
    row = guard(knowledge.get_row, s, "rules", version)
    base = knowledge.rules_at(s, row.based_on or version)
    rules = knowledge.rules_at(s, version)
    changed = [r for r in rules.rules if r not in base.rules]
    items = []
    for r, v in conflicts.checks(rules, base):
        items.append(
            {
                "id": r.id,
                "sentence": review.sentence(r),
                "matched": next((review.sentence(other) for other in rules.rules if other.id == v.match), None),
                "technical": yaml.safe_dump(r.model_dump(mode="json", exclude_none=True)) if actor.role == "admin" else None,
                "deterministic": v.model_dump(),
                "retrieval": conflicts.retrieve(s, actor, r, base.rules, request.app.state.llm),
            }
        )
    return {"items": items, "example": review.example(s, row.payload) if changed else None}


@router.get("/patterns")
def patterns_list(s: SessionDep, actor: ActorDep) -> Any:
    admin(actor)
    return patterns.suggestions(s)


@router.post("/patterns/{key}/{action}")
def pattern_action(key: str, action: Literal["draft", "dismiss"], s: SessionDep, actor: ActorDep, req: dict[str, str]) -> Any:
    admin(actor)
    item = next((p for p in patterns.suggestions(s) if p["key"] == key), None)
    if not item:
        raise ValueError("Suggestion no longer available")
    note = req.get("note", "").strip()
    if action == "dismiss" and not note:
        raise ValueError("Give a reason for dismissal")
    result = {}
    if action == "draft":
        result = guard(
            review.draft, s, actor.user, actor.role, Rule.model_validate(item["rule"]), item["evidence"] + " " + ", ".join(q["number"] for q in item["quotes"])
        )
    audit.log(
        s,
        actor.user,
        actor.role,
        "pattern_dismissed" if action == "dismiss" else "pattern_drafted",
        "pattern",
        key,
        after={**result, "evidence": item["quotes"]},
        note=note,
    )
    return result


@router.get("/compare/{case}")
def compare_demo(case: Literal["duplicate", "conflict", "new"], request: Request, s: SessionDep, actor: ActorDep) -> Any:
    admin(actor)
    rule = comparison_candidate(s, case)
    base = knowledge.live_rules(s)
    rules = knowledge.validate_payload(s, "rules", review.payload(s, rule), base.version + 1)
    assert isinstance(rules, type(base))
    verdict = conflicts.checks(rules, base)[0][1]
    return {
        "candidate": review.sentence(rule),
        "deterministic": verdict.model_dump(),
        "retrieval": conflicts.retrieve(s, actor, rule, base.rules, request.app.state.llm),
    }


def comparison_candidate(s: SessionDep, case: str) -> Rule:
    return (
        sample(s, 15)
        if case == "new"
        else review.candidate(
            s,
            {"==": [{"var": "spec.edge_finish"}, "bound_edge"]},
            {"action": "add_complexity", "amount": 0.1 if case == "duplicate" else 0.2},
            "Bound edge finish",
        )
    )


@router.post("/compare/{case}")
def comparison_draft(case: Literal["conflict", "new"], s: SessionDep, actor: ActorDep) -> Any:
    admin(actor)
    return guard(review.draft, s, actor.user, actor.role, comparison_candidate(s, case), "Synthetic comparison exercise · " + case)


@router.post("/resolve/{version}/{winner}")
def resolve(version: int, winner: Literal["existing", "draft"], s: SessionDep, actor: ActorDep) -> Any:
    admin(actor)
    row = guard(knowledge.get_row, s, "rules", version)
    rules = knowledge.rules_at(s, version)
    pairs = conflicts.checks(rules, knowledge.live_rules(s))
    remove = {v.match if winner == "draft" else r.id for r, v in pairs if v.label == "conflicts_with"}
    if not remove:
        raise ValueError("No conflict to resolve")
    body = rules.model_dump(mode="json", exclude_none=True)
    body["rules"] = [x for x in body["rules"] if x["id"] not in remove]
    guard(knowledge.update_draft, s, "rules", version, actor.user, actor.role, body, row.note + f" · Kept {winner} rule")
    return {"message": "Conflict resolved. Check the updated impact."}


@router.get("/eval")
def scores(s: SessionDep, actor: ActorDep) -> Any:
    from ..services.evaluation import latest

    admin(actor)
    return latest(s)


@router.post("/eval/{mode}")
def evaluate_cases(mode: Literal["standard", "weak"], s: SessionDep, actor: ActorDep, request: Request) -> Any:
    from ..services.evaluation import evaluate

    admin(actor)
    return evaluate(s, request.app.state.llm, mode == "weak", actor.user)


@router.get("/provider")
def provider(request: Request, actor: ActorDep) -> Any:
    admin(actor)
    state = request.app.state
    return {"selected": state.selected, "model": getattr(state.llm, "name", "replay"), "notice": state.notice}


@router.post("/provider/{mode}/{operation}")
def switch_provider(mode: Literal["replay", "local", "cloud"], operation: Literal["test", "save"], request: Request, s: SessionDep, actor: ActorDep) -> Any:
    from ..services.providers import probe

    admin(actor)
    client, notice, ms = probe(mode)
    out = {
        "selected": mode,
        "provider": getattr(client, "provider", "cloud"),
        "model": client.name,
        "notice": notice,
        "elapsed_ms": ms,
        "prompt": "probe-v1",
        "settings": {"mode": "json"},
    }
    audit.log(s, actor.user, actor.role, "provider_selected" if operation == "save" else "provider_tested", "settings", "text", after=out)
    if operation == "save":
        state = request.app.state
        state.llm = client
        state.chat_llm = None
        state.selected = mode
        state.notice = notice
    return out


@router.get("/schedule")
def schedule(s: SessionDep, actor: ActorDep, rush: bool = False) -> Any:
    from ..services.schedule import jobs, solve

    batch = jobs(s, rush)
    engine, plan = solve(batch)
    return {"engine": engine, "plan": plan, "rush": batch[0][0] if rush else None}
