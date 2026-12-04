# CSLS-Opt

> **Status: core MILP, data pipeline and benchmark suite implemented (v0.4.0).**
> Pattern enumeration, the solver-agnostic integrated cutting-stock / lot-sizing
> model and a HiGHS backend are validated on tiny instances against an
> independent brute-force oracle. A JSON instance contract, seed-controlled
> generator, a reference CSV adapter and a three-strategy benchmark suite
> (sequential / no-reuse / full, with a time-gap stress curve in
> `data/baseline.csv`) are in place. Diagnostics are under active development.
> See the roadmap below.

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

The `dev` extra adds `pytest`. Add the optional `figures` extra
(`pip install -e ".[figures]"`) only if you want to regenerate the manuscript
figures; the runtime dependencies are unchanged.

### Documentation

- [Quickstart](docs/quickstart.md) — install, build, solve, serialise and verify in five minutes.
- [Instance format](docs/instance-format.md) — every JSON field, default and validation rule.
- [API reference](docs/api.md) — all public symbols exported by the `cslsopt` package.
- [Model design](docs/design.md) — mathematical formulation, modelling decisions and measured limitations.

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

Run the self-contained API tour (build, solve, JSON round-trip, three
strategies and the brute-force check; writes only into the system temp dir):

```bash
python examples/quickstart_tour.py
```

Reproduce the benchmark suite (regenerates `data/instances/` and
`data/baseline.csv`, fixed seeds):

```bash
python examples/run_baselines.py
```

## 5. Input format

In-memory instances are validated Pydantic objects (`cslsopt.instance`). The
declarative JSON contract lives in `schema/instance.schema.json`, with a
minimal worked example at `schema/example_minimal.json`; `cslsopt.io_json`
reads/writes validated instances and reports the offending field path on bad
input. The minimum reusable remnant length is an instance-level parameter, not
a hard-coded constant.

Domain data enters through replaceable adapters. A reference adapter for
shipyard steel-plate CSV exports is included under `adapters/`; it reads a
stock CSV and a per-period demand CSV and builds a standard `Instance`, so a
new application needs only a new adapter, not a new model.

## 6. Output

A `SolveResult` carries status, objective value, optimality gap, solve time and
the full variable map for decoding. The benchmark runner produces
`data/baseline.csv` across three single-factor strategies (sequential, integrated
without remnant reuse, full integrated model) and a time/gap stress curve;
every status and gap is reported honestly, including time limits with no
incumbent. Further diagnostics (infeasibility cause, shadow prices) are planned.

## 7. How to cite

A `CITATION.cff` and a Zenodo archive DOI will be provided at the first tagged
public release.

## 8. License and contact

Licensed under the Apache License 2.0; see [LICENSE](LICENSE).
Maintainer: Evan Owens.

## Planned architecture

```
schema/     declarative instance contract (JSON Schema) + minimal example
src/cslsopt/  instance / model / brute / solve / io_json / generator / baselines
adapters/   domain CSV -> standard instance (replaceable reference plugins)
tests/      pytest, including brute-force oracle on tiny instances
examples/   quickstart tour, benchmark runner and figure generator
docs/       quickstart, instance-format, API reference and model design
data/       benchmark instances and baseline results
paper/      companion SoftwareX manuscript (Markdown + elsarticle LaTeX)
```

## Roadmap

- [x] MILP model builder (cutting-stock + lot-sizing coupling, remnant reuse)
- [x] HiGHS backend behind a solver-agnostic interface
- [x] Independent brute-force oracle and conservation / determinism tests
- [x] JSON instance contract, validated reader/writer and seed-controlled generator
- [x] Reference domain CSV adapter (shipyard steel-plate example)
- [x] Tiny / standard / stress benchmark suite with baseline table
- [ ] Additional backends (CBC / Gurobi) behind the same interface
- [ ] Diagnostics: gap, IIS, shadow prices
- [ ] Clean-environment reproducibility and tagged release with Zenodo DOI
