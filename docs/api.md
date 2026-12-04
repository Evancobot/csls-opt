# API reference

All public symbols are exported from the top-level `cslsopt` package and listed
in its `__all__`. Import them as `from cslsopt import ...`. The only exception
is the domain adapter, which lives outside the package in `adapters/` and is
documented at the end. For task-oriented usage see
[quickstart.md](quickstart.md); for field-level data rules see
[instance-format.md](instance-format.md).

- Package version: `__version__` (currently `"0.4.1"`).

## Instance data model — `cslsopt.instance`

Pydantic v2 models; construct with keyword arguments (positional construction
is rejected).

### `Instance`

The root, validated problem object.

| Field | Type | Default | Note |
|---|---|---|---|
| `name` | `str` | required | non-empty |
| `periods` | `int` | required | `>= 1` |
| `stock` | `list[StockType]` | required | at least one entry |
| `items` | `list[ItemDemand]` | required | at least one entry |
| `cutting` | `CuttingParams` | required | |
| `costs` | `Costs` | required | |
| `allow_remnant_reuse` | `bool` | `True` | set `False` to treat all leftovers as scrap |

Supports `model_copy(update={...})`, which the benchmark layer uses to derive
the reuse-disabled and single-period variants.

### `StockType`

`id: str` (unique, non-empty), `length: float` (`> 0`),
`cost: float` (`> 0`, per piece), `supply_cap: int` (`>= 0`, per-period
purchase cap).

### `ItemDemand`

`id: str` (unique, non-empty), `length: float` (`> 0`),
`demand: list[int]` (every entry `>= 0`; length must equal `periods`).

### `CuttingParams`

`kerf: float = 0.0` (`>= 0`), `pattern_limit: int = 5000` (`>= 1`),
`min_remnant_length: float` (required, `>= 0`). The reusable-remnant
threshold is an instance parameter, never a global constant.

### `Costs`

All keyword-only and non-negative unless noted:
`holding_stock`, `holding_remnant`, `holding_item`, `setup` (`>= 0`), and
`shortage` (strictly `> 0`).

## Model construction — `cslsopt.model`

### `enumerate_patterns(parent_length, item_lengths, kerf, pattern_limit, start_id) -> list[Pattern]`

Depth-first enumeration of every feasible non-empty cutting pattern on one
parent length. Each pattern's id starts from `start_id` so ids stay unique
when several parent classes are enumerated. Raises `PatternLimitError`
(a `RuntimeError` subclass) if the cap is hit.

### `build_parent_classes(instance) -> list[ParentClass]`

Discover the cuttable length classes: every purchasable stock length plus the
distinct reusable remnant lengths that can arise, skipping any leftover
shorter than `min_remnant_length`. When `allow_remnant_reuse` is `False`, only
stock classes are returned.

### `build_model(instance) -> ModelData`

Enumerate patterns over all parent classes and assemble the solver-agnostic
mixed-integer program (variables, constraints, linear objective). The returned
`ModelData` imports no solver, so the same object can target any future
backend.

### `Pattern` (frozen dataclass)

`id: int`, `parent_length: float`, `counts: tuple[int, ...]` (item counts
aligned to `instance.items` order), `remnant_length: float`,
`reusable: bool`. Read-only property `pieces -> int` returns the total number
of pieces cut.

### `ParentClass`

`length: float`, `is_remnant: bool`,
`stock_id: str | None` (set for purchasable stock),
`patterns: list[Pattern]`.

### `ModelData`

Neutral model container: `instance`, `parents`,
`variables: dict[str, Variable]`, `constraints: list[Constraint]`,
`objective_terms`, plus the decoding lookups `pattern_by_name` and
`pattern_parents`. Read-only property `objective_sense` returns
`"minimize"`.

## Solving — `cslsopt.solve`

### `solve(model, time_limit_s=None) -> SolveResult`

Build and solve the HiGHS model behind the neutral interface. When
`time_limit_s` is given it sets HiGHS' `time_limit`; an invalid option name is
not raised by HiGHS, so only the documented option is used.

### `SolveResult` (dataclass)

| Field | Type | Meaning |
|---|---|---|
| `status` | `str` | `"optimal"`, `"feasible"`, `"time_limit"`, `"infeasible"`, `"unbounded"` or `"unknown"` |
| `objective` | `float \| None` | total cost; `None` when no incumbent exists |
| `gap` | `float \| None` | optimality gap; `0.0` when proven optimal |
| `solve_time_s` | `float` | wall-clock seconds reported by HiGHS |
| `values` | `dict[str, float]` | decoded variable map, empty when infeasible |
| `message` | `str` | backend status message |

Read-only property `is_feasible -> bool` is `True` only for `"optimal"` and
`"feasible"`. A time limit with an incumbent is reported as `"feasible"` with
its real gap; with no incumbent it is `"time_limit"` and `objective` is
`None`.

## Brute-force oracle — `cslsopt.brute`

### `brute_force_optimal_cost(instance, max_pieces=4) -> float`

Independent exhaustive reference solver that re-implements the problem
without reusing any MILP construction code. It enumerates feasible per-period
pattern counts and returns the minimum total cost. Tractable only for tiny
instances with a handful of pieces per period; use `max_pieces=3` on the
smallest cases. Element-wise agreement with `solve` on such instances
validates the optimisation model.

## JSON I/O — `cslsopt.io_json`

| Symbol | Signature / role |
|---|---|
| `InstanceLoadError` | `ValueError` subclass raised for parse or validation failures; the message carries the offending field/JSON path. |
| `load_instance(path) -> Instance` | Read and validate a JSON file. |
| `loads_instance(text) -> Instance` | Parse and validate a JSON string. |
| `dump_instance(instance, path)` | Validate then write canonical JSON (sorted keys, two-space indent, LF). |
| `dumps_instance(instance) -> str` | Validate then return canonical JSON as a string. |

Writers validate before serialising, so an invalid object can never reach disk
through this API.

## Seeded generator — `cslsopt.generator`

### `generate_instance(*, periods, items, sizes, seed, ...) -> Instance`

Keyword-only builder producing a valid instance from compact parameters, using
an isolated `random.Random(seed)` stream so a seed fully determines the
output and its serialised bytes. Item lengths are quantised onto a coarse
`length_step` grid to keep the number of distinct remnants and enumerated
patterns tractable. Raises `GeneratorError` (a `ValueError` subclass) for
inconsistent parameters.

Keyword parameters and their defaults: `demand_mean=5.0`, `demand_cv=0.3`
(validated to `[0, 2]`), `item_length_min=20.0`, `item_length_max=80.0`
(min must be strictly below max), `length_step=5.0` (`> 0`),
`stock_length_base=120.0`, `stock_cost_per_length=1.0`, `kerf=2.0`,
`remnant_rate=0.25` (fraction of the shortest stock used to derive
`min_remnant_length`, validated to `[0, 1)`), `holding_item=1.0`,
`setup=20.0`, `shortage=10000.0` and `supply_factor=8`.

## Benchmark layer — `cslsopt.baselines`

Strategy constants: `SEQUENTIAL = "sequential"`, `NO_REUSE = "no_reuse"`,
`FULL = "full"`, and the ordered tuple `STRATEGIES`.

### `run_strategy(instance, strategy, time_limit_s=None) -> BaselineResult`

Run one strategy. `sequential` solves each period independently with reuse
disabled (no cross-period coupling); `no_reuse` keeps the integrated
lot-sizing model but treats all leftovers as scrap; `full` adds reusable
remnants. An unknown strategy raises `ValueError`.

### `run_all_strategies(instance, time_limit_s=None) -> list[BaselineResult]`

Run all three strategies in canonical order.

### `material_utilisation(model, values) -> float | None`

Fraction of purchased stock length converted into finished items. Kerf and
scrap stay in the denominator but never enter the numerator, giving a
conservative measure; returns `None` when no stock was purchased.

### `BaselineResult` (frozen dataclass)

`strategy: str`, `status: str`, `objective: float | None`,
`gap: float | None`, `solve_time_s: float`,
`material_utilisation: float | None`, `backlog_units: int = 0`,
`solver: str = "highspy"`. A large `backlog_units` flags a time-budget
incumbent that leans on the shortage penalty rather than meeting demand on
time.

## Domain adapter — `adapters/shipyard_csv.py` (outside the package)

This module is deliberately outside `cslsopt` and is the only place that knows
the source industry's data shape.

- `instance_from_shipyard_csv(stock_csv, demand_csv, *, name, min_remnant_length, ..., holding_stock, holding_remnant, holding_item, setup, shortage) -> Instance`
  builds a validated `Instance` from two CSV strings; cutting and cost
  parameters are passed explicitly.
- `load_shipyard_csv(stock_path, demand_path, **kwargs) -> Instance` reads the
  two files from disk (UTF-8, BOM tolerated) and forwards the keyword
  arguments.
- `AdapterError` (a `ValueError` subclass) reports malformed source data such
  as missing columns, duplicate ids, non-numeric fields or non-contiguous
  `period_<n>` columns. Cross-field inconsistencies are then reported by the
  Pydantic layer.
