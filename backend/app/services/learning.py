"""Read-only inference over a versioned, offline training snapshot."""

import json
from datetime import date
from functools import lru_cache
from statistics import mean
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..engine.models import QuoteSpec, RateSet
from ..seedload import SEED_DIR


def features(spec: QuoteSpec, day: date) -> dict[str, float]:
    x = {
        "spec.books": float(spec.books),
        "derived.distinct_swatches": float(sum(len(f.colourways) for f in spec.fabrics)),
        "derived.calendar_days_available": float((spec.date_required - day).days),
        "derived.max_gsm": float(max(f.weight_gsm for f in spec.fabrics)),
    }
    for field in ("edge_finish", "book_size", "book_type", "swatch_size", "binding", "cover"):
        x["spec." + field + "=" + getattr(spec, field)] = 1.0
    x["derived.main_material=" + (spec.fabrics[0].name.split() or ["unknown"])[-1]] = 1.0
    return x


@lru_cache
def model() -> dict[str, Any]:
    return json.loads((SEED_DIR / "learned.json").read_text())


def infer(tree: Any, x: dict[str, float]) -> float:
    while isinstance(tree, list):
        key, t, left, r = tree
        tree = left if x.get(key, 0) <= t else r
    return float(tree)


class Check(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    version: str
    typical: float = Field(gt=0)
    low: float
    high: float
    novelty_score: float = Field(ge=0, le=1)
    novel: bool
    pct: float
    threshold: float
    unusual: bool


def estimate(spec: QuoteSpec, day: date) -> tuple[float, float, float, float, bool]:
    m = model()
    x = features(spec, day)
    paths = mean(infer(t, x) for t in m["iso"])
    score = 2 ** (-paths / m["normal"])
    values = sorted(infer(t, x) for t in m["forest"])
    return round(mean(values), 2), values[4], values[-5], score, score > m["cutoff"] or spec.books > m["max_books"]


def check(spec: QuoteSpec, day: date, total: Any, rates: RateSet, prior: tuple[float, float, float, float, bool] | None = None) -> Check:
    typical, lo, hi, score, novel = prior or estimate(spec, day)
    threshold = next((float(r.value) for r in rates.rates if r.key == "ml_delta_pct"), 30.0)
    pct = 100 * (float(total) / typical - 1)
    return Check(
        version=model()["version"],
        typical=typical,
        low=lo,
        high=hi,
        novelty_score=score,
        novel=novel,
        pct=round(pct, 2),
        threshold=threshold,
        unusual=abs(pct) > threshold,
    )


def record(s: Any, user: str, role: str, action: str, output: Any) -> None:
    from . import audit

    audit.log(
        s,
        user,
        role,
        action,
        "model",
        model()["version"],
        after={
            "provider": "offline",
            "model": model()["version"],
            "prompt": "none",
            "settings": {"seed": model()["seed"], "jobs": model()["n"], "depth": 3, "forest": 41, "isolation": 48},
            "output": output,
        },
    )


class Leaf(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    key: str
    count: int = Field(gt=0)
    value: float
    condition: dict[str, Any]
    sentence: str
    eligible: bool


def leaves(target: str) -> list[Leaf]:
    from .review import words

    out: list[Leaf] = []

    def walk(node: Any, path: str, conditions: list[Any]) -> None:
        if len(node) == 2:
            count, value = node
            cond = conditions[0] if len(conditions) == 1 else {"and": conditions}
            result = f"labour runs {value:g}% over the estimate" if target == "labour" else f"mean cost per book is £{value:.2f}"
            out.append(Leaf(key=path, count=count, value=value, condition=cond, sentence=f"When {words(cond)}, {result} ({count} jobs).", eligible=count >= 10))
            return
        key, threshold, left, right = node
        field, sep, category = key.partition("=")
        for bit, child in enumerate([left, right]):
            op = ("!=", "==")[bit] if sep else ("<=", ">")[bit]
            walk(child, path + str(bit), [*conditions, {op: [{"var": field}, category if sep else threshold]}])

    walk(model()[target], "", [])
    return out
