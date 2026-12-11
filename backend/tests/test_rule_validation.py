"""ADM-03: bad rule and rate changes are rejected with a reason."""

from __future__ import annotations

import copy

import pytest

from app.engine.validate import RuleSetInvalid, parse_rule_set, validate_rates, validate_rules


def payload(rules):
    return copy.deepcopy(rules.model_dump(mode="json"))


def check(rules, rates, data):
    try:
        rs = parse_rule_set(data)
    except RuleSetInvalid as exc:
        return exc.errors
    return validate_rules(rs, rates)


def test_seed_sets_are_valid(rules, rates):
    assert validate_rules(rules, rates) == []
    assert validate_rates(rates) == []


def test_ADM_03_unknown_operator(rules, rates):
    d = payload(rules)
    d["rules"][0]["condition"] = {"exec": ["rm -rf /"]}
    errs = check(rules, rates, d)
    assert any("unknown operator 'exec'" in e for e in errs)


def test_ADM_03_unknown_variable(rules, rates):
    d = payload(rules)
    d["rules"][0]["condition"] = {">": [{"var": "derived.colour_count"}, 3]}
    assert any("unknown variable 'derived.colour_count'" in e for e in check(rules, rates, d))


def test_ADM_03_wrong_type(rules, rates):
    d = payload(rules)
    d["rules"][0]["enabled"] = "maybe"
    errs = check(rules, rates, d)
    assert any("enabled" in e for e in errs)


def test_ADM_03_missing_message(rules, rates):
    d = payload(rules)
    del d["rules"][0]["message"]
    assert any("message" in e for e in check(rules, rates, d))


def test_ADM_03_bad_rule_id(rules, rates):
    d = payload(rules)
    d["rules"][0]["id"] = "rule one"
    assert any("id" in e for e in check(rules, rates, d))


def test_ADM_03_contradictory_limits(rules, rates):
    d = payload(rules)
    d["rules"].append({"id": "R-050", "name": "Ring max 60", "type": "constraint",
                       "condition": {"==": [{"var": "spec.binding"}, "ring"]},
                       "effect": {"action": "set_limit", "limit": "max_pages_per_volume", "value": 60}, "message": "Ring 60"})
    errs = check(rules, rates, d)
    assert any("contradictory rules: R-002b and R-050" in e for e in errs)


def test_ADM_03_overlapping_volume_breaks(rules, rates):
    d = payload(rules)
    d["rules"].append({"id": "R-051", "name": "Break 100+", "type": "pricing_modifier", "condition": {">=": [{"var": "spec.books"}, 100]},
                       "effect": {"action": "labour_multiplier", "amount": 0.9}, "message": "x"})
    errs = check(rules, rates, d)
    assert any("contradictory" in e and "R-051" in e and "labour multiplier" in e for e in errs)


def test_ADM_03_disallow_unknown_option(rules, rates):
    d = payload(rules)
    d["rules"].append({"id": "R-052", "name": "x", "type": "constraint", "condition": True,
                       "effect": {"action": "disallow", "field": "cover", "values": ["gold_leaf"]}, "message": "x"})
    assert any("'gold_leaf' is not a cover option" in e for e in check(rules, rates, d))


def test_ADM_03_add_line_needs_real_rate(rules, rates):
    d = payload(rules)
    d["rules"].append({"id": "R-053", "name": "x", "type": "derivation", "condition": True,
                       "effect": {"action": "add_line", "category": "materials", "rate": "unobtainium"}, "message": "x"})
    assert any("rate that exists" in e for e in check(rules, rates, d))


def test_ADM_03_out_of_range_amounts(rules, rates):
    d = payload(rules)
    d["rules"].append({"id": "R-054", "name": "x", "type": "pricing_modifier", "condition": True,
                       "effect": {"action": "add_complexity", "amount": 5}, "message": "x"})
    assert any("between 0 and 1" in e for e in check(rules, rates, d))


def test_ADM_03_duplicate_ids(rules, rates):
    d = payload(rules)
    d["rules"].append(copy.deepcopy(d["rules"][0]))
    assert any("duplicate rule id" in e for e in check(rules, rates, d))


def test_ADM_03_option_rate_must_exist(rules, rates):
    d = payload(rules)
    d["options"]["cover"].append({"key": "leather", "label": "Leather", "attrs": {"rate": "cover_leather"}})
    assert any("cover_leather" in e for e in check(rules, rates, d))


def test_ADM_03_rate_out_of_range(rates):
    bad = rates.model_copy(deep=True)
    bad.rates[0].value = bad.rates[0].max + 1  # type: ignore[operator]
    assert any("above the maximum" in e for e in validate_rates(bad))


def test_ADM_03_margin_floor_above_default(rates):
    bad = rates.model_copy(deep=True)
    for r in bad.rates:
        if r.key == "margin_floor":
            r.value = r.value + 100
    assert any("margin_floor" in e for e in validate_rates(bad))


def test_ADM_03_stage_machine_must_be_machine_rate(rates):
    bad = rates.model_copy(deep=True)
    bad.stages[0].machine = "worker_rate"
    assert any("not a machine rate" in e for e in validate_rates(bad))


@pytest.mark.parametrize("bad", [[], "rules", None])
def test_ADM_03_structure(rules, rates, bad):
    d = payload(rules)
    d["rules"] = bad
    errs = check(rules, rates, d)
    assert bad == [] and errs == [] or errs
