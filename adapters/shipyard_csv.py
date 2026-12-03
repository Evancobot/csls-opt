"""Reference adapter: shipyard steel-plate CSV export -> standard Instance.

This is the only place in the repository that knows the source industry's data
shape. Everything downstream is domain-neutral, so porting csls-opt to another
cutting application (glass, fabric, timber) means writing a new adapter that
emits the same :class:`cslsopt.Instance`, not changing the model.

Two CSV files are consumed. Column headers are matched case-insensitively and
surrounding whitespace is ignored, so an export system may use its own labels
as long as the semantic columns below are present.

Stock CSV (one row per purchasable raw-material size class)::

    stock_id,length,cost,supply_cap
    S1,12000,9600,40
    S2,15000,12000,40

Demand CSV (one row per demanded item; one column per planning period)::

    item_id,length,period_1,period_2,period_3
    I1,4200,3,2,5
    I2,6000,1,0,2

Cutting parameters and cost coefficients are passed explicitly by the caller
rather than inferred, keeping the data file free of solver-specific columns.
"""

from __future__ import annotations

import csv
from pathlib import Path

from cslsopt.instance import Costs, CuttingParams, Instance, ItemDemand, StockType


class AdapterError(ValueError):
    """Raised when a source CSV cannot be translated into an Instance."""


def _normalise_header(name: str) -> str:
    return name.strip().lower()


def _read_rows(kind: str, text: str) -> tuple[list[str], list[dict[str, str]]]:
    reader = csv.reader(text.splitlines())
    raw_rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not raw_rows:
        raise AdapterError(f"{kind} CSV is empty")
    header = [_normalise_header(cell) for cell in raw_rows[0]]
    rows: list[dict[str, str]] = []
    for line_number, raw in enumerate(raw_rows[1:], start=2):
        if len(raw) != len(header):
            raise AdapterError(
                f"{kind} CSV line {line_number}: expected {len(header)} columns, got {len(raw)}"
            )
        rows.append({header[idx]: raw[idx].strip() for idx in range(len(header))})
    if not rows:
        raise AdapterError(f"{kind} CSV contains a header but no data rows")
    return header, rows


def _require_columns(kind: str, header: list[str], required: set[str]) -> None:
    missing = sorted(required - set(header))
    if missing:
        raise AdapterError(f"{kind} CSV is missing required column(s): {', '.join(missing)}")


def _parse_number(kind: str, line: int, column: str, raw: str, *, integer: bool) -> float:
    try:
        value = float(raw)
    except ValueError as exc:
        raise AdapterError(f"{kind} CSV line {line}, column {column!r}: not a number ({raw!r})") from exc
    if integer:
        if not value.is_integer():
            raise AdapterError(
                f"{kind} CSV line {line}, column {column!r}: expected an integer, got {raw!r}"
            )
        return int(value)
    return value


def _parse_stock(text: str) -> list[StockType]:
    header, rows = _read_rows("stock", text)
    _require_columns("stock", header, {"stock_id", "length", "cost", "supply_cap"})
    stock: list[StockType] = []
    seen: set[str] = set()
    for line, row in enumerate(rows, start=2):
        stock_id = row["stock_id"]
        if not stock_id:
            raise AdapterError(f"stock CSV line {line}: stock_id must not be empty")
        if stock_id in seen:
            raise AdapterError(f"stock CSV line {line}: duplicate stock_id {stock_id!r}")
        seen.add(stock_id)
        length = _parse_number("stock", line, "length", row["length"], integer=False)
        cost = _parse_number("stock", line, "cost", row["cost"], integer=False)
        supply_cap = _parse_number("stock", line, "supply_cap", row["supply_cap"], integer=True)
        stock.append(StockType(id=stock_id, length=length, cost=cost, supply_cap=supply_cap))
    return stock


def _parse_demand(text: str) -> tuple[list[ItemDemand], int]:
    header, rows = _read_rows("demand", text)
    _require_columns("demand", header, {"item_id", "length"})
    period_columns = sorted(col for col in header if col.startswith("period_"))
    if not period_columns:
        raise AdapterError("demand CSV must contain at least one 'period_<n>' column")

    def period_index(column: str) -> int:
        try:
            return int(column.split("_", 1)[1])
        except ValueError as exc:
            raise AdapterError(f"demand CSV column {column!r} is not a valid period_<n> label") from exc

    ordered = sorted(period_columns, key=period_index)
    expected = [f"period_{n}" for n in range(1, len(ordered) + 1)]
    if ordered != expected:
        raise AdapterError(
            "demand CSV period columns must be contiguous starting at period_1 "
            f"(found {', '.join(ordered)})"
        )
    periods = len(ordered)

    items: list[ItemDemand] = []
    seen: set[str] = set()
    for line, row in enumerate(rows, start=2):
        item_id = row["item_id"]
        if not item_id:
            raise AdapterError(f"demand CSV line {line}: item_id must not be empty")
        if item_id in seen:
            raise AdapterError(f"demand CSV line {line}: duplicate item_id {item_id!r}")
        seen.add(item_id)
        length = _parse_number("demand", line, "length", row["length"], integer=False)
        demand = [
            int(_parse_number("demand", line, column, row[column], integer=True))
            for column in ordered
        ]
        items.append(ItemDemand(id=item_id, length=length, demand=demand))
    return items, periods


def instance_from_shipyard_csv(
    stock_csv: str,
    demand_csv: str,
    *,
    name: str,
    min_remnant_length: float,
    kerf: float = 0.0,
    pattern_limit: int = 5000,
    holding_stock: float,
    holding_remnant: float,
    holding_item: float,
    setup: float,
    shortage: float,
    allow_remnant_reuse: bool = True,
) -> Instance:
    """Translate source CSV text into a validated :class:`Instance`.

    Raises :class:`AdapterError` for malformed source data and lets pydantic
    report any cross-field inconsistency (e.g. an item longer than every stock).
    """
    stock = _parse_stock(stock_csv)
    items, periods = _parse_demand(demand_csv)
    return Instance(
        name=name,
        periods=periods,
        stock=stock,
        items=items,
        cutting=CuttingParams(
            kerf=kerf,
            pattern_limit=pattern_limit,
            min_remnant_length=min_remnant_length,
        ),
        costs=Costs(
            holding_stock=holding_stock,
            holding_remnant=holding_remnant,
            holding_item=holding_item,
            setup=setup,
            shortage=shortage,
        ),
        allow_remnant_reuse=allow_remnant_reuse,
    )


def load_shipyard_csv(
    stock_path: str | Path,
    demand_path: str | Path,
    **kwargs,
) -> Instance:
    """Read shipyard CSV files from disk and build an :class:`Instance`.

    Remaining keyword arguments are forwarded to
    :func:`instance_from_shipyard_csv` (``name`` and the cutting/cost fields).
    """
    try:
        stock_text = Path(stock_path).read_text(encoding="utf-8-sig")
        demand_text = Path(demand_path).read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise AdapterError(f"cannot read source CSV: {exc}") from exc
    return instance_from_shipyard_csv(stock_text, demand_text, **kwargs)
