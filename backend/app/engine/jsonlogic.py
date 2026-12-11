"""A small, safe JSON Logic interpreter.

Rules are stored as data, so their conditions must be evaluated without ``eval``.
Only the operators in ``OPERATORS`` are allowed; anything else is rejected when a
rule set is validated (see ``referenced_ops``) and raises at evaluation time.

Numbers are handled as ``Decimal`` so that rule arithmetic never introduces float
rounding into prices.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator
from decimal import Decimal, InvalidOperation
from typing import Any

Logic = Any


class JsonLogicError(ValueError):
    """Raised for an unknown operator, a bad argument or a missing variable."""


_MISSING = object()


def _num(value: Any) -> Decimal:
    if isinstance(value, bool):
        return Decimal(int(value))
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, str)):
        try:
            return Decimal(value)
        except InvalidOperation as exc:  # pragma: no cover - defensive
            raise JsonLogicError(f"not a number: {value!r}") from exc
    if isinstance(value, float):
        return Decimal(str(value))
    raise JsonLogicError(f"not a number: {value!r}")


def _truthy(value: Any) -> bool:
    if isinstance(value, (list, tuple, dict, str)):
        return len(value) > 0
    return bool(value)


def _cmp_values(a: Any, b: Any) -> tuple[Any, Any]:
    """Make two values comparable: numbers as Decimal, everything else as is."""
    numeric = (int, float, Decimal)
    if isinstance(a, numeric) and not isinstance(a, bool) and isinstance(b, numeric) and not isinstance(b, bool):
        return _num(a), _num(b)
    return a, b


def lookup(data: Any, path: str | int, default: Any = _MISSING) -> Any:
    """Resolve a dotted path such as ``derived.distinct_swatches``."""
    if path == "" or path is None:
        return data
    current = data
    for part in str(path).split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, (list, tuple)) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            if default is _MISSING:
                raise JsonLogicError(f"unknown variable: {path}")
            return default
    return current


def _op_var(args: list[Any], data: Any) -> Any:
    path = args[0] if args else ""
    if len(args) > 1:
        return lookup(data, path, args[1])
    return lookup(data, path)


def _op_eq(a: Any, b: Any) -> bool:
    x, y = _cmp_values(a, b)
    return bool(x == y)


def _chain(cmp: Callable[[Any, Any], bool]) -> Callable[..., bool]:
    def run(*vals: Any) -> bool:
        pairs = list(zip(vals, vals[1:], strict=False))
        for a, b in pairs:
            x, y = _cmp_values(a, b)
            if x is None or y is None:
                return False
            if not cmp(x, y):
                return False
        return True

    return run


def _div(a: Any, b: Any) -> Decimal:
    d = _num(b)
    if d == 0:
        raise JsonLogicError("division by zero")
    return _num(a) / d


def _ceil(a: Any) -> Decimal:
    return Decimal(math.ceil(_num(a)))


def _floor(a: Any) -> Decimal:
    return Decimal(math.floor(_num(a)))


def _in(needle: Any, haystack: Any) -> bool:
    if isinstance(haystack, str):
        return str(needle) in haystack
    if isinstance(haystack, (list, tuple)):
        return needle in haystack
    return False


# Operators that receive already-evaluated arguments.
_EAGER: dict[str, Callable[..., Any]] = {
    "==": _op_eq,
    "!=": lambda a, b: not _op_eq(a, b),
    "<": _chain(lambda a, b: a < b),
    "<=": _chain(lambda a, b: a <= b),
    ">": _chain(lambda a, b: a > b),
    ">=": _chain(lambda a, b: a >= b),
    "!": lambda a: not _truthy(a),
    "!!": lambda a: _truthy(a),
    "+": lambda *a: sum((_num(x) for x in a), Decimal(0)),
    "-": lambda a, b=None: -_num(a) if b is None else _num(a) - _num(b),
    "*": lambda *a: math.prod((_num(x) for x in a), start=Decimal(1)),
    "/": _div,
    "%": lambda a, b: _num(a) % _num(b),
    "max": lambda *a: max(_num(x) for x in a),
    "min": lambda *a: min(_num(x) for x in a),
    "ceil": _ceil,
    "floor": _floor,
    "in": _in,
    "cat": lambda *a: "".join(str(x) for x in a),
}

# Operators that control evaluation of their own arguments.
_LAZY = {"var", "and", "or", "if"}

OPERATORS: frozenset[str] = frozenset(_EAGER) | frozenset(_LAZY)

# Operators the admin condition builder offers (a friendly subset).
BUILDER_OPERATORS = ("==", "!=", "<", "<=", ">", ">=", "in")


def _is_op(node: Any) -> bool:
    return isinstance(node, dict) and len(node) == 1


def evaluate(logic: Logic, data: Any) -> Any:
    """Evaluate a JSON Logic expression against ``data``."""
    if isinstance(logic, list):
        return [evaluate(item, data) for item in logic]
    if not _is_op(logic):
        if isinstance(logic, dict):
            raise JsonLogicError("an expression object must have exactly one operator")
        return logic

    op, raw = next(iter(logic.items()))
    args = raw if isinstance(raw, list) else [raw]

    if op == "var":
        return _op_var([evaluate(a, data) for a in args], data)
    if op == "and":
        result: Any = True
        for a in args:
            result = evaluate(a, data)
            if not _truthy(result):
                return result
        return result
    if op == "or":
        result = False
        for a in args:
            result = evaluate(a, data)
            if _truthy(result):
                return result
        return result
    if op == "if":
        i = 0
        while i + 1 < len(args):
            if _truthy(evaluate(args[i], data)):
                return evaluate(args[i + 1], data)
            i += 2
        return evaluate(args[i], data) if i < len(args) else None

    fn = _EAGER.get(op)
    if fn is None:
        raise JsonLogicError(f"unknown operator: {op}")
    values = [evaluate(a, data) for a in args]
    try:
        return fn(*values)
    except TypeError as exc:
        raise JsonLogicError(f"bad arguments for {op}: {values!r}") from exc


def truthy(logic: Logic, data: Any) -> bool:
    return _truthy(evaluate(logic, data))


def walk(logic: Logic) -> Iterator[tuple[str, list[Any]]]:
    """Yield (operator, args) for every operator node in an expression."""
    if isinstance(logic, list):
        for item in logic:
            yield from walk(item)
        return
    if isinstance(logic, dict):
        if len(logic) != 1:
            yield ("<invalid>", [logic])
            return
        op, raw = next(iter(logic.items()))
        args = raw if isinstance(raw, list) else [raw]
        yield (op, args)
        for a in args:
            yield from walk(a)


def referenced_ops(logic: Logic) -> set[str]:
    return {op for op, _ in walk(logic)}


def referenced_vars(logic: Logic) -> set[str]:
    out: set[str] = set()
    for op, args in walk(logic):
        if op == "var" and args and isinstance(args[0], str):
            out.add(args[0])
    return out
