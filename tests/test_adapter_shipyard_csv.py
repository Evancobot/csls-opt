"""Tests for the reference shipyard CSV adapter.

The adapter lives outside the installed package, so it is loaded directly from
its file path. These tests cover successful translation, header normalisation,
period-column validation, field-level error reporting and end-to-end solving.
"""

import importlib.util
from pathlib import Path

import pytest

from cslsopt.instance import Instance
from cslsopt.model import build_model
from cslsopt.solve import solve

ADAPTER_PATH = Path(__file__).resolve().parents[1] / "adapters" / "shipyard_csv.py"
spec = importlib.util.spec_from_file_location("shipyard_csv", ADAPTER_PATH)
shipyard_csv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shipyard_csv)

AdapterError = shipyard_csv.AdapterError
instance_from_shipyard_csv = shipyard_csv.instance_from_shipyard_csv
load_shipyard_csv = shipyard_csv.load_shipyard_csv

STOCK_CSV = (
    "stock_id, length ,cost,supply_cap\n"
    "S1,100,10,40\n"
    "S2,125,12.5,20\n"
)

DEMAND_CSV = (
    "item_id,length,period_1,period_2,period_3\n"
    "I1,40,3,2,5\n"
    "I2,60,1,0,2\n"
)

KWARGS = dict(
    name="shipyard_demo",
    min_remnant_length=15.0,
    kerf=2.0,
    holding_stock=1.0,
    holding_remnant=0.5,
    holding_item=1.0,
    setup=20.0,
    shortage=10000.0,
)


def _build():
    return instance_from_shipyard_csv(STOCK_CSV, DEMAND_CSV, **KWARGS)


def test_adapter_builds_validated_instance():
    instance = _build()
    assert isinstance(instance, Instance)
    assert instance.name == "shipyard_demo"
    assert instance.periods == 3
    assert [s.id for s in instance.stock] == ["S1", "S2"]
    assert instance.stock[1].cost == 12.5
    assert [i.demand for i in instance.items] == [[3, 2, 5], [1, 0, 2]]
    assert instance.cutting.kerf == 2.0
    assert instance.cutting.min_remnant_length == 15.0


def test_header_whitespace_and_case_are_tolerated():
    stock = " Stock_ID , LENGTH , Cost , Supply_Cap\nS1,100,10,40\n"
    demand = "Item_ID,Length,PERIOD_1,PERIOD_2\nI1,40,3,2\n"
    instance = instance_from_shipyard_csv(
        stock,
        demand,
        name="x",
        min_remnant_length=10.0,
        holding_stock=1.0,
        holding_remnant=0.5,
        holding_item=1.0,
        setup=20.0,
        shortage=10000.0,
    )
    assert instance.periods == 2
    assert instance.stock[0].id == "S1"
    assert instance.items[0].demand == [3, 2]


def test_utf8_bom_and_disk_round_trip(tmp_path):
    stock_path = tmp_path / "stock.csv"
    demand_path = tmp_path / "demand.csv"
    stock_path.write_text(STOCK_CSV, encoding="utf-8-sig")
    demand_path.write_text(DEMAND_CSV, encoding="utf-8-sig")
    instance = load_shipyard_csv(stock_path, demand_path, **KWARGS)
    assert instance == _build()


def test_missing_required_column_is_reported():
    bad_stock = "stock_id,length,cost\nS1,100,10\n"  # supply_cap missing
    with pytest.raises(AdapterError, match="supply_cap"):
        instance_from_shipyard_csv(bad_stock, DEMAND_CSV, **KWARGS)


def test_non_numeric_value_reports_row_and_column():
    bad_stock = "stock_id,length,cost,supply_cap\nS1,abc,10,40\n"
    with pytest.raises(AdapterError, match="line 2.*length"):
        instance_from_shipyard_csv(bad_stock, DEMAND_CSV, **KWARGS)


def test_duplicate_id_is_rejected():
    dup_stock = (
        "stock_id,length,cost,supply_cap\n"
        "S1,100,10,40\n"
        "S1,120,12,20\n"
    )
    with pytest.raises(AdapterError, match="duplicate stock_id"):
        instance_from_shipyard_csv(dup_stock, DEMAND_CSV, **KWARGS)


def test_non_contiguous_periods_are_rejected():
    bad_demand = "item_id,length,period_1,period_3\nI1,40,3,2\n"
    with pytest.raises(AdapterError, match="contiguous"):
        instance_from_shipyard_csv(STOCK_CSV, bad_demand, **KWARGS)


def test_item_longer_than_stock_fails_model_validation():
    # pydantic cross-field rule, surfaced as a plain ValueError from Instance.
    demand = "item_id,length,period_1\nI1,999,1\n"
    with pytest.raises(ValueError, match="fit"):
        instance_from_shipyard_csv(STOCK_CSV, demand, **KWARGS)


def test_adapter_instance_is_end_to_end_solvable():
    model = build_model(_build())
    result = solve(model, time_limit_s=10.0)
    assert result.is_feasible
    assert result.objective is not None
