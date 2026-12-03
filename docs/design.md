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
- Three strategies on identical instances feed `data/baseline.csv`:
  1. sequential cut-then-order, no remnant return;
  2. integrated model, remnants treated as scrap;
  3. integrated model with remnant reuse (full model).
- Tiny instances are independently solved by brute-force enumeration and
  compared element-wise against the MILP to prove the model is correct.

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
