# CSLS-Opt Model Design (B0)

Status: agreed design, implementation in progress.
Scope: one-dimensional / simplified-rectangular cutting. General 2-D irregular
nesting is explicitly out of scope (see Limitations).

## 1. Problem statement

Given item demand over a finite horizon of `T` periods, decide, per period,
how many multi-size stock pieces to order, which cutting patterns to apply,
how reusable remnants return to inventory, and how much stock/finished-item
inventory to hold, so that total cost is minimised while demand is met.

The defining feature is the **cutting-inventory coupling**: a cutting pattern
determines both the items produced and the remnant returned; that remnant is
an asset available in later periods. Solving cutting and lot-sizing separately
ignores this feedback and under-estimates material utilisation.

## 2. Sets and parameters

- `T` number of periods.
- Stock type `s`: length `L_s`, unit purchase cost `c_s`, per-period supply
  cap `A_s`.
- Item `i`: length `l_i`, demand `d_{i,t}` in period `t`.
- Cutting pattern `p`: counts `a_{i,p}` of each item cut from one stock piece;
  saw kerf `kerf` is consumed between consecutive cuts.
- Remnant class `k`: a leftover whose length is at least the reusable threshold
  `r_min`; shorter leftovers are scrap.
- Costs: purchase, holding (stock / remnant / finished item), setup, shortage
  penalty.

Remnant length of pattern `p` on stock `s`:

```
remnant(p,s) = L_s - kerf * (sum_i a_{i,p} - 1) - sum_i a_{i,p} * l_i
```

It is reusable iff `remnant(p,s) >= r_min`.

## 3. Decision variables

- `x_{p,t}` (int): number of stock pieces cut with pattern `p` in period `t`.
- `q_{s,t}` (int): number of new stock pieces of type `s` ordered in `t`.
- `I^stock_{s,t}`: end-of-period new-stock inventory.
- `R_{k,t}`: end-of-period reusable-remnant inventory.
- `I^item_{i,t}`: end-of-period finished-item inventory.
- `b_{i,t}`: backlogged (short) item quantity carried to the next period.
- `z_{p,t}` (binary): 1 if pattern `p` is activated in period `t` (setup).

## 4. Constraints

1. **Demand balance with backlog** (decision: backlog allowed, high penalty):
   `sum_p a_{i,p} x_{p,t} + I^item_{i,t-1} + b_{i,t-1}
      = d_{i,t} + I^item_{i,t} + b_{i,t}`.
   Shortage is permitted but penalised heavily, expressing the operational
   "wait until the kit is complete" rule instead of an opaque infeasible status.
2. **Stock flow:**
   `I^stock_{s,t-1} + q_{s,t} = sum_{p in patterns(s)} x_{p,t} + I^stock_{s,t}`.
3. **Supply cap** (decision: per-period cap enforced): `q_{s,t} <= A_s`.
4. **Remnant coupling (core):**
   `R_{k,t} = R_{k,t-1}
      + sum_{p,s: remnant(p,s) in class k} x_{p,t}
      - (remnant pieces of class k consumed by cutting in t)`.
5. **Setup linkage:** `x_{p,t} <= M * z_{p,t}`; integrality and non-negativity.

## 5. Objective

Minimise

```
sum_{s,t} c_s q_{s,t}
+ holding cost * (I^stock + R + I^item)
+ setup cost * sum z_{p,t}
+ shortage penalty * sum b_{i,t}
```

The shortage penalty is an order of magnitude larger than other costs so the
solver only backlogs when no feasible on-time solution exists.

## 6. Confirmed modelling decisions

1. **Backlog allowed** with a high shortage penalty (kit-completion semantics),
   not a hard per-period feasibility requirement.
2. **Per-period purchase cap** `q_{s,t} <= A_s` is enforced.
3. **Minimum reusable remnant length `r_min` is an instance parameter**,
   adjustable per instance; no hard-coded default business value.

## 7. Solver and benchmark strategies

- Backend: **HiGHS** via `highspy` (open-source MILP). The interface is
  solver-agnostic so CBC/Gurobi can be added without touching the model.
- Three strategies on identical instances feed `data/baseline.csv`. They form
  a single-factor comparison: each adjacent pair differs by exactly one
  modelling factor (the feasible regions themselves are not nested; see the
  monotonicity note below):
  1. **`sequential`** - the horizon is split into `T` independent one-period
     models solved in order. Each one-period model disables remnant reuse, so
     there is neither cross-period inventory/backlog carry-over nor any
     remnant feedback (the manual cut-then-order practice). Objectives and
     solve times are summed; the reported gap is the worst per-period gap.
  2. **`no_reuse`** - the integrated lot-sizing model is kept intact (purchase
     quantities, stock and item inventory, backlog and setups across periods)
     but the instance flag `allow_remnant_reuse` is turned off, so every
     leftover is scrap. The only change from strategy 1 is temporal coupling.
  3. **`full`** - the integrated model with `allow_remnant_reuse=True`; reusable
     remnants return to stock. The only change from strategy 2 is remnant reuse.
- Tiny instances are independently solved by brute-force enumeration and
  compared against the MILP to prove the model is correct. The runner performs
  this cross-check on a deliberately minimal two-period/two-item instance whose
  pattern space is small enough to enumerate exhaustively.
- Cost is **not** guaranteed to be monotone across the strategies. The three
  designs differ by single modelling factors, but they are not a nested
  feasible-region family: in `full`, a reusable remnant has no discard option
  and is carried in inventory at `holding_remnant`, whereas `no_reuse` scraps
  every leftover at zero cost. On the tiny instance `full` (371) therefore
  costs one unit more than `no_reuse` (370), purely from remnant holding. The
  robust monotone quantity is material utilisation: reuse never lowers it, so
  `full` utilisation `>= no_reuse` utilisation, and this property is asserted
  in the test suite. The large cost saving in the benchmark instead comes from
  temporal coupling (sequential versus the two integrated strategies). Under a
  finite time budget the integrated models may return an incumbent that still
  carries backlog, so each result also reports `backlog_units` to make such
  time-limited solutions transparent.

### 7.1 Material utilisation

Material utilisation is measured from the returned variable values, never
estimated. For a solution, let

```
purchased_length = sum_{s,t} L_s * q_{s,t}
used_length      = sum_{p,t} x_{p,t} * (sum_i a_{i,p} * l_i)
utilisation      = used_length / purchased_length
```

The numerator counts only length turned into finished items; saw kerf and scrap
(including non-reusable leftovers) remain in the denominator. The measure is
therefore conservative, rewards both tight nesting and remnant reuse, and is
undefined (`None`) when no stock is purchased. For the sequential strategy the
two totals are accumulated across the per-period models before taking the
ratio.

### 7.2 Benchmark suite

The reproducible suite is generated by `examples/run_baselines.py` (fixed
seeds), which also writes the source instances to `data/instances/` and the
measurements to `data/baseline.csv`. Sizes are deliberately smaller than the
aspirational brief because exhaustive enumeration is driven by the number of
distinct lengths, not the number of periods:

| suite | shape (T x items x sizes) | patterns | variables | constraints | role |
| --- | --- | --- | --- | --- | --- |
| tiny | 3 x 3 x 2 | 68 | 507 | 288 | correctness, oracle cross-check |
| standard | 6 x 5 x 2 | 429 | 5,490 | 2,874 | three-strategy comparison |
| stress | 8 x 6 x 3 | 1,284 | 21,248 | 10,904 | time/gap convergence curve |

The `stress` case traces the integrated no-reuse model at 5/15/30/60 s time
limits to expose how the reported gap converges, and includes one full-reuse
run at 60 s as an honest data point for the solver limit described in section
10. Every row records the solver status and gap; optimality is never assumed.

## 8. Determinism and evidence rules

- Pure functions only; no wall-clock inside the model. Same instance in,
  identical solution out.
- Quantity conservation (stock, remnants, items) is asserted in tests.
- Every utilisation and solve-time number reported in the paper is measured
  locally; no estimated or hand-computed result values.

## 9. Data pipeline and adapter boundary

- `cslsopt.io_json` reads/writes the schema-validated instance contract; the
  writer emits canonical, key-sorted bytes so an instance serialises
  identically across platforms.
- `cslsopt.generator` builds deterministic instances from compact parameters
  using an isolated RNG stream (fixed seed -> identical instance).
- Domain data never enters the package directly. `adapters/shipyard_csv.py` is
  a reference, replaceable adapter that maps a source industry's CSV export
  (one stock table, one per-period demand table) onto `Instance`. Because the
  instance format is domain-independent, a new application requires only a new
  adapter, not a new model.

## 10. Limitations (also reported in the manuscript)

1. Patterns are enumerated a priori; no column generation. Very large instances
   require a commercial solver or decomposition.
2. Deterministic demand; no stochastic lead-time / demand uncertainty.
3. Remnant reuse supports one-dimensional / rectangular simplification only,
   not irregular 2-D nesting.

### 10.1 Measured tractability (local, HiGHS 1.16)

Exhaustive pattern enumeration is sensitive to the number of distinct lengths.
The generator therefore quantises item lengths onto a coarse grid
(`length_step`, default 5) and sets the reusable-remnant threshold as a
fraction of stock length, keeping the reachable remnant class set small.
Observed on this machine, 15 s time budget:

| shape (periods x items x sizes) | patterns | variables | result |
| --- | --- | --- | --- |
| 3 x 3 x 1 | 164 | 1,092 | optimal, gap 0, ~1 s |
| 3 x 4 x 2 | 673 | 4,242 | feasible, gap ~5% at 15 s |
| 4 x 4 x 2 | 673 | 5,656 | feasible, gap ~10% at 15 s |

The tight instance regime (few, well-separated lengths) reaches proven
optimality; denser length sets degrade to a best-incumbent with a reported
gap. The benchmark suite reports status and gap honestly rather than claiming
optimality, and `solve()` always honours `time_limit_s`, returning
`status="time_limit"` when no incumbent exists or `status="feasible"` with the
best incumbent found.

### 10.2 Measured benchmark results (local, HiGHS 1.16)

Numbers below are the committed `data/baseline.csv` outputs, all measured
locally. Columns: objective, gap, solve time (s) and material utilisation.

Comparison runs (tiny unbounded; standard at a 30 s per-solve budget):

| instance | strategy | status | objective | gap | time (s) | utilisation |
| --- | --- | --- | --- | --- | --- | --- |
| tiny | sequential | optimal | 480 | 0 | 0.065 | 0.7250 |
| tiny | no_reuse | optimal | 370 | 0 | 0.052 | 0.8923 |
| tiny | full | optimal | 371 | 0 | 1.305 | 0.8923 |
| standard | sequential | optimal | 8,431 | 0 | 2.49 | 0.9208 |
| standard | no_reuse | optimal | 8,074 | 0 | 13.60 | 0.9353 |
| standard | full | feasible | 8,145 | 0.0614 | 30.28 | 0.9766 |

Two readings are worth noting. First, on the tiny case the integrated models
(370/371) beat the myopic sequential plan (480) because they carry stock and
items across periods; the sequential plan also wastes more material. Second,
`full` reaches the highest utilisation (0.9766) but, with remnant flows adding
variables and routing decisions, does not prove optimality within 30 s on the
standard instance - a gap is reported rather than assumed away.

Stress time/gap convergence (8 x 6 x 3, integrated no_reuse unless noted):

| time limit (s) | strategy | status | objective | gap | utilisation | backlog units |
| --- | --- | --- | --- | --- | --- | --- |
| 5 | no_reuse | feasible | 611,992 | 0.9802 | 0.6004 | 60 |
| 15 | no_reuse | feasible | 611,992 | 0.9802 | 0.6004 | 60 |
| 30 | no_reuse | feasible | 12,574 | 0.0261 | 0.9610 | 0 |
| 60 | no_reuse | feasible | 12,500 | 0.0183 | 0.9610 | 0 |
| 60 | full | time_limit | - | - | - | - |

The early incumbents lean on the high shortage penalty (60 backlogged units,
inflated objective, low utilisation) until the solver escapes that region near
30 s; the gap then keeps shrinking as the budget grows. The full remnant-reuse
model at this size finds no incumbent even at 60 s. This is direct, repeatable
evidence for the column-generation limitation in section 10, and it is why the
suite reports status, gap and backlog instead of presenting a single
"best-looking" number.

