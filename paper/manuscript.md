# CSLS-Opt: an open-source modelling toolkit and benchmark suite for integrated cutting-stock and lot-sizing

> Working manuscript for SoftwareX. Target length ≤ 3000 words (Tables and References excluded).
> All quantitative claims are produced by the committed benchmark runner (`examples/run_baselines.py`)
> and stored in `data/baseline.csv`; they are reproduced locally with fixed seeds, never estimated.
> Figures are generated from measured data by `examples/make_figures.py` (vector PDF plus 300-dpi PNG in
> `paper/figures/`; Figure 1 is a structural diagram with no data). References [1]–[23]
> have been verified item-by-item against Crossref/publisher records (every entry carries a DOI).

## Abstract

We present CSLS-Opt, an open-source Python toolkit for the integrated cutting-stock and lot-sizing problem, in which multi-period demand for items must be met from multi-size stock and each cutting decision jointly determines material yield and the reusable remnants returned to inventory. The toolkit separates instance description, model construction, and solution behind data-only interfaces, so the same instance can be solved by different mixed-integer programming backends and reused across studies without changing data. It provides a declarative JSON instance format with a schema, a seed-controlled instance generator, an independent brute-force oracle for verification, and a three-strategy benchmark suite spanning small verifiable cases to larger stress cases. Baseline results on the bundled instances show that the integrated model lowers material consumption relative to a sequential cutting-then-ordering practice, at a computational cost that grows with the number of distinct lengths, and the toolkit reports solver status and optimality gap honestly rather than asserting optimality. CSLS-Opt targets researchers who need reproducible experiments on yield-aware lot sizing and practitioners in steel, panel, glass, and garment cutting who need auditable plans.

## 1. Motivation and significance

Cutting-stock problems and lot-sizing problems have largely been studied in isolation. A cutting-stock model decides how stock pieces are partitioned into demanded items, typically within a single period and without modelling replenishment; the classical lineage runs from Kantorovich and the Gilmore–Gomory column-generation studies through modern exact-method reviews and problem typologies [1–7]. A lot-sizing model decides how much to order and hold across periods, a field anchored by the Wagner–Whitin and Manne economic-lot-size formulations and surveyed across capacitated and scheduling extensions [8–14], but it treats the production or procurement activity as an abstract quantity and does not represent cutting loss or the leftovers that cutting creates. Solving the two sides separately under-estimates material utilisation, because a cutting pattern determines both the items produced and a remnant, and that remnant is an asset available in later periods. The feedback from cutting back into inventory is exactly the coupling that a decoupled workflow cannot see.

Joint cutting-stock and lot-sizing formulations do exist in the literature, spanning early integrated proposals, one- and two-dimensional models, and explicit treatment of usable leftovers [15–20], yet most contributions remain at the model or algorithm level. When researchers each implement their own formulation, experiments are hard to reproduce, instances differ between papers, and reported results are not directly comparable. What is missing is not another bespoke solver but reusable, inspectable infrastructure: a common instance contract, a transparent model builder, and a shared benchmark on which alternative strategies can be measured on identical data.

Existing open-source tooling leaves the gap open on both sides. Cutting-stock libraries and column-generation codes are predominantly single-period and ignore multi-period replenishment, inventory, and backlog. Lot-sizing libraries model ordering and holding over a horizon but contain no representation of saw kerf, cutting patterns, or reusable remnants, so material yield is invisible. A practitioner who needs both must assemble an ad hoc pipeline with no standard format and no verification path.

CSLS-Opt contributes three things to close this gap. (i) A declarative modelling toolkit that couples cutting and lot sizing in one solver-agnostic formulation, with remnant reuse expressed as a switchable instance parameter rather than a separate code path. (ii) A parameterised, seed-controlled instance generator together with a schema-validated JSON format, so experiments are reproducible byte-for-byte and a new application is added through a replaceable data adapter rather than a new model. (iii) A reproducible benchmark that, for the first time in a single open package, compares three single-factor strategies on the same instances and records cost, measured material utilisation, solve time, status, and optimality gap. The contribution is therefore a reproducible experimental platform and a first cross-strategy baseline, not a new solution algorithm.

## 2. Software description

### 2.1 Software architecture

CSLS-Opt is a Python package (`cslsopt`) organised in three layers that communicate only through plain data structures. The *instance layer* defines a validated Pydantic data model, a JSON Schema (draft-07) contract, canonical reader and writer functions, and a deterministic generator using an isolated random-number stream. The *model layer* enumerates feasible cutting patterns by depth-first search, discovers the reachable reusable-remnant length classes, and builds the variables, constraints, and objective into a solver-neutral container; it never imports a solver and never reads a wall clock. The *solution layer* adapts that neutral model to a concrete backend. A HiGHS backend is currently implemented through its dual-revised-simplex-based open-source solver [21], while the boundary is deliberately narrow so alternative mixed-integer backends, such as the constraint-integer-programming engine described by Achterberg [22], can be added without touching the model.

Layering is the technical basis for reuse. Because the model layer consumes only the validated instance object and emits only a neutral model, the same instance can be built once and solved under different backends or strategy flags, and because serialisation is canonical and key-sorted, an instance written on one platform is byte-identical when read on another. An independent brute-force module re-implements the problem without reusing any model-building code, giving an external oracle for element-wise verification of tiny cases. A reference data-adapter module sits outside the package namespace and maps an external industry export to the standard instance, illustrating the extension point; the shipped example adapter maps shipyard steel-plate data and is confined to that single replaceable module. The implementation builds on the standard scientific-Python stack: Pydantic for data validation, NumPy [23] for the solver adapter's array handling, and HiGHS as the optimisation backend.

![Figure 1. Three-layer architecture of the cslsopt package.](figures/figure1_architecture.png)

**Figure 1.** Three-layer architecture. The instance layer (validated Pydantic model, JSON Schema contract, canonical reader/writer, deterministic generator and a replaceable data adapter) passes plain data into the solver-neutral model layer (cutting-pattern enumeration, reusable-remnant length classes and a neutral MILP container), which the solution layer adapts to the HiGHS backend and drives through the benchmark runner. Adjacent layers exchange only plain data structures, never solver objects.

### 2.2 Software functionalities

- **Declarative, validated instances.** All data—stock types, per-period item demand, kerf, the minimum reusable-remnant threshold, and cost coefficients—are described as data and validated field-by-field, with the offending field path reported on bad input. Changing the data never requires changing model code.
- **Switchable remnant reuse.** Whether leftovers return to inventory is a single boolean instance parameter. Turning it off makes every remnant scrap while preserving the full lot-sizing coupling, which enables a clean single-factor comparison rather than a duplicated model.
- **Solver-agnostic model, concrete HiGHS backend.** The neutral model isolates formulation from backend. HiGHS is bundled through `highspy`; the narrow interface is the designed extension point for other mixed-integer backends, which are not yet implemented.
- **Deterministic instance generation.** Item lengths are quantised onto a coarse grid and an isolated RNG stream is used, so a fixed seed produces an identical instance, and exhaustive pattern growth is kept under a built-in safety limit rather than failing silently.
- **Independent verification oracle.** A self-contained brute-force enumerator solves tiny instances without sharing code with the MILP, so agreement between the two validates the formulation itself rather than its internal consistency.
- **Reproducible batch benchmarking.** One runner generates the suite, writes source instances and a single CSV of measured cost, utilisation, solve time, status, and gap, and performs the brute-force cross-check, making the paper's tables regenerable from one command.

### 2.3 Sample usage

The end-to-end path from an instance to a measured result uses the public API directly:

```python
from cslsopt import Instance, StockType, ItemDemand, CuttingParams, Costs, build_model, solve

instance = Instance(
    name="demo", periods=2,
    stock=[StockType(id="S1", length=100.0, cost=100.0, supply_cap=10)],
    items=[ItemDemand(id="I1", length=40.0, demand=[1, 1])],
    cutting=CuttingParams(kerf=2.0, pattern_limit=500, min_remnant_length=15.0),
    costs=Costs(holding_stock=1.0, holding_remnant=0.5,
                holding_item=1.0, setup=20.0, shortage=10000.0),
)
result = solve(build_model(instance))
print(result.status, result.objective, result.gap)
```

The full three-strategy benchmark, including instance generation, JSON export, the time/gap stress runs, and the brute-force check, is regenerated from the repository root with a single command, `python examples/run_baselines.py`, which writes `data/baseline.csv`.

## 3. Illustrative examples

The benchmark applies three strategies to identical instances, differing by one modelling factor at each step. *Sequential* decomposes the horizon into independent one-period models with remnant reuse disabled, so there is neither cross-period carry-over nor any remnant feedback, representing manual cutting-then-ordering practice. *No-reuse* keeps the integrated lot-sizing model—ordering, stock and item inventory, backlog, and setups across periods—but treats every leftover as scrap; the only change from sequential is temporal coupling. *Full* enables reusable remnants; the only change from no-reuse is remnant reuse. The cost ordering is therefore not guaranteed to be monotone: unlike scrap, a reusable remnant has no discard option and is carried in inventory, so the full model incurs a remnant-holding charge that the scrap model does not. On the tiny instance this adds one cost unit (371 versus 370), which is reported as measured rather than hidden; the reliable monotone quantity is material utilisation, which reuse never lowers, while the large cost saving in the benchmark comes from the temporal coupling that separates sequential from the two integrated strategies.

Material utilisation is measured, never estimated, as the length turned into finished items divided by the total length of stock purchased; kerf and scrap remain in the denominator, making the measure conservative. A result also reports the number of backlogged units, which makes time-limited solutions transparent: an incumbent found early can still lean on the high shortage penalty.

Three scales are used. The *tiny* instance (3 periods × 3 items × 2 stock sizes; 68 patterns, 507 variables) is small enough for exhaustive verification; an even smaller two-period/two-item case is cross-checked element-wise against the brute-force oracle, which it matches exactly. The *standard* instance (6 × 5 × 2; 429 patterns, 5,490 variables) supports the three-strategy comparison under a 30-second per-solve budget. The *stress* instance (8 × 6 × 3; 1,284 patterns, 21,248 variables) traces time/gap convergence. These sizes are deliberately smaller than aspirational figures: exhaustive enumeration is driven by the number of distinct lengths rather than the number of periods, and a built-in pattern limit guards against unbounded growth.

**Table 1.** Three-strategy results on tiny (unbounded solve) and standard (30 s budget). All values are measured locally with HiGHS 1.16.

| Instance | Strategy | Status | Objective | Gap | Solve time (s) | Material utilisation |
|---|---|---|---:|---:|---:|---:|
| tiny | sequential | optimal | 480 | 0 | 0.065 | 0.7250 |
| tiny | no-reuse | optimal | 370 | 0 | 0.052 | 0.8923 |
| tiny | full | optimal | 371 | 0 | 1.305 | 0.8923 |
| standard | sequential | optimal | 8,431 | 0 | 2.49 | 0.9208 |
| standard | no-reuse | optimal | 8,074 | 0 | 13.60 | 0.9353 |
| standard | full | feasible | 8,145 | 0.0614 | 30.28 | 0.9766 |

On tiny, the integrated plans (370–371) clearly beat the myopic sequential plan (480), which also wastes the most material. On standard, the full model reaches the highest utilisation (0.9766) but, because remnant flows add variables and routing decisions, does not prove optimality within 30 seconds; a gap is reported rather than assumed away.

![Figure 2. Measured material utilisation of the three strategies.](figures/figure2_utilisation.png)

**Figure 2.** Measured material utilisation of the three strategies on the tiny and standard instances. The full model reaches the highest utilisation on standard (0.9766) but terminates as a feasible solution with gap 0.0614 within the 30 s budget; every other bar is proven optimal. All values are parsed directly from `data/baseline.csv`.

**Table 2.** Stress time/gap convergence on the 8 × 6 × 3 instance (integrated no-reuse unless noted). An empty objective means no incumbent was found within the budget.

| Time limit (s) | Strategy | Status | Objective | Gap | Utilisation | Backlog units |
|---:|---|---|---:|---:|---:|---:|
| 5 | no-reuse | feasible | 611,992 | 0.9802 | 0.6004 | 60 |
| 15 | no-reuse | feasible | 611,992 | 0.9802 | 0.6004 | 60 |
| 30 | no-reuse | feasible | 12,574 | 0.0261 | 0.9610 | 0 |
| 60 | no-reuse | feasible | 12,500 | 0.0183 | 0.9610 | 0 |
| 60 | full | time-limit | — | — | — | — |

The early incumbents lean on the high shortage penalty—sixty backlogged units, an inflated objective, and low utilisation—until the solver escapes that region near 30 seconds, after which the gap keeps shrinking. The full remnant-reuse model at this size finds no incumbent even at 60 seconds. Both observations are repeatable evidence for the scalability limitation discussed next, which is why the suite reports status, gap, and backlog instead of a single best-looking number.

![Figure 3. Stress time/gap convergence with material utilisation and backlog.](figures/figure3_stress_gap.png)

**Figure 3.** Time/gap convergence of the no-reuse strategy on the 8 × 6 × 3 stress instance over the 5–60 s budgets (optimality gap, left axis) together with measured material utilisation (right axis). Early incumbents carry 60 backlogged units at a gap of 0.9802 until the solver escapes that region near 30 s, after which the gap falls to 0.0183. The full remnant-reuse model returns no incumbent even at 60 s and therefore has no plottable point (Table 2).

## 4. Impact

CSLS-Opt is designed around concrete reuse scenarios rather than a generic claim of improved efficiency. Operations-researchers studying lot sizing with material yield gain a ready test bed that already includes remnant reuse, a verified formulation, and a deterministic instance generator, so a new algorithm or heuristic can be benchmarked against an open baseline on identical inputs instead of a private, undocumented one.

Practitioners in steel and structural-steel fabrication, where plate utilisation maps directly onto material spend, obtain an auditable plan in which every purchased plate, cut pattern, held remnant, and backlogged item is an explicit decision variable. Furniture panel and flat-glass cutting are structurally identical one-dimensional or simplified-rectangular problems and require only a change of units. Apparel marker making shares the same width-constrained nesting logic at the level modelled here, and the conservative utilisation measure transfers unchanged. In each setting the deliverable is not a black-box answer but a plan whose quantities can be checked for conservation.

For teaching, the tiny instance is small enough to solve by hand and is independently confirmed by brute force, so it can be used in a classroom to demonstrate why decoupled cutting and ordering leave value on the table and how an integrated formulation recovers it.

The central reuse guarantee is testable rather than rhetorical. Because the instance format is both solver-independent and domain-independent, a new application requires only a new adapter that maps its source data onto the validated instance, not a new model. The shipped reference adapter demonstrates this boundary: domain-specific field names are confined to a single replaceable module outside the package, while the model and benchmark remain generic. Lowering the cost of adding a sector is how a single toolkit becomes a shared platform rather than another internal tool.

## 5. Limitations and future work

Three limitations are reported honestly, two of which are demonstrated by the benchmark rather than merely asserted. First, the toolkit uses a single explicit mixed-integer formulation with patterns enumerated a priori and no column generation. The stress results show the consequence directly: beyond a modest number of distinct lengths, solve time rises sharply and the full remnant-reuse model fails to return an incumbent at 60 seconds, while the no-reuse model still carries a positive gap. Column generation and decomposition, or an additional commercial backend, are the natural next steps and would extend reach to the larger instances that currently trip the built-in pattern limit.

Second, demand is deterministic. Stochastic demand, lead-time variability, and service-level constraints are not modelled; backlog is represented through a high shortage penalty rather than uncertainty. Extending the instance contract and formulation to scenario-based stochastic or robust optimisation is planned. Third, remnant reuse is supported only for one-dimensional and simplified-rectangular cutting; irregular two-dimensional nesting is out of scope. On the engineering side, additional solver backends and richer diagnostics are reserved for future releases, with the solver-agnostic interface already in place to accommodate them.

## 6. Conclusions

CSLS-Opt couples cutting-stock and lot-sizing decisions in a transparent, solver-agnostic open-source toolkit and pairs the formulation with a reproducible instance contract, a verification oracle, and a three-strategy benchmark. The bundled results make two points that an isolated solver cannot: integrated planning measurably reduces material waste compared with sequential practice, and the limits of exhaustive enumeration are visible as honest status and gap values rather than hidden. By making a new sector a matter of writing an adapter rather than a model, the toolkit is intended as a shared platform for reproducible yield-aware lot-sizing research and for auditable industrial cutting plans.

## Acknowledgements

No acknowledgements to declare. This work was conducted independently without institutional support.

## Declaration of competing interest

The author declares that they have no known competing financial interests or personal relationships that could have appeared to influence the work reported in this paper.

## Funding

This research did not receive any specific grant from funding agencies in the public, commercial, or not-for-profit sectors.

## Data and code availability

The software, benchmark instances, measured results, and scripts used to generate the figures are publicly available in the GitHub repository <https://github.com/Evancobot/csls-opt> (directories `src/`, `data/`, and `examples/`). The released version described in this paper (v0.4.1) is permanently archived as a reproducible capsule on Zenodo at <https://doi.org/10.5281/zenodo.24821454>, under the concept DOI <https://doi.org/10.5281/zenodo.24817283>. All benchmark numbers in the tables are produced from the committed data file `data/baseline.csv` and can be regenerated with the fixed-seed scripts in the same repository.

## CRediT authorship contribution statement

**Evan Owens**: Conceptualization, Methodology, Software, Validation, Formal analysis, Investigation, Resources, Data curation, Writing – original draft, Writing – review & editing, Visualization, Project administration.

## Declaration of generative AI use in the writing process

During the preparation of this work the author did not use any generative artificial intelligence or AI-assisted technologies for writing, analysis, or code generation.

## Code metadata

| Code metadata label | Description |
|---|---|
| C1 Current code version | v0.4.1 |
| C2 Permanent link to code/repository used for this code version | <https://github.com/Evancobot/csls-opt/tree/v0.4.1> |
| C3 Permanent link to Reproducible Capsule | <https://doi.org/10.5281/zenodo.24821454> |
| C4 Legal Code License | Apache License 2.0 (SPDX: Apache-2.0) |
| C5 Code versioning system used | Git |
| C6 Software code languages, tools, and services used | Python (≥3.11); HiGHS via `highspy`; Pydantic; pandas; NumPy; matplotlib (optional, figures only) |
| C7 Compilation requirements, operating environments & dependencies | Pure Python, no compilation; runs on Linux/macOS/Windows; Python ≥3.11; runtime dependencies `pydantic`≥2.5, `highspy`≥1.7, `pandas`≥2.1; development: `pytest`≥8.0 |
| C8 Link to developer documentation/manual | <https://github.com/Evancobot/csls-opt/tree/v0.4.1/docs> (quickstart, instance format, API reference) plus `README.md` |
| C9 Support email for questions | `evan.owens.lab@proton.me` |

## References

1. Kantorovich, L.V., 1960. Mathematical methods of organizing and planning production. *Management Science* 6 (4), 366–422. https://doi.org/10.1287/mnsc.6.4.366
2. Gilmore, P.C., Gomory, R.E., 1961. A linear programming approach to the cutting-stock problem. *Operations Research* 9 (6), 849–859. https://doi.org/10.1287/opre.9.6.849
3. Gilmore, P.C., Gomory, R.E., 1963. A linear programming approach to the cutting stock problem—Part II. *Operations Research* 11 (6), 863–888. https://doi.org/10.1287/opre.11.6.863
4. Gilmore, P.C., Gomory, R.E., 1965. Multistage cutting stock problems of two and more dimensions. *Operations Research* 13 (1), 94–120. https://doi.org/10.1287/opre.13.1.94
5. Dyckhoff, H., 1990. A typology of cutting and packing problems. *European Journal of Operational Research* 44 (2), 145–159. https://doi.org/10.1016/0377-2217(90)90350-K
6. Wäscher, G., Haußner, H., Schumann, H., 2007. An improved typology of cutting and packing problems. *European Journal of Operational Research* 183 (3), 1109–1130. https://doi.org/10.1016/j.ejor.2005.12.047
7. Delorme, M., Iori, M., Martello, S., 2016. Bin packing and cutting stock problems: mathematical models and exact algorithms. *European Journal of Operational Research* 255 (1), 1–20. https://doi.org/10.1016/j.ejor.2016.04.030
8. Wagner, H.M., Whitin, T.M., 1958. Dynamic version of the economic lot size model. *Management Science* 5 (1), 89–96. https://doi.org/10.1287/mnsc.5.1.89
9. Manne, A.S., 1958. Programming of economic lot sizes. *Management Science* 4 (2), 115–135. https://doi.org/10.1287/mnsc.4.2.115
10. Lasdon, L.S., Terjung, R.C., 1971. An efficient algorithm for multi-item scheduling. *Operations Research* 19 (4), 946–969. https://doi.org/10.1287/opre.19.4.946
11. Maes, J., Van Wassenhove, L.N., 1986. A simple heuristic for the multi item single level capacitated lotsizing problem. *Operations Research Letters* 4 (6), 265–273. https://doi.org/10.1016/0167-6377(86)90027-1
12. Drexl, A., Kimms, A., 1997. Lot sizing and scheduling—survey and extensions. *European Journal of Operational Research* 99 (2), 221–235. https://doi.org/10.1016/S0377-2217(97)00030-1
13. Karimi, B., Fatemi Ghomi, S.M.T., Wilson, J.M., 2003. The capacitated lot sizing problem: a review of models and algorithms. *Omega* 31 (5), 365–378. https://doi.org/10.1016/S0305-0483(03)00059-8
14. Buschkühl, L., Sahling, F., Helber, S., Tempelmeier, H., 2010. Dynamic capacitated lot-sizing problems: a classification and review of solution approaches. *OR Spectrum* 32 (2), 231–261. https://doi.org/10.1007/s00291-008-0150-7
15. Malik, M.M., Qiu, M., Taplin, J., 2009. An integrated approach to the lot sizing and cutting stock problems. In: *Proceedings of the 2009 IEEE International Conference on Industrial Engineering and Engineering Management (IEEM)*, Hong Kong, China, pp. 1111–1115. https://doi.org/10.1109/IEEM.2009.5372960
16. Pierini, L.M., Poldi, K.C., 2021. An analysis of the integrated lot-sizing and cutting-stock problem formulation. *Applied Mathematical Modelling* 99, 155–165. https://doi.org/10.1016/j.apm.2021.06.009
17. Melega, G.M., de Araujo, S.A., Jans, R., 2016. Comparison of MIP models for the integrated lot-sizing and one-dimensional cutting stock problem. *Pesquisa Operacional* 36 (1), 167–196. https://doi.org/10.1590/0101-7438.2016.036.01.0167
18. do Nascimento, D.N., de Araujo, S.A., Cherri, A.C., 2022. Integrated lot-sizing and one-dimensional cutting stock problem with usable leftovers. *Annals of Operations Research* 316 (2), 785–803. https://doi.org/10.1007/s10479-020-03772-9
19. Silva, E., Alvelos, F., Valério de Carvalho, J.M., 2014. Integrating two-dimensional cutting stock and lot-sizing problems. *Journal of the Operational Research Society* 65 (1), 108–123. https://doi.org/10.1057/jors.2013.25
20. Vanzela, M., Melega, G.M., Rangel, S., de Araujo, S.A., 2017. The integrated lot sizing and cutting stock problem with saw cycle constraints applied to furniture production. *Computers & Operations Research* 79, 148–160. https://doi.org/10.1016/j.cor.2016.10.015
21. Huangfu, Q., Hall, J.A.J., 2018. Parallelizing the dual revised simplex method. *Mathematical Programming Computation* 10 (1), 119–142. https://doi.org/10.1007/s12532-017-0130-5
22. Achterberg, T., 2009. SCIP: solving constraint integer programs. *Mathematical Programming Computation* 1 (1), 1–41. https://doi.org/10.1007/s12532-008-0001-1
23. Harris, C.R., Millman, K.J., van der Walt, S.J., Gommers, R., Virtanen, P., Cournapeau, D., Wieser, E., Taylor, J., Berg, S., Smith, N.J., et al., 2020. Array programming with NumPy. *Nature* 585 (7825), 357–362. https://doi.org/10.1038/s41586-020-2649-2

---

## Editorial notes (not part of the manuscript)

- **Word budget check:** Measured body prose (Abstract through Conclusions, excluding headings, tables, the code sample, figures and their captions, References and these notes) totals 2,175 words, inside the current SoftwareX limit of 4,000 words (the guide was raised from 3,000); per-section measured counts are 175 / 437 / 536 / 451 / 290 / 186 / 100. Tables and the reference list are excluded as in SoftwareX guidance; bracketed citation numbers are not prose words. The declaration sections and the Code metadata table are likewise excluded from this count.
- **Figures (produced, ≥300 dpi):** Fig. 1 three-layer architecture; Fig. 2 three-strategy material-utilisation comparison; Fig. 3 stress time/gap convergence. Each is emitted by `examples/make_figures.py` as both a vector PDF and a 300-dpi PNG under `paper/figures/`; Figs 2–3 plot only values parsed from `data/baseline.csv` (Fig. 3 backlog labels restate Table 2), and Fig. 1 is a structural diagram with no measured data. The `figures` optional dependency (`matplotlib>=3.8`) is declared in `pyproject.toml`. Tables 1–2 remain populated from `data/baseline.csv`.
- **References (23 entries) are verified and now included.** Every entry was checked item-by-item against the Crossref REST API (and the underlying publisher record) on 2026-12-04; all 23 resolve and each carries a DOI URL. They fall into four groups: [1–7] classical cutting-stock origins and typologies; [8–14] classical and capacitated lot-sizing; [15–20] integrated cutting-stock + lot-sizing models; [21–23] the HiGHS solver, a comparison MIP engine, and the NumPy stack. (SciPy is not a direct dependency of the package, so its standalone citation was removed.) Two author-name corrections were applied from the Crossref records (Martello, not Salvago, in [7]; full family name Fatemi Ghomi in [13]). A widely circulated but non-existent 2024 "HiGHS optimization suite" paper was rejected after Crossref/arXiv/publisher checks; HiGHS is cited solely through Huangfu and Hall (2018) [21]. Pydantic has no peer-reviewed paper or DOI, so it is mentioned in prose only and is not a numbered reference.
- **Terminology compliance:** the domain-specific application word appears exactly once, in Section 2.1, as required; no internal business names occur anywhere.
