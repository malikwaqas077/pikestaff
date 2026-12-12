"""Compare recorded usage with the immutable estimates on accepted jobs."""

from collections import defaultdict
from datetime import date
from decimal import Decimal
from statistics import median
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import JobActual, Quote
from . import knowledge


class Actual(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    labour_min: float = Field(ge=0, le=1e8)
    machine_min: float = Field(ge=0, le=1e8)
    fabric_m: float = Field(ge=0, le=1e8)
    waste_pct: float = Field(ge=0, le=100)
    finish_date: date


def estimates(q: Quote, waste: float) -> dict[str, float]:
    d = q.result["derived"]
    return {
        "labour_min": float(d["worker_minutes"]),
        "machine_min": round(sum(float(x["quantity"]) * 60 for x in q.result["lines"] if x["category"] == "machine" and x["unit"] == "h"), 2),
        "fabric_m": round(sum(float(n) for n in d.get("fabric_metres", {}).values()), 2),
        "waste_pct": waste,
    }


def seed(s: Session) -> None:
    # Only populate synthetic history. Never overwrite a staff correction.
    if s.scalar(select(JobActual.quote_id).limit(1)) is not None:
        return
    for q in s.scalars(select(Quote).where(Quote.synthetic.is_(True), Quote.status == "accepted", Quote.ok.is_(True))):
        values: dict[str, Any] = estimates(q, float(knowledge.rates_at(s, q.rates_version).rate("fabric_wastage").value))
        if q.spec["edge_finish"] in ("bound_edge", "pinked"):
            values["labour_min"] = round(values["labour_min"] * 1.15, 2)
        values["finish_date"] = min(date.today(), date.fromisoformat(q.spec["date_required"])).isoformat()
        s.add(JobActual(quote_id=q.id, values_json=values))


def pattern(deltas: list[float]) -> float | None:
    if len(deltas) < 5:
        return None
    for sign in (1, -1):
        same = [v for v in deltas if sign * v > 0]
        if len(same) >= 0.7 * len(deltas) and abs(median(same)) >= 3:
            return round(median(same), 2)
    return None


def report(s: Session) -> list[dict[str, Any]]:
    rates = knowledge.live_rates(s)
    stages = {x.key: x for x in rates.stages}
    groups: dict[tuple[str, str, str], list[float]] = defaultdict(list)
    adjustments: dict[tuple[str, str, str], list[float]] = defaultdict(list)
    rows = s.execute(select(Quote, JobActual).join(JobActual).where(Quote.status == "accepted", Quote.ok.is_(True)))
    for q, job in rows:
        old = knowledge.rates_at(s, q.rates_version)
        for metric, estimate in estimates(q, float(old.rate("fabric_wastage").value)).items():
            if not estimate:
                continue
            diff = job.values_json[metric] - estimate
            for attr in ("edge_finish", "binding", "cover"):
                key = (attr, q.spec[attr], metric)
                groups[key].append(100 * diff / estimate)
                if attr == "edge_finish" and metric in ("labour_min", "machine_min") and old.version == rates.version:
                    units = float(q.result["derived"]["total_swatches"])
                    if metric == "labour_min":
                        units *= float(q.result["complexity_factor"])
                    if units:
                        adjustments[key].append(diff / units)
    out = []
    for key, deltas in groups.items():
        pct = pattern(deltas)
        if pct is None:
            continue
        attr, value, metric = key
        row: dict[str, Any] = {"attribute": attr, "value": value, "metric": metric, "n": len(deltas), "pct": pct}
        stage = stages.get("edging_" + value.removesuffix("_edge"))
        if stage and len(adjustments[key]) == len(deltas):
            field = "worker_min" if metric == "labour_min" else "machine_min"
            current = getattr(stage, field)
            proposed = current + Decimal(str(median(adjustments[key]))).quantize(Decimal(".001"))
            if proposed > 0 and proposed != current:
                row.update(stage=stage.key, field=field, current=str(current), proposed=str(proposed), version=rates.version)
        out.append(row)
    return sorted(out, key=lambda x: ("stage" not in x, -x["n"]))


def draft(s: Session, selection: dict[str, Any], user: str, role: str) -> int:
    if selection not in report(s) or "stage" not in selection:
        raise ValueError("This suggestion changed. Refresh Insights.")
    payload = knowledge.live_rates(s).model_dump(mode="json", exclude_none=True)
    for stage in payload["stages"]:
        if stage["key"] == selection["stage"]:
            stage[selection["field"]] = selection["proposed"]
    return knowledge.create_draft(
        s, "rates", user, role, payload, f"Actuals from {selection['n']} {selection['value']} jobs, {selection['pct']}% variance"
    ).version
