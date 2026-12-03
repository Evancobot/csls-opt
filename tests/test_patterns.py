"""Tests for pattern enumeration and the cutting-remnant coupling."""

import pytest

from cslsopt.instance import Instance, StockType, ItemDemand, CuttingParams, Costs
from cslsopt.model import (
    build_parent_classes,
    build_model,
    enumerate_patterns,
    PatternLimitError,
    _key,
)


def _costs():
    return Costs(
        holding_stock=1.0,
        holding_remnant=0.5,
        holding_item=1.0,
        setup=20.0,
        shortage=10000.0,
    )


def _instance(**over):
    data = dict(
        name="p",
        periods=2,
        stock=[StockType(id="S1", length=100.0, cost=100.0, supply_cap=50)],
        items=[
            ItemDemand(id="I1", length=30.0, demand=[2, 1]),
            ItemDemand(id="I2", length=45.0, demand=[1, 0]),
        ],
        cutting=CuttingParams(kerf=2.0, pattern_limit=1000, min_remnant_length=20.0),
        costs=_costs(),
    )
    data.update(over)
    return Instance(**data)


def test_every_pattern_respects_parent_length_and_kerf():
    patterns = enumerate_patterns(100.0, [30.0, 45.0], kerf=2.0, pattern_limit=1000, start_id=0)
    assert patterns  # non-empty
    for p in patterns:
        used = sum(c * length for c, length in zip(p.counts, [30.0, 45.0]))
        used += 2.0 * (p.pieces - 1)
        assert used <= 100.0 + 1e-9


def test_pattern_ids_are_unique():
    parents = build_parent_classes(_instance())
    ids = [p.id for parent in parents for p in parent.patterns]
    assert len(ids) == len(set(ids))


def test_remnant_classes_discovered_by_fixed_point():
    parents = build_parent_classes(_instance())
    remnant_lengths = {_key(p.length) for p in parents if p.is_remnant}
    # Cutting 100-length stock can leave reusable remnants (e.g. 68, 53, ...).
    assert remnant_lengths, "reachable reusable remnant classes should be discovered"


def test_remnant_reuse_flag_disables_remnant_parents():
    inst = _instance(allow_remnant_reuse=False)
    parents = build_parent_classes(inst)
    assert all(not p.is_remnant for p in parents)


def test_min_remnant_threshold_changes_reusable_set():
    loose = build_parent_classes(_instance(
        cutting=CuttingParams(kerf=2.0, pattern_limit=1000, min_remnant_length=1.0)
    ))
    strict = build_parent_classes(_instance(
        cutting=CuttingParams(kerf=2.0, pattern_limit=1000, min_remnant_length=90.0)
    ))
    reusable_loose = sum(1 for p in loose for pat in p.patterns if pat.reusable)
    reusable_strict = sum(1 for p in strict for pat in p.patterns if pat.reusable)
    assert reusable_loose >= reusable_strict


def test_model_contains_core_constraint_families():
    model = build_model(_instance())
    prefixes = {c.name.split("_")[0] for c in model.constraints}
    assert {"stockflow", "remflow", "demand", "setup"} <= prefixes


def test_pattern_limit_raises():
    with pytest.raises(PatternLimitError):
        enumerate_patterns(1000.0, [3.0, 5.0], kerf=0.0, pattern_limit=5, start_id=0)


def test_enumeration_terminates_when_item_cannot_fit_parent():
    # Regression: a probing while-loop hung forever when no copy fit a parent.
    # A short parent must yield only patterns using the smaller item.
    patterns = enumerate_patterns(
        parent_length=25.0,
        item_lengths=[20.0, 40.0],
        kerf=1.0,
        pattern_limit=1000,
        start_id=0,
    )
    assert patterns
    assert all(p.counts[1] == 0 for p in patterns)
    assert all(p.remnant_length >= -1e-9 for p in patterns)
