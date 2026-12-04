"""End-to-end API tour: build, validate, solve, serialise and cross-check.

Run from the repository root with the project virtual environment::

    .venv/Scripts/python examples/quickstart_tour.py

Unlike ``run_baselines.py`` this script writes nothing into the repository:
the JSON round-trip uses the operating-system temporary directory. It is the
runnable companion to docs/quickstart.md and exercises every public layer -
the validated instance model, pattern enumeration, the HiGHS backend,
canonical JSON I/O, the three benchmark strategies and the brute-force oracle.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cslsopt import (  # noqa: E402
    FULL,
    STRATEGIES,
    Costs,
    CuttingParams,
    Instance,
    ItemDemand,
    StockType,
    __version__,
    brute_force_optimal_cost,
    build_model,
    dump_instance,
    generate_instance,
    load_instance,
    run_strategy,
    solve,
)


def build_demo_instance() -> Instance:
    """The same tiny two-period, one-item case used by the test suite."""
    return Instance(
        name="quickstart_demo",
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


def main() -> None:
    print(f"cslsopt {__version__} - quickstart tour")

    # 1. Hand-built, validated instance.
    instance = build_demo_instance()
    print(f"\n1. instance '{instance.name}': {instance.periods} periods, "
          f"{len(instance.stock)} stock class(es), {len(instance.items)} item(s)")

    # 2. Pattern enumeration and solver-agnostic model.
    model = build_model(instance)
    n_patterns = sum(len(parent.patterns) for parent in model.parents)
    print(f"2. enumerated {n_patterns} cutting pattern(s) across "
          f"{len(model.parents)} parent class(es); "
          f"{len(model.variables)} variables, sense={model.objective_sense}")

    # 3. Solve with HiGHS and inspect the honest status/gap.
    result = solve(model)
    if not result.is_feasible:
        raise RuntimeError(f"demo instance unexpectedly returned status {result.status!r}")
    print(f"3. solved: status={result.status} objective={result.objective:.2f} "
          f"gap={result.gap} time={result.solve_time_s:.4f}s "
          f"decoded_variables={len(result.values)}")

    # 4. Canonical JSON round-trip through a temporary file (repo untouched).
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "demo.json"
        dump_instance(instance, path)
        reloaded = load_instance(path)
        assert reloaded == instance, "JSON round-trip changed the instance"
        print(f"4. JSON round-trip OK in {path.parent.name} "
              f"({path.stat().st_size} bytes, canonical, instance unchanged)")

    # 5. Seed-controlled generator: same seed => identical instance.
    generated = generate_instance(periods=3, items=3, sizes=1, seed=1)
    again = generate_instance(periods=3, items=3, sizes=1, seed=1)
    assert generated == again, "generator is not deterministic for a fixed seed"
    print(f"5. generated '{generated.name}' deterministically "
          f"({len(generated.items)} items, {len(generated.stock)} stock class(es))")

    # 6. Three single-factor benchmark strategies on the same instance.
    print("6. benchmark strategies:")
    for strategy in STRATEGIES:
        outcome = run_strategy(instance, strategy)
        utilisation = (
            "n/a" if outcome.material_utilisation is None
            else f"{outcome.material_utilisation:.4f}"
        )
        print(f"   {strategy:10s} status={outcome.status:9s} "
              f"objective={outcome.objective!s:>8s} gap={outcome.gap!s:>5s} "
              f"utilisation={utilisation} backlog={outcome.backlog_units}")

    # 7. Independent brute-force oracle must agree on this tiny instance.
    oracle = brute_force_optimal_cost(instance, max_pieces=3)
    full = run_strategy(instance, FULL)
    assert full.objective is not None and abs(full.objective - oracle) < 1e-6, (
        f"MILP {full.objective} disagrees with brute force {oracle}"
    )
    print(f"7. correctness check passed: MILP {full.objective:.1f} == "
          f"brute force {oracle:.1f}")


if __name__ == "__main__":
    main()
