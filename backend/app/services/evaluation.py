"""Fixed synthetic rule extraction benchmark. Replay fixtures are separate from the answer key."""

import argparse
import json
import math
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import AuditEvent
from . import audit, capture
from .llm import LLMClient, LLMUnavailable, ReplayLLM

ROOT = Path(__file__).resolve().parents[2] / "eval" / "extraction"


class Score(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    model: str
    provider: str
    prompt: str
    settings: dict[str, Any]
    precision: float = Field(ge=0, le=1)
    recall: float = Field(ge=0, le=1)
    correct: int
    proposed: int
    expected: int
    failures: list[str]


def same(a: Any, b: Any) -> bool:
    if type(a) in (float, int) and type(b) in (float, int):
        return math.isclose(a, b, abs_tol=0.001)
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b, strict=True))
    return type(a) is type(b) and a == b


class Fixture:
    name = "replay · synthetic extraction"

    def __init__(self, items: list[Any]):
        self.items = items

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        return {"items": self.items}

    def complete_text(self, system: str, user: str, max_tokens: int = 400) -> str:
        return ""


def evaluate(s: Session, llm: LLMClient | None, weak: bool = False, user: str = "alex.admin") -> Score:
    answers = json.loads((ROOT / "replay.json").read_text())
    if weak:
        answers = answers["weak"]
    replay = not llm or isinstance(llm, ReplayLLM)
    provider = "replay" if replay else getattr(llm, "provider", "cloud")
    name = Fixture.name if replay else getattr(llm, "name", "unknown")
    prompt = "extract-short-v1" if weak else capture.PROMPT
    total = found = correct = 0
    failures = []
    for path in sorted(ROOT.glob("*.txt")):
        expected = json.loads(path.with_suffix(".json").read_text())
        total += len(expected)
        client = Fixture(answers[path.stem]) if replay else llm
        try:
            _, items = capture.propose(s, path.read_text().strip(), client, weak=weak)
        except (LLMUnavailable, ValueError) as exc:
            failures.append(path.stem + " · " + str(exc))
            continue
        found += len(items)
        wrong = False
        for item in items:
            rule = item["rule"]
            ix = next((i for i, r in enumerate(expected) if not item.get("error") and all(same(rule.get(k), r[k]) for k in ("condition", "effect"))), None)
            if ix is None:
                wrong = True
            else:
                correct += 1
                expected.pop(ix)
        if wrong or expected:
            failures.append(path.stem)
        audit.log(
            s,
            user,
            "admin",
            "extraction_case",
            "eval",
            path.stem,
            after={"model": name, "provider": provider, "prompt": prompt, "settings": {"mode": "json"}, "count": len(items)},
        )
    if not total:
        raise ValueError("Extraction fixtures missing")
    score = Score(
        model=name,
        provider=provider,
        prompt=prompt,
        settings={"cases": len(answers) if weak else len(answers) - 1, "tolerance": 0.001},
        precision=correct / max(1, found),
        recall=correct / total,
        correct=correct,
        expected=total,
        proposed=found,
        failures=failures,
    )
    audit.log(s, user, "admin", "extraction_eval", "eval", prompt, after=score.model_dump())
    return score


def latest(s: Session) -> list[Score]:
    rows: dict[tuple[str, str, str], Score] = {}
    for event in s.scalars(select(AuditEvent).where(AuditEvent.action == "extraction_eval").order_by(AuditEvent.id.desc())):
        v = Score.model_validate(event.after)
        rows.setdefault((v.provider, v.model, v.prompt), v)
    return list(rows.values())


if __name__ == "__main__":
    from ..config import Settings
    from ..db import Database
    from . import knowledge

    parser = argparse.ArgumentParser()
    parser.add_argument("--weak", action="store_true")
    parser.add_argument("--database", default=None)
    args = parser.parse_args()
    db = Database(args.database or Settings.from_env().db_url)
    db.create_all()
    with db.session() as session:
        knowledge.ensure_seeded(session)
        print(evaluate(session, None, args.weak, "cli").model_dump_json(indent=2))
