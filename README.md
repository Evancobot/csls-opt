# CSLS-Opt

> **Status: core MILP implemented (v0.2.0).** Pattern enumeration, the
> solver-agnostic integrated cutting-stock / lot-sizing model and a HiGHS
> backend are in place, validated on tiny instances against an independent
> brute-force oracle. JSON I/O, the benchmark suite and diagnostics are under
> active development. See the roadmap below.

## 1. What is this?

CSLS-Opt is an open-source modelling toolkit for the **integrated cutting-stock
and lot-sizing (CSLS) problem**, in which multi-period demand for items must be
met from multi-size stock, and cutting patterns determine both material yield
and the reusable remnants returned to inventory.

## 2. What problem does it solve?

Most open-source cutting-stock tools are single-period and ignore replenishment;
most lot-sizing libraries do not model cutting loss and remnant reuse. Treating
the two separately under-estimates material utilisation, because a cutting
pattern produces remnants that feed later periods. CSLS-Opt couples both sides
in one reproducible model.

## 3. Install

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   POSIX: source .venv/bin/activate
pip install -e ".[dev]"
```

## 4. Run

The Python API is the current entry point (a CLI ships with the next milestone):

```python
from cslsopt import Instance, StockType, ItemDemand, CuttingParams, Costs, build_model, solve

instance = Instance(
    name="demo",
    periods=2,
    stock=[StockType(id="S1", length=100.0, cost=100.0, supply_cap=10)],
    items=[ItemDemand(id="I1", length=40.0, demand=[1, 1])],
    cutting=CuttingParams(kerf=2.0, pattern_limit=500, min_remnant_length=15.0),
    costs=Costs(holding_stock=1.0, holding_remnant=0.5,
                holding_item=1.0, setup=20.0, shortage=10000.0),
)
result = solve(build_model(instance))
print(result.status, result.objective, result.gap)
```

Run the tests, including the brute-force oracle agreement:

```bash
pytest -q
```

## 5. Input format

In-memory instances are validated Pydantic objects (`cslsopt.instance`). A
declarative JSON contract, reader/writer and parametric generator are planned
under `schema/` and `io/`. The minimum reusable remnant length is an
instance-level parameter, not a hard-coded constant.

## 6. Output

A `SolveResult` carries status, objective value, optimality gap, solve time and
the full variable map for decoding. A benchmark table (`data/baseline.csv`) and
diagnostic report (gap, infeasibility cause, shadow prices) are planned.

## 7. How to cite

A `CITATION.cff` and a Zenodo archive DOI will be provided at the first tagged
public release.

## 8. License and contact

Licensed under the Apache License 2.0; see [LICENSE](LICENSE).
Maintainer: Evan Owens.

## Planned architecture

```
schema/     declarative instance contract (JSON Schema)
io/         reader / writer with field-level validation
generator/  parametric, seed-controlled instance generator
adapters/   domain data -> standard instance (replaceable plugins)
src/cslsopt/  instance / model / brute / solve / diagnose / cli
tests/      pytest, including brute-force oracle on tiny instances
data/       benchmark instances and baseline results
paper/      companion SoftwareX manuscript
```

## Roadmap

- [x] MILP model builder (cutting-stock + lot-sizing coupling, remnant reuse)
- [x] HiGHS backend behind a solver-agnostic interface
- [x] Independent brute-force oracle and conservation / determinism tests
- [x] JSON instance contract, validated reader/writer and seed-controlled generator
- [ ] Additional backends (CBC / Gurobi) behind the same interface
- [ ] Tiny / standard / stress benchmark suite with baseline table
- [ ] Diagnostics: gap, IIS, shadow prices
- [ ] Clean-environment reproducibility and tagged release with Zenodo DOI
