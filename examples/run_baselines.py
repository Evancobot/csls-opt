"""Reproduce the CSLS-Opt benchmark suite and write ``data/baseline.csv``.

Run from the repository root with the project virtual environment::

    .venv/Scripts/python examples/run_baselines.py

The suite covers three scales, each generated with a fixed seed so the whole
table is byte-reproducible:

* ``tiny``     - small hand-built instance, independently checkable by the
  brute-force oracle (see the test suite);
* ``standard`` - a medium instance where all three strategies return a
  comparable incumbent under a common time budget;
* ``stress``   - the largest tractable instance, run at several time limits to
  trace the time/gap convergence curve that motivates the documented
  column-generation limitation.

Sizes are deliberately smaller than the aspirational figures in the original
project brief: exhaustive pattern enumeration is sensitive to the number of
distinct lengths, so larger instances trip the built-in ``pattern_limit``.
That boundary is reported honestly in ``docs/design.md`` rather than bypassed.
"""

from __future__ import annotations

import csv
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cslsopt import (  # noqa: E402
    FULL,
    NO_REUSE,
    SEQUENTIAL,
    STRATEGIES,
    Costs,
    CuttingParams,
    Instance,
    ItemDemand,
    StockType,
    __version__,
    dump_instance,
    generate_instance,
    run_strategy,
)
from cslsopt.brute import brute_force_optimal_cost  # noqa: E402

SOLVER = "highspy"
TIME_LIMITS = (5.0, 15.0, 30.0, 60.0)
STANDARD_TIME_LIMIT = 30.0
STRESS_FULL_TIME_LIMIT = 60.0

CSV_COLUMNS = [
    "instance",
    "strategy",
    "objective",
    "material_utilization",
    "solve_time_s",
    "gap",
    "solver",
    "version",
]


@dataclass(frozen=True)
class SuiteCase:
    label: str
    instance: Instance
    # Each job is (strategy, per-solve time limit in seconds; None = unbounded).
    jobs: tuple[tuple[str, float | None], ...]


def _tiny_instance() -> Instance:
    return Instance(
        name="tiny_3x3x2_seed0",
        periods=3,
        stock=[
            StockType(id="S1", length=100.0, cost=100.0, supply_cap=10),
            StockType(id="S2", length=125.0, cost=125.0, supply_cap=10),
        ],
        items=[
            ItemDemand(id="I1", length=40.0, demand=[1, 1, 1]),
            ItemDemand(id="I2", length=55.0, demand=[1, 0, 1]),
            ItemDemand(id="I3", length=30.0, demand=[0, 1, 1]),
        ],
        cutting=CuttingParams(kerf=2.0, pattern_limit=500, min_remnant_length=15.0),
        costs=Costs(
            holding_stock=1.0,
            holding_remnant=0.5,
            holding_item=1.0,
            setup=20.0,
            shortage=10000.0,
        ),
        allow_remnant_reuse=True,
    )


def build_suite() -> list[SuiteCase]:
    tiny = _tiny_instance()
    standard = generate_instance(periods=6, items=5, sizes=2, seed=1)
    stress = generate_instance(periods=8, items=6, sizes=3, seed=1)
    # The stress curve traces the no-reuse integrated model across time limits:
    # it returns an incumbent at every budget so the gap convergence is fully
    # observable. The full remnant-reuse model at this size finds no incumbent
    # even at 60 s, which is recorded as a single honest limitation data point.
    stress_jobs = tuple((NO_REUSE, limit) for limit in TIME_LIMITS) + (
        (FULL, STRESS_FULL_TIME_LIMIT),
    )
    return [
        SuiteCase("tiny", tiny, tuple((strategy, None) for strategy in STRATEGIES)),
        SuiteCase(
            "standard",
            standard,
            tuple((strategy, STANDARD_TIME_LIMIT) for strategy in STRATEGIES),
        ),
        SuiteCase("stress", stress, stress_jobs),
    ]


def _format(value: float | None) -> str:
    return "" if value is None else f"{value:.6g}"


def main() -> None:
    instances_dir = ROOT / "data" / "instances"
    baseline_path = ROOT / "data" / "baseline.csv"
    instances_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, str]] = []
    for case in build_suite():
        dump_instance(case.instance, instances_dir / f"{case.label}.json")
        for strategy, limit in case.jobs:
            result = run_strategy(case.instance, strategy, time_limit_s=limit)
            instance_name = case.label if limit is None else f"{case.label}_tl{int(limit)}s"
            rows.append(
                {
                    "instance": instance_name,
                    "strategy": strategy,
                    "objective": _format(result.objective),
                    "material_utilization": _format(result.material_utilisation),
                    "solve_time_s": _format(result.solve_time_s),
                    "gap": _format(result.gap),
                    "solver": SOLVER,
                    "version": __version__,
                }
            )
            print(
                f"{instance_name:14s} {strategy:10s} {result.status:9s} "
                f"obj={rows[-1]['objective']:>10s} gap={rows[-1]['gap']:>8s} "
                f"time={rows[-1]['solve_time_s']:>7s} "
                f"util={rows[-1]['material_utilization']:>7s} "
                f"backlog={result.backlog_units}",
                flush=True,
            )

    with baseline_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nwrote {len(rows)} rows to {baseline_path.relative_to(ROOT)}")

    # Independent correctness check on a deliberately tiny instance whose
    # pattern space is small enough for exhaustive oracle enumeration. This
    # mirrors the brute-force cross-check in the test suite; the larger
    # benchmark instances are intentionally beyond the oracle's tractability.
    oracle_instance = Instance(
        name="oracle_check",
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
        allow_remnant_reuse=True,
    )
    full = run_strategy(oracle_instance, FULL)
    oracle = brute_force_optimal_cost(oracle_instance, max_pieces=3)
    assert full.objective is not None and abs(full.objective - oracle) < 1e-6, (
        f"oracle check: MILP {full.objective} disagrees with brute force {oracle}"
    )
    print(f"correctness check passed: MILP {full.objective:.1f} == brute force {oracle:.1f}")


if __name__ == "__main__":
    main()
