"""Three baseline strategies and material-utilisation measurement.

The strategies form a single-factor comparison on the *same* instance
(adjacent strategies differ by exactly one modelling factor; note that their
feasible regions are not a nested family because reusable remnants carry an
inventory holding cost whereas scrap does not):

1. ``sequential`` - each period is solved independently as a one-period model
   with remnant reuse disabled, so there is no cross-period inventory or
   backlog carry-over and no remnant feedback at all (cut-then-order practice).
2. ``no_reuse`` - the integrated lot-sizing model is kept (purchase, stock and
   item inventory and backlog across periods), but every leftover is scrap
   (``allow_remnant_reuse=False``).
3. ``full`` - the integrated model with reusable remnants returned to stock.

The only difference between 1 and 2 is temporal coupling; the only difference
between 2 and 3 is remnant reuse. Every reported number is measured locally
from a real :class:`~cslsopt.solve.SolveResult`; nothing is estimated.
"""

from __future__ import annotations

from dataclasses import dataclass

from .instance import Instance
from .model import ModelData, build_model
from .solve import SolveResult, solve

SEQUENTIAL = "sequential"
NO_REUSE = "no_reuse"
FULL = "full"
STRATEGIES = (SEQUENTIAL, NO_REUSE, FULL)

_ROUND_TOL = 1e-9


@dataclass(frozen=True)
class BaselineResult:
    """Outcome of one strategy on one instance.

    ``objective`` / ``gap`` are ``None`` when no feasible incumbent was found;
    ``material_utilisation`` is ``None`` when no stock was purchased (a
    zero-denominator case that cannot occur for a non-trivial demand).
    ``backlog_units`` sums the carried shortage in the returned plan: a large
    value flags a time-budget incumbent that leans on the shortage penalty
    rather than meeting demand on time.
    """

    strategy: str
    status: str
    objective: float | None
    gap: float | None
    solve_time_s: float
    material_utilisation: float | None
    backlog_units: int = 0
    solver: str = "highspy"


def _total_backlog(instance: Instance, values: dict[str, float]) -> int:
    """Total backlog units carried across all items and periods."""
    total = 0
    for item in instance.items:
        for t in range(instance.periods):
            total += int(round(values.get(f"b_{item.id}_t{t}", 0.0)))
    return total


def _with_reuse_flag(instance: Instance, allow_reuse: bool) -> Instance:
    """Return a copy of the instance with the remnant-reuse flag overridden."""
    return instance.model_copy(update={"allow_remnant_reuse": allow_reuse})


def _single_period_instance(instance: Instance, period: int) -> Instance:
    """Project one period onto a standalone one-period, reuse-disabled instance."""
    single = [item.model_copy(update={"demand": [item.demand[period]]}) for item in instance.items]
    return instance.model_copy(
        update={
            "name": f"{instance.name}_t{period}",
            "periods": 1,
            "items": single,
            "allow_remnant_reuse": False,
        }
    )


def _used_material_length(model: ModelData, values: dict[str, float]) -> float:
    """Total length turned into finished items across all cut patterns."""
    item_lengths = [item.length for item in model.instance.items]
    total = 0.0
    for pname, pattern in model.pattern_by_name.items():
        cut = sum(values.get(f"{pname}_t{t}", 0.0) for t in range(model.instance.periods))
        if cut <= _ROUND_TOL:
            continue
        per_parent = sum(c * length for c, length in zip(pattern.counts, item_lengths))
        total += cut * per_parent
    return total


def _purchased_length(instance: Instance, values: dict[str, float]) -> float:
    """Total length of raw stock purchased across all stock types and periods."""
    total = 0.0
    for stock in instance.stock:
        bought = sum(values.get(f"q_{stock.id}_t{t}", 0.0) for t in range(instance.periods))
        total += bought * stock.length
    return total


def material_utilisation(model: ModelData, values: dict[str, float]) -> float | None:
    """Fraction of purchased stock length converted into finished items.

    Kerf and scrap (including non-reusable leftovers) stay in the denominator
    but never enter the numerator, so the measure is conservative and rewards
    both tight patterns and remnant reuse. Returns ``None`` when no stock was
    purchased, since the ratio is then undefined.
    """
    denominator = _purchased_length(model.instance, values)
    if denominator <= _ROUND_TOL:
        return None
    return _used_material_length(model, values) / denominator


def _integrated_baseline(instance: Instance, allow_reuse: bool, time_limit_s: float | None) -> BaselineResult:
    strategy = FULL if allow_reuse else NO_REUSE
    projected = _with_reuse_flag(instance, allow_reuse)
    model = build_model(projected)
    result = solve(model, time_limit_s=time_limit_s)
    utilisation = material_utilisation(model, result.values) if result.is_feasible else None
    backlog = _total_backlog(projected, result.values) if result.is_feasible else 0
    return BaselineResult(
        strategy=strategy,
        status=result.status,
        objective=result.objective,
        gap=result.gap,
        solve_time_s=result.solve_time_s,
        material_utilisation=utilisation,
        backlog_units=backlog,
    )


def _sequential_baseline(instance: Instance, time_limit_s: float | None) -> BaselineResult:
    """Solve each period independently and aggregate the per-period results."""
    total_time = 0.0
    total_objective = 0.0
    total_backlog = 0
    worst_gap: float | None = None
    any_incumbent = False
    all_feasible = True
    used_length = 0.0
    purchased_length = 0.0

    for period in range(instance.periods):
        single = _single_period_instance(instance, period)
        model = build_model(single)
        result = solve(model, time_limit_s=time_limit_s)
        total_time += result.solve_time_s
        if not result.is_feasible:
            all_feasible = False
            continue
        any_incumbent = True
        total_objective += result.objective or 0.0
        total_backlog += _total_backlog(single, result.values)
        if result.gap is not None:
            worst_gap = result.gap if worst_gap is None else max(worst_gap, result.gap)
        used_length += _used_material_length(model, result.values)
        purchased_length += _purchased_length(single, result.values)

    if not any_incumbent:
        return BaselineResult(
            strategy=SEQUENTIAL,
            status="time_limit",
            objective=None,
            gap=None,
            solve_time_s=total_time,
            material_utilisation=None,
        )

    utilisation = used_length / purchased_length if purchased_length > _ROUND_TOL else None
    status = "optimal" if all_feasible and (worst_gap in (None, 0.0)) else "feasible"
    return BaselineResult(
        strategy=SEQUENTIAL,
        status=status,
        objective=total_objective,
        gap=worst_gap,
        solve_time_s=total_time,
        material_utilisation=utilisation,
        backlog_units=total_backlog,
    )


def run_strategy(
    instance: Instance,
    strategy: str,
    time_limit_s: float | None = None,
) -> BaselineResult:
    """Run one baseline strategy and return its measured result."""
    if strategy == SEQUENTIAL:
        return _sequential_baseline(instance, time_limit_s)
    if strategy == NO_REUSE:
        return _integrated_baseline(instance, False, time_limit_s)
    if strategy == FULL:
        return _integrated_baseline(instance, True, time_limit_s)
    raise ValueError(f"unknown strategy {strategy!r}; expected one of {STRATEGIES}")


def run_all_strategies(
    instance: Instance,
    time_limit_s: float | None = None,
) -> list[BaselineResult]:
    """Run all three strategies on one instance, in the canonical order."""
    return [run_strategy(instance, strategy, time_limit_s) for strategy in STRATEGIES]
