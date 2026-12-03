"""Seed-controlled parametric instance generator.

The generator produces valid :class:`Instance` objects from compact parameters
and uses an isolated :class:`random.Random` stream, so a given seed always
yields the same instance and the same serialised bytes. It does not touch the
global random state or any wall-clock value.
"""

from __future__ import annotations

import random

from .instance import Costs, CuttingParams, Instance, ItemDemand, StockType


class GeneratorError(ValueError):
    """Raised when generator parameters are inconsistent."""


def generate_instance(
    *,
    periods: int,
    items: int,
    sizes: int,
    seed: int,
    demand_mean: float = 5.0,
    demand_cv: float = 0.3,
    item_length_min: float = 20.0,
    item_length_max: float = 80.0,
    length_step: float = 5.0,
    stock_length_base: float = 120.0,
    stock_cost_per_length: float = 1.0,
    kerf: float = 2.0,
    remnant_rate: float = 0.25,
    holding_item: float = 1.0,
    setup: float = 20.0,
    shortage: float = 10000.0,
    supply_factor: int = 8,
) -> Instance:
    """Build one deterministic instance.

    Parameters mirror the planned CLI flags:
        periods      number of planning periods T;
        items        number of demanded item types;
        sizes        number of purchasable stock length classes;
        seed         integer RNG seed (isolated stream, no global state);
        demand_cv    coefficient of variation of per-period demand;
        length_step  grid spacing for item lengths. Lengths are quantised onto
                     this coarse grid so distinct remnant lengths stay few,
                     keeping exhaustive pattern enumeration tractable;
        remnant_rate fraction of the shortest stock used as the reusable
                     remnant threshold (scales min_remnant_length).
    """
    if periods < 1 or items < 1 or sizes < 1:
        raise GeneratorError("periods, items and sizes must each be >= 1")
    if not 0.0 <= demand_cv <= 2.0:
        raise GeneratorError("demand_cv must lie in [0, 2]")
    if not 0.0 <= remnant_rate < 1.0:
        raise GeneratorError("remnant_rate must lie in [0, 1)")
    if item_length_min >= item_length_max:
        raise GeneratorError("item_length_min must be < item_length_max")
    if length_step <= 0:
        raise GeneratorError("length_step must be > 0")

    rng = random.Random(seed)
    name = f"gen_p{periods}_i{items}_s{sizes}_seed{seed}"

    # Quantised, well-separated item lengths on a coarse grid -> few distinct
    # remnant lengths and therefore a tractable enumerated pattern set.
    grid: list[float] = []
    value = item_length_min
    while value <= item_length_max + 1e-9:
        grid.append(round(value, 6))
        value += length_step
    if len(grid) < items:
        raise GeneratorError(
            f"length_step too large: only {len(grid)} grid points for {items} items"
        )
    item_lengths = sorted(rng.sample(grid, items))

    demand_sigma = demand_mean * demand_cv
    item_demands: list[ItemDemand] = []
    for idx, length in enumerate(item_lengths):
        series = []
        for _ in range(periods):
            value = round(rng.gauss(demand_mean, demand_sigma))
            series.append(max(0, value))
        item_demands.append(ItemDemand(id=f"I{idx + 1}", length=length, demand=series))

    # Distinct, ascending stock lengths, all longer than the longest item.
    longest_item = max(item_lengths)
    stock_types: list[StockType] = []
    used_lengths: set[float] = set()
    idx = 0
    while len(stock_types) < sizes:
        multiplier = 1.0 + 0.25 * idx
        length = round(stock_length_base * multiplier, 4)
        idx += 1
        if length <= longest_item or length in used_lengths:
            continue
        used_lengths.add(length)
        cap = max(1, round(demand_mean * supply_factor))
        cost = round(length * stock_cost_per_length, 4)
        stock_types.append(
            StockType(id=f"S{len(stock_types) + 1}", length=length, cost=cost, supply_cap=cap)
        )

    shortest_stock = min(s.length for s in stock_types)
    cutting = CuttingParams(
        kerf=kerf,
        pattern_limit=5000,
        min_remnant_length=round(shortest_stock * remnant_rate, 4),
    )
    costs = Costs(
        holding_stock=round(holding_item * 1.0, 4),
        holding_remnant=round(holding_item * 0.5, 4),
        holding_item=holding_item,
        setup=setup,
        shortage=shortage,
    )

    return Instance(
        name=name,
        periods=periods,
        stock=stock_types,
        items=item_demands,
        cutting=cutting,
        costs=costs,
        allow_remnant_reuse=True,
    )
