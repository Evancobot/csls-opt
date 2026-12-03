# CSLS-Opt

> **Status: scaffolding.** The repository layout, license and instance contract
> are in place; the MILP model builder, solver adapter and benchmark suite are
> under active development and not yet released. See the roadmap below.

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
pip install -r requirements.txt
pip install -e .
```

## 4. Run

```bash
csls-opt solve --instance data/instances/example_minimal.json
```

(A working solver entry point will be provided with the first release.)

## 5. Input format

A declarative JSON instance describes periods, item demand, stock sizes, cutting
parameters and costs. See `schema/instance.schema.json` and
`schema/example_minimal.json` (to be added).

## 6. Output

A result table with objective value, material utilisation, solve time and
optimality gap, plus a diagnostic report (gap, infeasibility cause, constraint
shadow prices). See `data/baseline.csv` (to be generated).

## 7. How to cite

A `CITATION.cff` and a Zenodo archive DOI will be provided at the first tagged
release (v0.1.0).

## 8. License and contact

Licensed under the Apache License 2.0; see [LICENSE](LICENSE).
Maintainer: Evan Hsu.

## Planned architecture

```
schema/     declarative instance contract (JSON Schema)
io/         reader / writer with field-level validation
generator/  parametric, seed-controlled instance generator
adapters/   domain data -> standard instance (replaceable plugins)
src/cslsopt/  model / solve / diagnose / cli
tests/      pytest, including brute-force oracle on tiny instances
data/       benchmark instances and baseline results
paper/      companion SoftwareX manuscript
```

## Roadmap

- [ ] MILP model builder (cutting-stock + lot-sizing coupling, remnant reuse)
- [ ] Solver-agnostic interface (HiGHS / CBC / Gurobi)
- [ ] Instance schema, reader/writer and parametric generator
- [ ] Tiny / standard / stress benchmark suite with baseline table
- [ ] Diagnostics: gap, IIS, shadow prices
- [ ] Clean-environment reproducibility and tagged release with Zenodo DOI
