"""The safe JSON Logic evaluator that runs rule conditions."""

from decimal import Decimal

import pytest

from app.engine import jsonlogic as jl

DATA = {"spec": {"books": 50, "binding": "ring", "eco_build": True}, "derived": {"distinct_swatches": 24}, "rates": {"max": Decimal("40")}}


def test_RUL_08_comparisons_and_vars():
    assert jl.evaluate({">": [{"var": "derived.distinct_swatches"}, 20]}, DATA) is True
    assert jl.evaluate({"==": [{"var": "spec.binding"}, "ring"]}, DATA) is True
    assert jl.evaluate({"<=": [{"var": "spec.books"}, {"var": "rates.max"}]}, DATA) is False
    assert jl.evaluate({"<": [1, {"var": "spec.books"}, 100]}, DATA) is True  # between


def test_logic_ops_short_circuit():
    # "or" stops before the unknown variable, so no error
    assert jl.evaluate({"or": [True, {"var": "nope.missing"}]}, DATA) is True
    assert jl.evaluate({"and": [False, {"var": "nope.missing"}]}, DATA) is False
    assert jl.evaluate({"if": [{"var": "spec.eco_build"}, "eco", "std"]}, DATA) == "eco"
    assert jl.evaluate({"!": {"var": "spec.eco_build"}}, DATA) is False
    assert jl.evaluate({"in": ["ring", ["ring", "wire_o"]]}, DATA) is True


def test_PRC_11_arithmetic_is_decimal():
    r = jl.evaluate({"+": [0.1, 0.2]}, {})
    assert r == Decimal("0.3")
    assert jl.evaluate({"ceil": [{"/": [{"var": "derived.distinct_swatches"}, 10]}]}, DATA) == 3
    assert jl.evaluate({"*": [3, "1.5"]}, {}) == Decimal("4.5")
    assert jl.evaluate({"max": [1, 7, 3]}, {}) == 7


def test_unknown_operator_rejected():
    with pytest.raises(jl.JsonLogicError):
        jl.evaluate({"__import__": ["os"]}, {})
    with pytest.raises(jl.JsonLogicError):
        jl.evaluate({"eval": ["1+1"]}, {})


def test_unknown_variable_raises_unless_default():
    with pytest.raises(jl.JsonLogicError):
        jl.evaluate({"var": "spec.colour"}, DATA)
    assert jl.evaluate({"var": ["spec.colour", "none"]}, DATA) == "none"


def test_division_by_zero_is_an_error_not_a_crash():
    with pytest.raises(jl.JsonLogicError):
        jl.evaluate({"/": [1, 0]}, {})


def test_walk_finds_ops_and_vars():
    logic = {"and": [{">": [{"var": "derived.volumes"}, 1]}, {"!": {"var": "option.binding.splittable"}}]}
    assert jl.referenced_ops(logic) == {"and", ">", "var", "!"}
    assert jl.referenced_vars(logic) == {"derived.volumes", "option.binding.splittable"}
    assert jl.OPERATORS >= {"==", "and", "var", "ceil"}


def test_multi_key_object_is_invalid():
    with pytest.raises(jl.JsonLogicError):
        jl.evaluate({"==": [1, 1], ">": [2, 1]}, {})
