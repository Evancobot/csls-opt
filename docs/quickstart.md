# Quickstart

A five-minute path from a clean checkout to a solved integrated
cutting-stock / lot-sizing (CSLS) instance. For the full field reference see
[instance-format.md](instance-format.md); for every public symbol see
[api.md](api.md); the mathematical model is documented in
[design.md](design.md).

## 1. Install

Python 3.11 or newer is required (matching `requires-python`). The HiGHS
solver is pulled in automatically through the `highspy` dependency.

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# POSIX
# source .venv/bin/activate
pip install -e ".[dev]"
```

The `dev` extra adds `pytest`. The optional `figures` extra
(`pip install -e ".[figures]"`) adds Matplotlib and is only needed to
regenerate the manuscript figures.

## 2. Build an instance

An instance is a validated Pydantic object. The example below is the same
two-period, one-item case used by the test suite:

```python
from cslsopt import (
    Costs,
    CuttingParams,
    Instance,
    ItemDemand,
    StockType,
    build_model,
    solve,
)

instance = Instance(
    name="demo",
    periods=2,
    stock=[StockType(id="S1", length=100.0, cost=100.0, supply_cap=10)],
    items=[ItemDemand(id="I1", length=40.0, demand=[1, 1])],
    cutting=CuttingParams(kerf=2.0, pattern_limit=500, min_remnant_length=15.0),
    costs=Costs(
        holding_stock=1.0,
        holding_remnant=0.5,
        holding_item=1.0,
        setup=20.0,
        shortage=10000.0,
    ),
)
```

Alternatively, generate a deterministic instance from a seed:

```python
from cslsopt import generate_instance

instance = generate_instance(periods=3, items=3, sizes=1, seed=1)
```

A given seed always yields the same instance; the generator uses an isolated
`random.Random` stream and never touches global random state.

## 3. Build and solve the model

`build_model` enumerates the cutting patterns and returns a solver-agnostic
`ModelData`; `solve` hands it to the HiGHS backend and decodes the result.

```python
model = build_model(instance)
result = solve(model)

print(result.status)        # "optimal" | "feasible" | "time_limit" | ...
print(result.objective)     # total cost, or None if no incumbent exists
print(result.gap)           # optimality gap, 0.0 when proven optimal
print(result.solve_time_s)  # wall-clock seconds reported by HiGHS
```

Pass a wall-clock budget for large instances; a time limit is reported
honestly rather than silently treated as optimality:

```python
bounded = solve(build_model(instance), time_limit_s=30.0)
```

`result.values` holds the full decoded variable map (purchase quantities,
pattern activations, inventory and backlog) keyed by variable name, ready for
downstream decoding.

## 4. Read and write JSON

Instances use a declarative JSON contract
(`schema/instance.schema.json`). Output is canonical
(two-space indent, sorted keys, LF line endings), so the same instance
serialises to identical bytes on every platform.

```python
from pathlib import Path

from cslsopt import dump_instance, load_instance

path = Path("demo.json")
dump_instance(instance, path)
reloaded = load_instance(path)
```

Bad input raises `InstanceLoadError` whose message names the offending field
path; the writer validates before serialising, so an invalid object can never
reach disk through this API.

## 5. Compare the three strategies

The benchmark layer runs the single-factor three-strategy comparison described
in [design.md](design.md) (section 7): `sequential`, `no_reuse` and `full`.

```python
from cslsopt import STRATEGIES, run_strategy

for strategy in STRATEGIES:
    outcome = run_strategy(instance, strategy)
    print(
        strategy,
        outcome.status,
        outcome.objective,
        outcome.gap,
        outcome.material_utilisation,
        outcome.backlog_units,
    )
```

## 6. Verify correctness against the brute-force oracle

On a deliberately tiny instance, an independent exhaustive solver that shares
no MILP code must return the same optimum:

```python
from cslsopt import FULL, brute_force_optimal_cost, run_strategy

oracle_cost = brute_force_optimal_cost(instance, max_pieces=3)
milp_cost = run_strategy(instance, FULL).objective
assert milp_cost is not None and abs(milp_cost - oracle_cost) < 1e-6
```

The oracle is only tractable for a handful of pieces per period; larger
instances are intentionally beyond its reach.

## 7. Run the bundled examples and tests

```bash
# End-to-end API tour (no files written outside the system temp dir)
python examples/quickstart_tour.py

# Reproduce the benchmark suite (writes data/instances/ and data/baseline.csv)
python examples/run_baselines.py

# Regenerate the 300-dpi manuscript figures (needs the figures extra)
python examples/make_figures.py

# Full test suite, including the brute-force oracle agreement
pytest -q
```
