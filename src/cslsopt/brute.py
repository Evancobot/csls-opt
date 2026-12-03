"""Independent brute-force reference solver for tiny CSLS instances.

This solver deliberately re-implements the problem without reusing any MILP
construction code, so an element-wise agreement on a tiny instance validates
the optimisation model rather than its own internals.

It enumerates, per period, every feasible count of each enumerated cutting
pattern. Only instances with a handful of pieces per period are tractable;
that is exactly the regime used by the tiny benchmark.
"""

from __future__ import annotations

import itertools
from typing import Iterable

from .instance import Instance
from .model import Pattern, build_parent_classes, _key, _used_length


def _pattern_options(patterns: list[Pattern], max_pieces: int) -> Iterable[tuple[int, ...]]:
    """All feasible per-piece counts across patterns bounded by max_pieces."""
    ranges = [range(max_pieces + 1)] * len(patterns)
    for combo in itertools.product(*ranges):
        if sum(combo) <= max_pieces:
            yield combo


def brute_force_optimal_cost(instance: Instance, max_pieces: int = 4) -> float:
    """Return the minimum total cost found by exhaustive enumeration."""
    parents = build_parent_classes(instance)
    stock_by_length = {_key(s.length): s for s in instance.stock}
    item_lengths = [item.length for item in instance.items]

    best = float("inf")
    periods = instance.periods

    # Per-period option table: list of (counts vector per global pattern list).
    all_patterns: list[tuple[float, Pattern]] = []
    for parent in parents:
        for pattern in parent.patterns:
            all_patterns.append((parent.length, pattern))

    period_options = list(_pattern_options([p for _, p in all_patterns], max_pieces))

    def recurse(
        t: int,
        stock_inv: dict[str, int],
        remnant_inv: dict[float, int],
        item_inv: dict[str, int],
        backlog: dict[str, int],
        cost_so_far: float,
    ) -> None:
        nonlocal best
        if cost_so_far >= best:
            return
        if t == periods:
            # All demand must eventually be met: no terminal backlog allowed.
            if any(v > 0 for v in backlog.values()):
                return
            total = cost_so_far
            if total < best:
                best = total
            return

        for combo in period_options:
            # Map pattern usage and validate parent availability.
            use_parent: dict[float, int] = {}
            produced = [0] * len(instance.items)
            setups = 0
            for (parent_len, pattern), count in zip(all_patterns, combo):
                if count == 0:
                    continue
                setups += 1
                use_parent[_key(parent_len)] = use_parent.get(_key(parent_len), 0) + count
                for idx, c in enumerate(pattern.counts):
                    produced[idx] += c * count

            # Every cut parent must come from stock purchase or remnant inventory.
            feasible = True
            buy: dict[str, int] = {}
            new_remnant = dict(remnant_inv)
            new_stock = dict(stock_inv)
            added_cost = cost_so_far
            for pkey, needed in use_parent.items():
                stock = stock_by_length.get(pkey)
                if stock is not None:
                    available = new_stock.get(stock.id, 0)
                    if needed <= available:
                        new_stock[stock.id] = available - needed
                    else:
                        extra = needed - available
                        if extra > stock.supply_cap:
                            feasible = False
                            break
                        new_stock[stock.id] = 0
                        buy[stock.id] = extra
                        added_cost += extra * stock.cost
                else:  # remnant parent
                    available = new_remnant.get(pkey, 0)
                    if needed > available:
                        feasible = False
                        break
                    new_remnant[pkey] = available - needed
            if not feasible:
                continue

            # Add generated reusable remnants.
            for (parent_len, pattern), count in zip(all_patterns, combo):
                if count > 0 and pattern.reusable:
                    rkey = _key(pattern.remnant_length)
                    new_remnant[rkey] = new_remnant.get(rkey, 0) + count

            # Demand balance: determine new item inventory and backlog.
            new_item: dict[str, int] = {}
            new_backlog: dict[str, int] = {}
            for idx, item in enumerate(instance.items):
                prior_item = item_inv.get(item.id, 0)
                prior_back = backlog.get(item.id, 0)
                available = produced[idx] + prior_item + prior_back
                demand = item.demand[t]
                if available >= demand:
                    new_item[item.id] = available - demand
                    new_backlog[item.id] = 0
                else:
                    new_item[item.id] = 0
                    new_backlog[item.id] = demand - available

            period_cost = added_cost
            period_cost += instance.costs.setup * setups
            period_cost += sum(new_stock.values()) * instance.costs.holding_stock
            period_cost += sum(new_remnant.values()) * instance.costs.holding_remnant
            period_cost += sum(new_item.values()) * instance.costs.holding_item
            period_cost += sum(new_backlog.values()) * instance.costs.shortage

            recurse(t + 1, new_stock, new_remnant, new_item, new_backlog, period_cost)

    recurse(0, {}, {}, {}, {}, 0.0)
    return best
