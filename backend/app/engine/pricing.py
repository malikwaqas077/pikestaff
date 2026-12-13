"""The pricing engine: a pure function from (spec, rule set, rate set) to a quote.

No database, network or UI calls happen in here, so the same inputs always give the
same output and the whole engine can be unit-tested without a server (PRC-01).

Calculation order (see the build spec):

1. Check the spec's options against the live option lists.
2. Derive quantities (swatches, page fit, volumes, pages, weight, working days).
3. Run limit rules, split into volumes, then run the main rules (constraints,
   warnings, eco flags, complexity, volume breaks, extra lines). Stop if any block.
4. Materials, then labour and machine by production stage, then setup.
5. Lead time from production time; run schedule rules (rush surcharge).
6. Base cost = sum of the above. Apply margin. Add shipping. Add VAT.

Money is Decimal throughout. Each line total is rounded to the penny with
ROUND_HALF_UP; every total is the exact sum of rounded lines, so a quote's total
always equals the sum of its lines (PRC-11).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from . import jsonlogic
from .models import (
    LeadTime,
    Override,
    QuoteLine,
    QuoteResult,
    QuoteSpec,
    RateSet,
    Rule,
    RuleFiring,
    RuleSet,
    Severity,
    Source,
    Totals,
)

PENNY = Decimal("0.01")
ZERO = Decimal(0)
HUNDRED = Decimal(100)
SIXTY = Decimal(60)

OPTION_FIELDS = (
    "book_type",
    "book_size",
    "swatch_size",
    "edge_finish",
    "cover",
    "binding",
    "cover_graphics",
    "shipping",
)

# Variables only known once production time has been estimated.
SCHEDULE_VARS = {"derived.lead_time_days", "derived.shortfall_days", "derived.production_days"}


def money(value: Decimal) -> Decimal:
    return value.quantize(PENNY, rounding=ROUND_HALF_UP)


def qty(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def unit_cost(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def working_days_between(start: date, end: date) -> int:
    """Working days (Mon to Fri) after ``start`` up to and including ``end``."""
    if end <= start:
        return (end - start).days  # zero or negative: date is today or in the past
    days = 0
    d = start
    while d < end:
        d += timedelta(days=1)
        if d.weekday() < 5:
            days += 1
    return days


def rule_phase(rule: Rule) -> str:
    if rule.effect.action == "set_limit":
        return "limits"
    if rule.effect.action == "rush_surcharge":
        return "schedule"
    if jsonlogic.referenced_vars(rule.condition) & SCHEDULE_VARS:
        return "schedule"
    return "main"


_TEMPLATE = re.compile(r"\{([a-zA-Z0-9_.]+)\}")


def _fmt_value(v: Any) -> str:
    if isinstance(v, Decimal):
        if v == v.to_integral_value():
            return str(int(v))
        return f"{v.normalize():f}"
    if isinstance(v, bool):
        return "yes" if v else "no"
    return str(v)


def render_message(template: str, ctx: dict[str, Any], extra: dict[str, Any] | None = None) -> str:
    def repl(m: re.Match[str]) -> str:
        name = m.group(1)
        if extra and name in extra:
            return _fmt_value(extra[name])
        for scope in ("", "derived.", "spec.", "rates.", "limits.", "option."):
            v = jsonlogic.lookup(ctx, scope + name, None) if scope else jsonlogic.lookup(ctx, name, None)
            if v is not None and not isinstance(v, dict):
                return _fmt_value(v)
        return m.group(0)

    return _TEMPLATE.sub(repl, template)


@dataclass
class _Run:
    spec: QuoteSpec
    rules: RuleSet
    rates: RateSet
    as_of: date
    ctx: dict[str, Any] = field(default_factory=dict)
    firings: list[RuleFiring] = field(default_factory=list)
    disallowed: dict[str, list[str]] = field(default_factory=dict)
    lines: list[QuoteLine] = field(default_factory=list)
    complexity_parts: list[tuple[Rule, Decimal]] = field(default_factory=list)
    labour_multiplier: Decimal = Decimal(1)
    multiplier_rule: Rule | None = None
    pending_lines: list[Rule] = field(default_factory=list)
    rush_rules: list[Rule] = field(default_factory=list)

    # ------------------------------------------------------------------ helpers
    def rate(self, key: str) -> Decimal:
        return self.rates.value(key)

    def rate_src(self, key: str, detail: str = "") -> Source:
        r = self.rates.rate(key)
        return Source(kind="rate", id=key, version=r.version, detail=detail or r.label)

    def fire(self, rule: Rule, severity: Severity, extra: dict[str, Any] | None = None, message: str | None = None) -> None:
        text = render_message(message or rule.message, self.ctx, extra)
        self.firings.append(RuleFiring(rule_id=rule.id, version=rule.version, name=rule.name, severity=severity, message=text))

    def block(self, rule_id: str, name: str, message: str) -> None:
        self.firings.append(RuleFiring(rule_id=rule_id, version=0, name=name, severity="block", message=message))

    def add_line(self, **kw: Any) -> QuoteLine:
        line = QuoteLine(**kw)
        self.lines.append(line)
        return line

    def eval(self, logic: Any) -> Any:
        return jsonlogic.evaluate(logic, self.ctx)

    def holds(self, rule: Rule) -> bool:
        return rule.enabled and jsonlogic.truthy(rule.condition, self.ctx)

    @property
    def is_blocked(self) -> bool:
        return any(f.severity == "block" for f in self.firings)


# --------------------------------------------------------------------------- steps


def _check_options(run: _Run) -> None:
    spec = run.spec
    for f in OPTION_FIELDS:
        value = getattr(spec, f)
        if run.rules.option(f, value) is None:
            run.block("SPEC", "Option check", f"'{value}' is not a {f.replace('_', ' ')} option in rule set v{run.rules.version}.")
    if spec.book_size == "custom" and (spec.custom_width_mm is None or spec.custom_height_mm is None):
        run.block("SPEC", "Option check", "A custom book size needs a width and a height in mm.")
    for i, fab in enumerate(spec.fabrics, start=1):
        if run.rules.options.get("usage") and run.rules.option("usage", fab.usage) is None:
            run.block("SPEC", "Option check", f"Fabric line {i}: '{fab.usage}' is not a fabric usage option.")
        if fab.supply == "pike" and fab.price_per_metre is None:
            run.block("SPEC", "Option check", f"Fabric line {i} ({fab.name}) is Pike-sourced, so it needs a price per metre.")


def _base_context(run: _Run) -> None:
    spec, rules = run.spec, run.rules
    spec_flat = spec.model_dump(mode="python", exclude={"fabrics"})
    options: dict[str, Any] = {}
    for f in OPTION_FIELDS:
        o = rules.option(f, getattr(spec, f))
        options[f] = dict(o.attrs) if o else {}

    if spec.book_size == "custom":
        page_w = Decimal(spec.custom_width_mm or 0)
        page_h = Decimal(spec.custom_height_mm or 0)
    else:
        page_w = Decimal(str(options["book_size"].get("w", 0)))
        page_h = Decimal(str(options["book_size"].get("h", 0)))
    sw = Decimal(str(options["swatch_size"].get("w", 0)))
    sh = Decimal(str(options["swatch_size"].get("h", 0)))
    margin = run.rate("page_margin_mm")
    gap = run.rate("swatch_gap_mm")

    def fit(space: Decimal, size: Decimal) -> int:
        if size <= 0:
            return 0
        usable = space - 2 * margin
        if usable < size:
            return 0
        return int((usable + gap) // (size + gap))

    # allow the swatch to sit either way round on the page
    upright = fit(page_w, sw) * fit(page_h, sh)
    turned = fit(page_w, sh) * fit(page_h, sw)
    max_per_page = max(upright, turned)

    distinct = sum(len(f.colourways) for f in spec.fabrics)
    weights = [f.weight_gsm for f in spec.fabrics]
    available = working_days_between(run.as_of, spec.date_required)

    run.ctx = {
        "spec": spec_flat,
        "option": options,
        "rates": {r.key: r.value for r in run.rates.rates},
        "flags": {"adhesive": True, "eco_mounting": False},
        "limits": {},
        "derived": {
            "distinct_swatches": distinct,
            "main_material": spec.fabrics[0].name.split()[-1] if spec.fabrics[0].name.strip() else "",
            "fabric_lines": len(spec.fabrics),
            "page_w_mm": page_w,
            "page_h_mm": page_h,
            "swatch_w_mm": sw,
            "swatch_h_mm": sh,
            "max_swatches_per_page": max_per_page,
            "swatches_per_page": spec.swatches_per_page or max_per_page,
            "max_gsm": max(weights),
            "min_gsm": min(weights),
            "gsm_ratio": Decimal(max(weights)) / Decimal(min(weights)),
            "working_days_available": available,
            "calendar_days_available": (spec.date_required - run.as_of).days,
            "customer_supplied_lines": sum(1 for f in spec.fabrics if f.supply == "customer"),
        },
    }


def _apply_limits(run: _Run) -> list[tuple[str, Rule, Decimal]]:
    applied: list[tuple[str, Rule, Decimal]] = []
    for rule in run.rules.rules:
        if rule_phase(rule) != "limits" or not run.holds(rule):
            continue
        name = rule.effect.limit or ""
        value = Decimal(str(run.eval(rule.effect.value)))
        current = run.ctx["limits"].get(name)
        if current is None or value < current:
            run.ctx["limits"][name] = value
            applied = [a for a in applied if a[0] != name]
            applied.append((name, rule, value))
    return applied


def _split_volumes(run: _Run, limit_rules: list[tuple[str, Rule, Decimal]]) -> None:
    d = run.ctx["derived"]
    distinct = int(d["distinct_swatches"])
    per_page = max(1, int(d["swatches_per_page"]))
    max_sw = run.ctx["limits"].get("max_swatches_per_volume")
    max_pg = run.ctx["limits"].get("max_pages_per_volume")

    def pages_for(n: int) -> int:
        return math.ceil(n / per_page)

    by_swatches = math.ceil(distinct / int(max_sw)) if max_sw else 1
    by_pages = math.ceil(pages_for(distinct) / int(max_pg)) if max_pg else 1
    volumes = max(1, by_swatches, by_pages)

    def split(v: int) -> list[int]:
        base, extra = divmod(distinct, v)
        return [base + (1 if i < extra else 0) for i in range(v)]

    while max_pg and max(pages_for(n) for n in split(volumes)) > int(max_pg) and volumes < distinct:
        volumes += 1

    per_volume = split(volumes)
    pages_per_book = sum(pages_for(n) for n in per_volume)
    books = run.spec.books
    d.update(
        {
            "volumes": volumes,
            "swatches_per_volume": per_volume,
            "max_swatches_in_a_volume": max(per_volume),
            "pages_per_book": pages_per_book,
            "pages_per_volume_max": max(pages_for(n) for n in per_volume),
            "total_swatches": distinct * books,
            "total_pages": pages_per_book * books,
            "total_volumes": volumes * books,
        }
    )

    if volumes > 1:
        for name, rule, value in limit_rules:
            if name == "max_swatches_per_volume" and by_swatches > 1:
                run.fire(rule, "warning", {"volumes": volumes, "limit": value})
            elif name == "max_pages_per_volume" and by_pages > 1:
                run.fire(rule, "warning", {"volumes": volumes, "limit": value})


def _derive_weight(run: _Run) -> None:
    d = run.ctx["derived"]
    size_mult = Decimal(str(run.ctx["option"]["book_size"].get("cover_multiplier", 1)))
    if run.spec.book_size == "custom":
        size_mult = (d["page_w_mm"] * d["page_h_mm"]) / Decimal(210 * 297)
    per_volume = run.rate("book_weight_base_kg") * size_mult
    per_swatch = run.rate("book_weight_per_swatch_kg") * size_mult
    kg_per_book = per_volume * d["volumes"] + per_swatch * d["distinct_swatches"]
    d["size_multiplier"] = size_mult
    d["weight_per_book_kg"] = kg_per_book.quantize(Decimal("0.001"))
    d["total_weight_kg"] = (kg_per_book * run.spec.books).quantize(Decimal("0.01"))


def _main_rules(run: _Run) -> None:
    for rule in run.rules.rules:
        phase = rule_phase(rule)
        if phase == "limits":
            continue
        if phase == "schedule":
            run.rush_rules.append(rule)
            continue
        eff = rule.effect
        if eff.action == "disallow":
            if not run.holds(rule):
                continue
            fld = eff.field or ""
            run.disallowed.setdefault(fld, [])
            run.disallowed[fld].extend(v for v in (eff.values or []) if v not in run.disallowed[fld])
            if getattr(run.spec, fld, None) in (eff.values or []):
                run.fire(rule, "block")
            continue
        if not run.holds(rule):
            continue
        if eff.action == "block":
            run.fire(rule, "block")
        elif eff.action == "warn":
            run.fire(rule, "warning")
        elif eff.action == "info":
            run.fire(rule, "info")
        elif eff.action == "set_flags":
            run.ctx["flags"].update(eff.flags or {})
            run.fire(rule, "info")
        elif eff.action == "add_complexity":
            amount = Decimal(str(run.eval(eff.amount)))
            run.complexity_parts.append((rule, amount))
            run.fire(rule, "info", {"amount": amount})
        elif eff.action == "labour_multiplier":
            factor = Decimal(str(run.eval(eff.amount)))
            run.labour_multiplier *= factor
            run.multiplier_rule = rule
            run.fire(rule, "info", {"factor": factor})
        elif eff.action == "add_line":
            run.pending_lines.append(rule)
            run.fire(rule, "warning" if rule.type == "warning" else "info")


def _complexity(run: _Run) -> Decimal:
    cap = run.rate("complexity_cap")
    factor = Decimal(1) + sum((a for _, a in run.complexity_parts), ZERO)
    return min(factor, cap)


def _materials(run: _Run) -> None:
    spec, d, opt = run.spec, run.ctx["derived"], run.ctx["option"]
    books = spec.books
    sw_m2 = (d["swatch_w_mm"] / 1000) * (d["swatch_h_mm"] / 1000)
    wastage = run.rate("fabric_wastage") / HUNDRED
    selvedge_cm = run.rate("selvedge_cm")

    for i, fab in enumerate(spec.fabrics, start=1):
        n_swatches = len(fab.colourways) * books
        if fab.supply == "pike":
            usable_m = (Decimal(fab.roll_width_cm) - 2 * selvedge_cm) / 100
            metres = n_swatches * sw_m2 / usable_m * (1 + wastage)
            metres_q = qty(metres)
            price = fab.price_per_metre or ZERO
            d.setdefault("fabric_metres", {})[fab.name] = metres_q
            run.add_line(
                id=f"fabric_{i}",
                category="materials",
                description=f"Fabric: {fab.name} ({len(fab.colourways)} colourways, {metres_q} m incl. wastage)",
                quantity=metres_q,
                unit="m",
                unit_cost=unit_cost(price),
                total=money(metres_q * price),
                sources=[
                    Source(kind="spec", id=f"fabrics[{i}]", detail=f"{fab.roll_width_cm} cm roll, £{price}/m"),
                    run.rate_src("fabric_wastage"),
                    run.rate_src("selvedge_cm"),
                ],
            )
        else:
            handling = run.rate("customer_fabric_handling")
            run.add_line(
                id=f"fabric_{i}",
                category="materials",
                description=f"Customer-supplied fabric handling: {fab.name}",
                quantity=Decimal(n_swatches),
                unit="swatch",
                unit_cost=unit_cost(handling),
                total=money(n_swatches * handling),
                sources=[Source(kind="spec", id=f"fabrics[{i}]", detail="customer-supplied"), run.rate_src("customer_fabric_handling")],
            )

    # Page card
    page_key = opt["book_size"].get("page_rate", "page_card_a4")
    page_rate = run.rate(page_key)
    if spec.book_size == "custom":
        page_rate = page_rate * d["size_multiplier"]
    total_pages = Decimal(d["total_pages"])
    run.add_line(
        id="page_card",
        category="materials",
        description=f"Page card ({d['pages_per_book']} pages per book)",
        quantity=total_pages,
        unit="page",
        unit_cost=unit_cost(page_rate),
        total=money(total_pages * page_rate),
        sources=[run.rate_src(page_key)],
    )

    # Cover and binding, per volume
    total_volumes = Decimal(d["total_volumes"])
    cover_key = opt["cover"].get("rate")
    if cover_key:
        cover_rate = run.rate(cover_key) * d["size_multiplier"]
        run.add_line(
            id="cover",
            category="materials",
            description=f"Cover: {run.rules.option('cover', spec.cover).label}"  # type: ignore[union-attr]
            + (f" x {d['volumes']} volumes" if d["volumes"] > 1 else ""),
            quantity=total_volumes,
            unit="cover",
            unit_cost=unit_cost(cover_rate),
            total=money(total_volumes * cover_rate),
            sources=[run.rate_src(cover_key), Source(kind="option", id=f"book_size:{spec.book_size}", detail=f"size multiplier {d['size_multiplier']:.2f}")],
        )
    binding_key = opt["binding"].get("rate")
    if binding_key:
        binding_rate = run.rate(binding_key)
        run.add_line(
            id="binding",
            category="materials",
            description=f"Binding hardware: {run.rules.option('binding', spec.binding).label}",  # type: ignore[union-attr]
            quantity=total_volumes,
            unit="set",
            unit_cost=unit_cost(binding_rate),
            total=money(total_volumes * binding_rate),
            sources=[run.rate_src(binding_key)],
        )

    total_swatches = Decimal(d["total_swatches"])
    if spec.swatch_labels:
        r = run.rate("label_per_swatch")
        run.add_line(
            id="labels",
            category="materials",
            description="Printed swatch labels",
            quantity=total_swatches,
            unit="label",
            unit_cost=unit_cost(r),
            total=money(total_swatches * r),
            sources=[run.rate_src("label_per_swatch")],
        )
    if run.ctx["flags"].get("adhesive", True):
        r = run.rate("adhesive_per_swatch")
        run.add_line(
            id="adhesive",
            category="materials",
            description="Mounting adhesive",
            quantity=total_swatches,
            unit="swatch",
            unit_cost=unit_cost(r),
            total=money(total_swatches * r),
            sources=[run.rate_src("adhesive_per_swatch")],
        )
    per_book_key = opt["cover_graphics"].get("per_book_rate")
    if per_book_key:
        r = run.rate(per_book_key)
        n = Decimal(d["total_volumes"])
        run.add_line(
            id="graphics_material",
            category="materials",
            description=f"Cover graphics: {run.rules.option('cover_graphics', spec.cover_graphics).label}",  # type: ignore[union-attr]
            quantity=n,
            unit="cover",
            unit_cost=unit_cost(r),
            total=money(n * r),
            sources=[run.rate_src(per_book_key)],
        )


def _labour_and_machine(run: _Run, complexity: Decimal) -> tuple[Decimal, set[str]]:
    """Add one labour and one machine line per production stage. Returns worker minutes and machines used."""
    d = run.ctx["derived"]
    books = Decimal(run.spec.books)
    total_swatches = Decimal(d["total_swatches"])
    extra_volumes = Decimal(d["volumes"] - 1)
    worker_rate = run.rate("worker_rate")
    total_worker_min = ZERO
    machines: set[str] = set()

    for st in run.rates.stages:
        if not jsonlogic.truthy(st.condition, run.ctx):
            continue
        count = total_swatches if st.driver == "per_swatch" else books
        base_worker = count * st.worker_min + st.extra_worker_min_per_volume * extra_volumes * books
        worker_min = base_worker * complexity
        machine_min = count * st.machine_min
        stage_src = Source(kind="stage", id=st.key, version=st.version, detail=f"{st.worker_min} worker min, {st.machine_min} machine min {st.driver.replace('_', ' ')}")
        if worker_min > 0:
            hours = worker_min / SIXTY
            rate = worker_rate * run.labour_multiplier
            srcs = [stage_src, run.rate_src("worker_rate")]
            for crule, amount in run.complexity_parts:
                srcs.append(Source(kind="rule", id=crule.id, version=crule.version, detail=f"complexity +{amount} (factor {complexity})"))
            if run.multiplier_rule is not None and run.labour_multiplier != 1:
                srcs.append(Source(kind="rule", id=run.multiplier_rule.id, version=run.multiplier_rule.version, detail=f"volume break x{run.labour_multiplier}"))
            run.add_line(
                id=f"labour_{st.key}",
                category="labour",
                description=f"{st.label}: {qty(worker_min)} worker min",
                quantity=qty(hours),
                unit="h",
                unit_cost=unit_cost(rate),
                total=money(hours * rate),
                sources=srcs,
            )
            total_worker_min += worker_min
        if machine_min > 0 and st.machine:
            m_rate = run.rate(st.machine)
            hours = machine_min / SIXTY
            machines.add(st.machine)
            run.add_line(
                id=f"machine_{st.key}",
                category="machine",
                description=f"{st.label}: {qty(machine_min)} machine min on {run.rates.rate(st.machine).label}",
                quantity=qty(hours),
                unit="h",
                unit_cost=unit_cost(m_rate),
                total=money(hours * m_rate),
                sources=[stage_src, run.rate_src(st.machine)],
            )
    d["worker_minutes"] = qty(total_worker_min)
    return total_worker_min, machines


def _setup(run: _Run, machines: set[str]) -> None:
    spec, opt = run.spec, run.ctx["option"]
    worker_rate = run.rate("worker_rate")
    admin_min = run.rate("job_setup_admin")
    run.add_line(
        id="setup_admin",
        category="setup",
        description=f"Job setup and admin ({admin_min} worker min)",
        quantity=qty(admin_min / SIXTY),
        unit="h",
        unit_cost=unit_cost(worker_rate),
        total=money(admin_min / SIXTY * worker_rate),
        sources=[run.rate_src("job_setup_admin"), run.rate_src("worker_rate")],
    )
    setup_min = run.rate("machine_setup")
    for m in sorted(machines):
        rate = worker_rate + run.rate(m)
        run.add_line(
            id=f"setup_{m.removeprefix('machine_rate_')}",
            category="setup",
            description=f"Machine setup: {run.rates.rate(m).label} ({setup_min} min, operator + machine)",
            quantity=qty(setup_min / SIXTY),
            unit="h",
            unit_cost=unit_cost(rate),
            total=money(setup_min / SIXTY * rate),
            sources=[run.rate_src("machine_setup"), run.rate_src(m), run.rate_src("worker_rate")],
        )
    setup_key = opt["cover_graphics"].get("setup_rate")
    if setup_key:
        r = run.rate(setup_key)
        run.add_line(
            id="setup_graphics",
            category="setup",
            description=f"Graphics setup: {run.rules.option('cover_graphics', spec.cover_graphics).label}",  # type: ignore[union-attr]
            quantity=Decimal(1),
            unit="job",
            unit_cost=unit_cost(r),
            total=money(r),
            sources=[run.rate_src(setup_key)],
        )
    if spec.mock_up:
        r = run.rate("mock_up_charge")
        run.add_line(
            id="setup_mock_up",
            category="setup",
            description="One-off mock-up before the run",
            quantity=Decimal(1),
            unit="job",
            unit_cost=unit_cost(r),
            total=money(r),
            sources=[run.rate_src("mock_up_charge")],
        )


def _lead_time(run: _Run, worker_min: Decimal) -> LeadTime:
    d = run.ctx["derived"]
    hours = worker_min / SIXTY
    per_day = run.rate("production_hours_per_day")
    production_days = max(1, math.ceil(hours / per_day))
    lead = int(run.rate("lead_time_base")) + production_days + int(run.rate("dispatch_days"))
    if run.spec.mock_up:
        lead += int(run.rate("mock_up_days"))
    available = int(d["working_days_available"])
    shortfall = lead - available
    d.update({"production_days": production_days, "lead_time_days": lead, "shortfall_days": shortfall})
    return LeadTime(
        working_days_available=available,
        production_days=production_days,
        lead_time_days=lead,
        shortfall_days=shortfall,
        feasible=shortfall <= 0,
    )


def _rule_lines(run: _Run) -> None:
    for rule in run.pending_lines:
        eff = rule.effect
        q = Decimal(str(run.eval(eff.quantity if eff.quantity is not None else 1)))
        r = run.rate(eff.rate) if eff.rate else ZERO
        run.add_line(
            id=f"rule_{rule.id}",
            category=eff.category or "adjustments",  # type: ignore[arg-type]
            description=render_message(eff.description or rule.name, run.ctx),
            quantity=qty(q),
            unit=eff.unit or "job",
            unit_cost=unit_cost(r),
            total=money(q * r),
            sources=[Source(kind="rule", id=rule.id, version=rule.version, detail=rule.name)] + ([run.rate_src(eff.rate)] if eff.rate else []),
        )


def _schedule_rules(run: _Run) -> None:
    for rule in run.rush_rules:
        if not run.holds(rule):
            continue
        eff = rule.effect
        if eff.action == "rush_surcharge":
            pct = Decimal(str(run.eval(eff.amount)))
            labour = sum((ln.total for ln in run.lines if ln.category == "labour"), ZERO)
            run.fire(rule, "warning", {"pct": pct})
            run.add_line(
                id=f"rush_{rule.id}",
                category="adjustments",
                description=f"Rush surcharge {pct}% of labour (needs {run.ctx['derived']['lead_time_days']} working days, "
                f"{run.ctx['derived']['working_days_available']} available)",
                quantity=pct,
                unit="% of labour",
                unit_cost=unit_cost(labour / HUNDRED),
                total=money(labour * pct / HUNDRED),
                sources=[Source(kind="rule", id=rule.id, version=rule.version, detail=rule.name)],
            )
        elif eff.action == "block":
            run.fire(rule, "block")
        elif eff.action == "warn":
            run.fire(rule, "warning")
        elif eff.action == "info":
            run.fire(rule, "info")
        elif eff.action == "add_line":
            run.fire(rule, "warning" if rule.type == "warning" else "info")
            run.pending_lines = [rule]
            _rule_lines(run)


def _apply_line_overrides(run: _Run, overrides: list[Override]) -> None:
    by_id = {ln.id: ln for ln in run.lines}
    for ov in overrides:
        ln = by_id.get(ov.target)
        if ln is None:
            continue
        ln.original_total = ln.total
        ln.total = money(ov.new_value)
        ln.overridden = True
        ln.override_reason = f"{ov.reason_category.replace('_', ' ')}: {ov.reason}"
        ln.sources.append(Source(kind="override", id=ov.target, detail=f"by {ov.user}"))


def _cat_total(run: _Run, cat: str) -> Decimal:
    return sum((ln.total for ln in run.lines if ln.category == cat), ZERO)


# ----------------------------------------------------------------------------- API


def price(
    spec: QuoteSpec,
    rules: RuleSet,
    rates: RateSet,
    as_of: date,
    overrides: list[Override] | None = None,
) -> QuoteResult:
    """Price a spec. Pure: no I/O, deterministic for the same inputs."""
    overrides = list(overrides or [])
    run = _Run(spec=spec, rules=rules, rates=rates, as_of=as_of)

    _check_options(run)
    if run.is_blocked:
        return _result(run, None, None, Decimal(1), False)

    _base_context(run)
    limit_rules = _apply_limits(run)
    _split_volumes(run, limit_rules)
    _derive_weight(run)
    _main_rules(run)
    complexity = _complexity(run)
    run.ctx["derived"]["complexity_factor"] = complexity

    if run.is_blocked:
        return _result(run, None, None, complexity, False)

    _materials(run)
    worker_min, machines = _labour_and_machine(run, complexity)
    _setup(run, machines)
    _rule_lines(run)
    lead = _lead_time(run, worker_min)
    _schedule_rules(run)
    if run.is_blocked:
        return _result(run, None, lead, complexity, False)

    _apply_line_overrides(run, [o for o in overrides if o.target not in ("margin_pct", "total")])

    materials = _cat_total(run, "materials")
    labour = _cat_total(run, "labour")
    machine = _cat_total(run, "machine")
    setup = _cat_total(run, "setup")
    adjustments = _cat_total(run, "adjustments")
    base = materials + labour + machine + setup + adjustments

    margin_default = run.rate("margin_default")
    margin_floor = run.rate("margin_floor")
    margin_pct = margin_default
    margin_src = [run.rate_src("margin_default")]
    margin_ov = next((o for o in overrides if o.target == "margin_pct"), None)
    if margin_ov is not None:
        margin_pct = margin_ov.new_value
        margin_src.append(Source(kind="override", id="margin_pct", detail=f"by {margin_ov.user}"))
    margin_amount = money(base * margin_pct / HUNDRED)
    mline = run.add_line(
        id="margin",
        category="margin",
        description=f"Margin {margin_pct}% on base cost",
        quantity=margin_pct,
        unit="%",
        unit_cost=unit_cost(base / HUNDRED),
        total=margin_amount,
        sources=margin_src,
    )
    if margin_ov is not None:
        mline.overridden = True
        mline.original_total = money(base * margin_default / HUNDRED)
        mline.override_reason = f"{margin_ov.reason_category.replace('_', ' ')}: {margin_ov.reason}"

    # Shipping
    d = run.ctx["derived"]
    band = rates.band(spec.shipping)
    vat_applies = True
    if band is not None:
        vat_applies = band.vat_applies
        units = 0 if band.cost_per_unit == 0 else max(1, math.ceil(Decimal(d["total_weight_kg"]) / band.capacity_kg))
        d["shipping_units"] = units
        run.add_line(
            id="shipping",
            category="shipping",
            description=f"{band.label}: {units} {band.unit_label}{'s' if units != 1 else ''}, {d['total_weight_kg']} kg estimated",
            quantity=Decimal(units),
            unit=band.unit_label,
            unit_cost=unit_cost(band.cost_per_unit),
            total=money(units * band.cost_per_unit),
            sources=[Source(kind="band", id=band.key, version=band.version, detail=f"up to {band.capacity_kg} kg per {band.unit_label}"),
                     run.rate_src("book_weight_base_kg"), run.rate_src("book_weight_per_swatch_kg")],
        )
    _apply_line_overrides(run, [o for o in overrides if o.target == "shipping"])
    shipping = _cat_total(run, "shipping")

    subtotal = base + _cat_total(run, "margin") + shipping
    total_ov = next((o for o in overrides if o.target == "total"), None)
    if total_ov is not None:
        delta = money(total_ov.new_value) - subtotal
        run.add_line(
            id="price_override",
            category="margin",
            description="Designer price override",
            quantity=Decimal(1),
            unit="job",
            unit_cost=unit_cost(delta),
            total=delta,
            sources=[Source(kind="override", id="total", detail=f"by {total_ov.user}")],
            overridden=True,
            original_total=subtotal,
            override_reason=f"{total_ov.reason_category.replace('_', ' ')}: {total_ov.reason}",
        )
        subtotal = money(total_ov.new_value)

    margin_total = _cat_total(run, "margin")
    effective_margin_pct = (margin_total / base * HUNDRED).quantize(Decimal("0.1")) if base else ZERO
    vat_pct = run.rate("vat_uk") if vat_applies else ZERO
    vat = money(subtotal * vat_pct / HUNDRED)
    books = Decimal(spec.books)
    totals = Totals(
        materials=materials,
        labour=labour,
        machine=machine,
        setup=setup,
        adjustments=adjustments,
        base_cost=base,
        margin_pct=effective_margin_pct,
        margin=margin_total,
        shipping=shipping,
        subtotal_ex_vat=subtotal,
        vat_pct=vat_pct,
        vat=vat,
        total_inc_vat=subtotal + vat,
        price_per_book=money(subtotal / books),
        setup_per_book=money(setup / books),
    )
    below_floor = effective_margin_pct < margin_floor
    return _result(run, totals, lead, complexity, True, below_floor, overrides)


def _result(
    run: _Run,
    totals: Totals | None,
    lead: LeadTime | None,
    complexity: Decimal,
    ok: bool,
    below_floor: bool = False,
    overrides: list[Override] | None = None,
) -> QuoteResult:
    validity = None
    if ok:
        validity = run.as_of + timedelta(days=int(run.rate("quote_validity")))
    derived = {k: v for k, v in run.ctx.get("derived", {}).items()}
    order = {"block": 0, "warning": 1, "info": 2}
    firings = sorted(run.firings, key=lambda f: order[f.severity])
    return QuoteResult(
        ok=ok and not any(f.severity == "block" for f in firings),
        rules_version=run.rules.version,
        rates_version=run.rates.version,
        as_of=run.as_of,
        derived=derived,
        rules_applied=firings,
        disallowed=run.disallowed,
        lines=run.lines if ok else [],
        totals=totals,
        lead_time=lead,
        complexity_factor=complexity,
        labour_multiplier=run.labour_multiplier,
        validity_date=validity,
        margin_below_floor=below_floor,
        overrides_applied=overrides or [],
    )
