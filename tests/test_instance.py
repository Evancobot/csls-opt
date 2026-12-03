"""Tests for the declarative instance validation."""

import pytest
from pydantic import ValidationError

from cslsopt.instance import Instance, StockType, ItemDemand, CuttingParams, Costs


def _costs(**over):
    base = dict(
        holding_stock=1.0,
        holding_remnant=0.5,
        holding_item=1.0,
        setup=20.0,
        shortage=10000.0,
    )
    base.update(over)
    return Costs(**base)


def _cutting(**over):
    base = dict(kerf=2.0, pattern_limit=1000, min_remnant_length=20.0)
    base.update(over)
    return CuttingParams(**base)


def make_instance(**over):
    data = dict(
        name="t",
        periods=2,
        stock=[StockType(id="S1", length=100.0, cost=100.0, supply_cap=50)],
        items=[
            ItemDemand(id="I1", length=30.0, demand=[2, 1]),
            ItemDemand(id="I2", length=45.0, demand=[1, 0]),
        ],
        cutting=_cutting(),
        costs=_costs(),
    )
    data.update(over)
    return Instance(**data)


def test_valid_instance_builds():
    inst = make_instance()
    assert inst.periods == 2
    assert inst.cutting.min_remnant_length == 20.0


def test_demand_length_must_match_periods():
    with pytest.raises(ValidationError, match="demand length"):
        make_instance(items=[ItemDemand(id="I1", length=30.0, demand=[1, 2, 3])])


def test_negative_demand_rejected():
    with pytest.raises(ValidationError, match="non-negative"):
        make_instance(items=[ItemDemand(id="I1", length=30.0, demand=[-1, 0])])


def test_duplicate_item_id_rejected():
    with pytest.raises(ValidationError, match="unique"):
        make_instance(
            items=[
                ItemDemand(id="X", length=30.0, demand=[1, 0]),
                ItemDemand(id="X", length=40.0, demand=[0, 1]),
            ]
        )


def test_item_longer_than_all_stock_rejected():
    with pytest.raises(ValidationError, match="fit on at least one stock"):
        make_instance(items=[ItemDemand(id="BIG", length=120.0, demand=[1, 0])])


def test_min_remnant_is_instance_parameter():
    a = make_instance(cutting=_cutting(min_remnant_length=10.0))
    b = make_instance(cutting=_cutting(min_remnant_length=60.0))
    assert a.cutting.min_remnant_length != b.cutting.min_remnant_length
