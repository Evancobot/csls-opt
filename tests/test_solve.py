"""End-to-end solve tests: brute-force agreement, conservation, determinism."""

from cslsopt.instance import Instance, StockType, ItemDemand, CuttingParams, Costs
from cslsopt.model import build_model
from cslsopt.solve import solve
from cslsopt.brute import brute_force_optimal_cost
from cslsopt.generator import generate_instance


def _tiny_instance():
    return Instance(
        name="tiny",
        periods=2,
        stock=[StockType(id="S1", length=100.0, cost=100.0, supply_cap=10)],
        items=[
            ItemDemand(id="I1", length=40.0, demand=[1, 1]),
            ItemDemand(id="I2", length=55.0, demand=[1, 0]),
        ],
        cutting=CuttingParams(kerf=2.0, pattern_limit=500, min_remnant_length=15.0),
        costs=Costs(
            holding_stock=1.0,
            holding_remnant=0.5,
            holding_item=1.0,
            setup=20.0,
            shortage=10000.0,
        ),
    )


def test_milp_matches_brute_force_on_tiny():
    inst = _tiny_instance()
    model = build_model(inst)
    result = solve(model)
    assert result.status == "optimal"
    assert result.gap == 0.0

    brute = brute_force_optimal_cost(inst, max_pieces=3)
    assert result.objective is not None
    assert abs(result.objective - brute) < 1e-6


def test_demand_is_fully_met_with_no_backlog_on_feasible_instance():
    inst = _tiny_instance()
    result = solve(build_model(inst))
    backlog = [
        (name, value)
        for name, value in result.values.items()
        if name.startswith("b_") and abs(value) > 1e-6
    ]
    assert backlog == []


def test_item_conservation_per_period():
    inst = _tiny_instance()
    result = solve(build_model(inst))
    model = build_model(inst)
    rounded = {k: round(v) for k, v in result.values.items()}

    for t in range(inst.periods):
        for idx, item in enumerate(inst.items):
            produced = 0
            for pname, pattern in model.pattern_by_name.items():
                produced += pattern.counts[idx] * rounded[f"{pname}_t{t}"]
            prior_item = rounded.get(f"Ii_{item.id}_t{t-1}", 0)
            prior_back = rounded.get(f"b_{item.id}_t{t-1}", 0)
            end_item = rounded[f"Ii_{item.id}_t{t}"]
            end_back = rounded[f"b_{item.id}_t{t}"]
            assert produced + prior_item + prior_back == item.demand[t] + end_item + end_back


def test_supply_cap_never_exceeded():
    inst = _tiny_instance()
    result = solve(build_model(inst))
    rounded = {k: round(v) for k, v in result.values.items()}
    for stock in inst.stock:
        for t in range(inst.periods):
            assert rounded[f"q_{stock.id}_t{t}"] <= stock.supply_cap


def test_solve_is_deterministic():
    inst = _tiny_instance()
    first = solve(build_model(inst))
    second = solve(build_model(inst))
    assert first.status == second.status
    assert first.objective == second.objective
    assert first.values == second.values


def test_time_limit_is_respected_and_reports_terminal_status():
    inst = generate_instance(periods=4, items=6, sizes=2, seed=42)
    result = solve(build_model(inst), time_limit_s=1.0)
    assert result.solve_time_s < 10.0  # hard guard: the limit must actually bind
    assert result.status in {"optimal", "feasible", "time_limit"}
    if result.status in {"optimal", "feasible"}:
        assert result.objective is not None
