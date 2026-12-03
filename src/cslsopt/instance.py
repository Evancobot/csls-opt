"""Declarative CSLS instance data model.

All field names are domain-neutral: an instance describes multi-size raw
stock, items with per-period demand, cutting parameters and costs. Industry
data reaches the model only through adapters that build these objects.
"""

from __future__ import annotations

from pydantic import BaseModel, Field, model_validator


class StockType(BaseModel):
    """A purchasable raw-material size class."""

    id: str = Field(..., description="Unique stock type identifier.")
    length: float = Field(..., gt=0, description="Usable length of one piece.")
    cost: float = Field(..., gt=0, description="Purchase cost per piece.")
    supply_cap: int = Field(..., ge=0, description="Max pieces purchasable per period.")


class ItemDemand(BaseModel):
    """A demanded item and its demand vector across periods."""

    id: str = Field(..., description="Unique item identifier.")
    length: float = Field(..., gt=0, description="Length required for one unit.")
    demand: list[int] = Field(..., description="Demand per period, length == periods.")


class CuttingParams(BaseModel):
    """Cutting process parameters."""

    kerf: float = Field(0.0, ge=0, description="Material lost at each saw cut.")
    pattern_limit: int = Field(5000, ge=1, description="Safety cap on enumerated patterns.")
    min_remnant_length: float = Field(
        ...,
        ge=0,
        description="Leftover at least this long is a reusable remnant; shorter is scrap.",
    )


class Costs(BaseModel):
    """Per-period economic coefficients."""

    holding_stock: float = Field(..., ge=0, description="Holding cost per stock piece per period.")
    holding_remnant: float = Field(..., ge=0, description="Holding cost per remnant piece per period.")
    holding_item: float = Field(..., ge=0, description="Holding cost per finished item per period.")
    setup: float = Field(..., ge=0, description="Setup cost incurred once per activated pattern per period.")
    shortage: float = Field(..., gt=0, description="Backlog penalty per item unit per period.")


class Instance(BaseModel):
    """A complete, self-describing cutting-stock / lot-sizing instance."""

    name: str
    periods: int = Field(..., gt=0)
    stock: list[StockType]
    items: list[ItemDemand]
    cutting: CuttingParams
    costs: Costs
    allow_remnant_reuse: bool = True

    @model_validator(mode="after")
    def _validate_consistency(self) -> "Instance":
        if not self.stock:
            raise ValueError("instance.stock must contain at least one stock type")
        if not self.items:
            raise ValueError("instance.items must contain at least one item")

        stock_ids = [s.id for s in self.stock]
        if len(set(stock_ids)) != len(stock_ids):
            raise ValueError("stock type ids must be unique")

        item_ids = [i.id for i in self.items]
        if len(set(item_ids)) != len(item_ids):
            raise ValueError("item ids must be unique")

        for item in self.items:
            if len(item.demand) != self.periods:
                raise ValueError(
                    f"item {item.id!r}: demand length {len(item.demand)} "
                    f"does not match periods {self.periods}"
                )
            if any(d < 0 for d in item.demand):
                raise ValueError(f"item {item.id!r}: demand values must be non-negative")

        longest_item = max(i.length for i in self.items)
        shortest_stock = min(s.length for s in self.stock)
        if longest_item > shortest_stock:
            raise ValueError(
                "every item must fit on at least one stock type: "
                f"longest item {longest_item} exceeds shortest stock {shortest_stock}"
            )
        return self
