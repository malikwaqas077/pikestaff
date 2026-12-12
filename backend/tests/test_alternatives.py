from time import perf_counter

import pytest

from app.engine.pricing import price
from app.services.alternatives import search

from .conftest import AS_OF


@pytest.mark.parametrize(
    "rule,patch",
    [
        ("R-002e", {"binding": "stitched", "swatches_per_page": 1}),
        ("R-003", {"book_size": "a5", "swatch_size": "200x300"}),
        ("R-003b", {"swatches_per_page": 60}),
        ("R-005a", {"date_required": AS_OF}),
        ("R-006a", {"eco_build": True, "cover": "pvc_coated"}),
        ("R-006b", {"eco_build": True, "binding": "ring"}),
        ("R-008", {"edge_finish": "bound_edge", "swatch_size": "75x75"}),
    ],
)
def test_fixes(rule, patch, spec, rules, rates):
    if rule == "R-002e":
        spec.fabrics[0].colourways = ["Blue"] * 50
    bad = spec.model_copy(update=patch)
    assert rule in [r.rule_id for r in price(bad, rules, rates, AS_OF).blocked]
    start = perf_counter()
    rows = search(bad, rules, rates, AS_OF)
    assert perf_counter() - start < 1
    assert 1 <= len(rows) <= 3
    assert rows == sorted(rows, key=lambda r: (len(r["changes"]), r["price"]))
    for row in rows:
        check = price(bad.model_copy(update=row["changes"]), rules, rates, AS_OF)
        assert check.ok and check.totals.subtotal_ex_vat == row["price"]


def test_cheapest(client):
    spec = client.get("/api/example-spec").json()
    data = client.post("/api/alternatives?cheapest=true", json=spec).json()
    assert len(data) == 1
    result = client.post("/api/price", json={"spec": {**spec, **data[0]["changes"]}}).json()["result"]
    assert result["ok"] and result["totals"]["subtotal_ex_vat"] == data[0]["price"]
