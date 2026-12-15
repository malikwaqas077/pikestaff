"""Synthetic capacity study. One dedicated operator per station per shift."""

from math import ceil
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Quote

STATIONS = ("Cutting", "Edge finishing", "Binding")
Job = tuple[str, list[int], int]
Plan = list[dict[str, Any]]


def jobs(s: Session, rush: bool) -> list[Job]:
    # Saved line quantities are hours computed from the versioned stage rates.
    pool = []
    for q in s.scalars(select(Quote).where(Quote.synthetic.is_(True))):
        hours = {line["id"]: float(line["quantity"]) for line in q.result["lines"] if line.get("unit") == "h"}
        durations = [
            ceil(60 * max((v for k, v in hours.items() if k.startswith(("labour_" + stage, "machine_" + stage))), default=0))
            for stage in ("cutting", "edging_", "assembly")
        ]
        if min(durations) > 0:
            pool.append((sum(durations), q.number, durations))
    pool.sort()
    if len(pool) < 13:
        raise ValueError("Seed thirteen or more jobs with all three stages.")
    # Tight delivery windows demonstrate the cost of inserting an urgent job.
    deadlines = [68, 110, 160, 225, 290, 375, 435, 465, 575, 640]
    result = [(n, d, due) for (_, n, d), due in zip(pool[3:13], deadlines, strict=True)]
    if rush:
        due, n, d = pool[0]
        result.insert(0, (n, d, due))
    return result


def row(job: Job, step: int, start: int) -> dict[str, Any]:
    return dict(number=job[0], machine=STATIONS[step], start=start, end=start + job[1][step], due=job[2])


def fallback(batch: list[Job]) -> Plan:
    free = [0] * 3
    plan = []
    for job in sorted(batch, key=lambda j: j[2]):
        end = 0
        for i, d in enumerate(job[1]):
            start = max(end, free[i])
            if start < 480 < start + d:
                start = 480
            end = free[i] = start + d
            if end > 960:
                raise ValueError("No room in the two shifts.")
            plan.append(row(job, i, start))
    return plan


def solve(batch: list[Job]) -> tuple[str, Plan]:
    try:
        from ortools.sat.python import cp_model
    except ImportError:
        return "Offline fallback · earliest deadline first", fallback(batch)
    model = cp_model.CpModel()
    lanes: list[list[Any]] = [[] for _ in STATIONS]
    starts = []
    finishes = []
    late = []
    for job in batch:
        end = 0
        for i, d in enumerate(job[1]):
            name = job[0] + str(i)
            start = model.new_int_var(0, 960 - d, name)
            model.add(start >= end)
            end = start + d
            second = model.new_bool_var("second" + name)
            model.add(start >= 480).only_enforce_if(second)
            model.add(end <= 480).only_enforce_if(second.Not())
            lanes[i].append(model.new_interval_var(start, d, end, name))
            starts.append((job, i, start))
        flag = model.new_bool_var("late" + job[0])
        model.add(end <= job[2]).only_enforce_if(flag.Not())
        late.append(flag)
        finishes.append(end)
    for lane in lanes:
        model.add_no_overlap(lane)
    model.minimize((960 * len(batch) + 1) * sum(late) + sum(finishes))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 2
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 4856
    status = solver.solve(model)
    if status not in (cp_model.FEASIBLE, cp_model.OPTIMAL):
        return "CP-SAT found no plan · earliest deadline fallback", fallback(batch)
    return "OR-Tools CP-SAT · " + solver.status_name(status), [row(j, i, solver.value(t)) for j, i, t in starts]
