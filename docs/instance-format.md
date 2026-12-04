# Instance format reference

CSLS-Opt separates the declarative problem data from the solver. An instance
is a validated Pydantic object in memory and a JSON document on disk; the
authoritative machine contract is
[`schema/instance.schema.json`](../schema/instance.schema.json) (JSON Schema
draft-07), with a minimal worked example at
[`schema/example_minimal.json`](../schema/example_minimal.json). This page
explains every field and the validation rules that reject malformed input.

For a task-oriented introduction see [quickstart.md](quickstart.md); for the
Python classes see [api.md](api.md).

## Top-level object

All six fields below are required except `allow_remnant_reuse`, which defaults
to `true`. Additional properties are rejected.

| Field | Type | Rule | Meaning |
|---|---|---|---|
| `name` | string | non-empty | Human-readable instance identifier. |
| `periods` | integer | `>= 1` | Number of planning periods `T`. |
| `stock` | array | at least one entry | Purchasable raw-material length classes. |
| `items` | array | at least one entry | Demanded item types and their per-period demand. |
| `cutting` | object | see below | Kerf, pattern cap and reusable-remnant threshold. |
| `costs` | object | see below | Five non-negative cost coefficients. |
| `allow_remnant_reuse` | boolean | default `true` | When `false`, every leftover is scrap and no remnant classes are built. |

### `stock[]` — purchasable length classes

| Field | Type | Rule |
|---|---|---|
| `id` | string | non-empty, unique within `stock` |
| `length` | number | strictly `> 0` |
| `cost` | number | strictly `> 0`, purchase cost per piece |
| `supply_cap` | integer | `>= 0`, maximum pieces purchasable in any one period |

### `items[]` — demanded item types

| Field | Type | Rule |
|---|---|---|
| `id` | string | non-empty, unique within `items` |
| `length` | number | strictly `> 0` |
| `demand` | array of integers | every entry `>= 0`; **length must equal `periods`** |

### `cutting`

| Field | Type | Default | Rule |
|---|---|---|---|
| `kerf` | number | `0.0` | `>= 0`; material lost at each saw cut. |
| `pattern_limit` | integer | `5000` | `>= 1`; safety cap on exhaustively enumerated patterns. |
| `min_remnant_length` | number | required | `>= 0`; leftovers at least this long are reusable. |

`min_remnant_length` is an **instance parameter**, not a hard-coded constant:
set it to match the shop-floor rehandling threshold.

### `costs`

All five fields are required and non-negative except `shortage`, which must be
strictly positive.

| Field | Meaning |
|---|---|
| `holding_stock` | Holding cost per unused stock piece per period. |
| `holding_remnant` | Holding cost per reusable remnant piece per period. |
| `holding_item` | Holding cost per finished item carried per period. |
| `setup` | Cost incurred once per activated cutting pattern per period. |
| `shortage` | Backlog penalty per item unit per period (kit-completion semantics). |

## Cross-field validation

The Pydantic layer enforces consistency rules that a schema alone cannot
express. Violations raise a `ValidationError` naming the offending field:

1. **Demand length.** Every `items[i].demand` array has exactly `periods`
   entries.
2. **Unique identifiers.** Stock ids and item ids are each unique within
   their collection.
3. **Item fits stock.** The longest demanded item must fit on the shortest
   purchasable stock after kerf is accounted for; an item longer than every
   stock class is rejected up front.
4. **Non-trivial cutting.** At least one feasible cutting pattern must exist,
   otherwise the instance cannot produce any item.

## Worked JSON example

```json
{
  "allow_remnant_reuse": true,
  "costs": {
    "holding_item": 1.0,
    "holding_remnant": 0.5,
    "holding_stock": 1.0,
    "setup": 20.0,
    "shortage": 10000.0
  },
  "cutting": {
    "kerf": 2.0,
    "min_remnant_length": 15.0,
    "pattern_limit": 500
  },
  "items": [
    {
      "demand": [1, 1],
      "id": "I1",
      "length": 40.0
    }
  ],
  "name": "demo",
  "periods": 2,
  "stock": [
    {
      "cost": 100.0,
      "id": "S1",
      "length": 100.0,
      "supply_cap": 10
    }
  ]
}
```

## Canonical serialisation

`dump_instance` / `dumps_instance` write canonical JSON: two-space indentation,
object keys sorted alphabetically, LF line endings and a trailing newline.
The same in-memory instance therefore produces byte-identical files on
Windows, macOS and Linux, which keeps generated benchmark instances stable
under version control.

## Error reporting

`load_instance` and `loads_instance` wrap parse and validation failures in
`InstanceLoadError`, whose message carries the JSON path (for example a
missing field or a demand array of the wrong length). The writing functions
validate before serialising, so an invalid object cannot be written through
this API.

## Bringing external data in: the adapter boundary

Domain data must not leak solver-specific columns into the contract. Instead,
a replaceable adapter translates an external export into a standard
`Instance`. The reference adapter
[`adapters/shipyard_csv.py`](../adapters/shipyard_csv.py) consumes two CSV
files:

- a **stock CSV** with columns `stock_id,length,cost,supply_cap`;
- a **demand CSV** with `item_id,length` plus contiguous `period_1`,
  `period_2`, ... columns.

Headers are matched case-insensitively with surrounding whitespace ignored.
Malformed source data raises `AdapterError`; cutting parameters and cost
coefficients are passed explicitly by the caller rather than inferred. Porting
CSLS-Opt to glass, fabric or timber means writing a new adapter that emits the
same `Instance`, not changing the optimisation model.
