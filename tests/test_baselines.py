"""Tests for the three baseline strategies and utilisation measurement."""

import pytest

from cslsopt.instance import Instance, StockType, ItemDemand, CuttingParams, Costs
from cslsopt.model import build_model
from cslsopt.brute import brute_force_optimal_cost
from cslsopt.baselines import (
    BaselineResult,
    SEQUENTIAL,
    NO_REUSE,
    FULL,
    STRATEGIES,
    run_strategy,
    run_all_strategies,
    material_utilisation,
    _single_period_instance,
)


def _small_instance(periods=3, allow_reuse=True):
    return Instance(
        name="small",
        periods=periods,
        stock=[StockType(id="S1", length=100.0, cost=100.0, supply_cap=10)],
        items=[
            ItemDemand(id="I1", length=40.0, demand=[1, 1, 1][:periods]),
            ItemDemand(id="I2", length=55.0, demand=[1, 0, 1][:periods]),
        ],
        cutting=CuttingParams(kerf=2.0, pattern_limit=500, min_remnant_length=15.0),
        costs=Costs(
            holding_stock=1.0,
            holding_remnant=0.5,
            holding_item=1.0,
            setup=20.0,
            shortage=10000.0,
        ),
        allow_remnant_reuse=allow_reuse,
    )


def test_strategy_tuple_is_canonical():
    assert STRATEGIES == (SEQUENTIAL, NO_REUSE, FULL)
    assert [r.strategy for r in run_all_strategies(_small_instance())] == list(STRATEGIES)


def test_every_strategy_returns_a_measured_result():
    for result in run_all_strategies(_small_instance()):
        assert isinstance(result, BaselineResult)
        assert result.status in {"optimal", "feasible"}
        assert result.objective is not None and result.objective > 0
        assert result.solve_time_s >= 0
        assert result.material_utilisation is not None
        assert 0.0 < result.material_utilisation <= 1.0
        assert result.backlog_units == 0
        assert result.solver == "highspy"


def test_reuse_never_lowers_material_utilisation():
    instance = _small_instance()
    results = {r.strategy: r for r in run_all_strategies(instance)}
    seq, no_reuse, full = results[SEQUENTIAL], results[NO_REUSE], results[FULL]
    # Cost is not monotone across strategies: reusable remnants are carried in
    # inventory at holding_remnant, while scrap is free, so full can cost more
    # than no_reuse (observed on the tiny benchmark: 371 vs 370). The robust,
    # structurally guaranteed direction is utilisation: reusing a remnant can
    # never waste more purchased length than treating it as scrap.
    assert full.material_utilisation >= no_reuse.material_utilisation
    # Temporal coupling is the source of the large, reliably beneficial effect:
    # the integrated no-reuse plan must not cost more than the myopic sequence.
    assert no_reuse.objective <= seq.objective
    for result in (seq, no_reuse, full):
        assert result.objective > 0


def test_full_and_no_reuse_match_independent_brute_force():
    instance = _small_instance()
    full = run_strategy(instance, FULL)
    assert full.status == "optimal"
    assert abs(full.objective - brute_force_optimal_cost(instance, max_pieces=4)) < 1e-6

    scrap_instance = _small_instance(allow_reuse=False)
    no_reuse = run_strategy(instance, NO_REUSE)
    assert no_reuse.status == "optimal"
    assert abs(no_reuse.objective - brute_force_optimal_cost(scrap_instance, max_pieces=4)) < 1e-6


def test_sequential_solves_one_period_models_without_remnant_vars():
    instance = _small_instance()
    single = _single_period_instance(instance, 0)
    assert single.periods == 1
    assert single.allow_remnant_reuse is False
    assert single.items[0].demand == [1]
    model = build_model(single)
    assert not any(name.startswith("R_") for name in model.variables)

    result = run_strategy(instance, SEQUENTIAL)
    assert result.status == "optimal"
    assert result.gap == 0.0


def test_utilisation_matches_direct_model_measurement():
    from cslsopt.solve import solve

    instance = _small_instance()
    for strategy, allow_reuse in ((NO_REUSE, False), (FULL, True)):
        projected = instance.model_copy(update={"allow_remnant_reuse": allow_reuse})
        model = build_model(projected)
        values = solve(model).values
        assert material_utilisation(model, values) == run_strategy(instance, strategy).material_utilisation


def test_utilisation_is_none_when_no_stock_is_purchased():
    instance = Instance(
        name="zero",
        periods=1,
        stock=[StockType(id="S1", length=100.0, cost=100.0, supply_cap=10)],
        items=[ItemDemand(id="I1", length=40.0, demand=[0])],
        cutting=CuttingParams(kerf=2.0, pattern_limit=500, min_remnant_length=15.0),
        costs=Costs(
            holding_stock=1.0,
            holding_remnant=0.5,
            holding_item=1.0,
            setup=20.0,
            shortage=10000.0,
        ),
    )
    result = run_strategy(instance, FULL)
    assert result.material_utilisation is None


def test_strategy_runs_are_deterministic():
    instance = _small_instance()
    first = run_all_strategies(instance)
    second = run_all_strategies(instance)
    assert [(r.status, r.objective) for r in first] == [(r.status, r.objective) for r in second]


def test_unknown_strategy_is_rejected():
    with pytest.raises(ValueError, match="unknown strategy"):
        run_strategy(_small_instance(), "bogus")
