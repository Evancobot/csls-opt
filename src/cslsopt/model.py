"""Solver-agnostic MILP model construction for integrated CSLS.

The module builds a neutral :class:`ModelData` (variables, linear constraints,
objective) plus the enumerated cutting patterns. It never imports a solver, so
a new backend only needs a new adapter in ``solve.py``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .instance import Instance

_EPS = 1e-6
_KEY_DIGITS = 6


def _key(length: float) -> float:
    """Normalise a length so equal values share one remnant / stock class."""
    return round(length, _KEY_DIGITS)


@dataclass(frozen=True)
class Pattern:
    """One cutting pattern on one parent material length class."""

    id: int
    parent_length: float
    counts: tuple[int, ...]  # items cut, aligned to instance.items order
    remnant_length: float
    reusable: bool

    @property
    def pieces(self) -> int:
        return sum(self.counts)


@dataclass
class ParentClass:
    """A cuttable material length class (purchasable stock or a remnant)."""

    length: float
    is_remnant: bool
    stock_id: str | None = None  # set for purchasable stock classes
    patterns: list[Pattern] = field(default_factory=list)


@dataclass(frozen=True)
class Variable:
    name: str
    kind: str  # "integer" | "binary" | "continuous"
    lb: float
    ub: float


@dataclass(frozen=True)
class Constraint:
    name: str
    terms: tuple[tuple[float, str], ...]
    sense: str  # "<=" | "==" | ">="
    rhs: float


@dataclass
class ModelData:
    instance: Instance
    parents: list[ParentClass]
    variables: dict[str, Variable]
    constraints: list[Constraint]
    objective_terms: list[tuple[float, str]]
    # Lookups populated for solution decoding.
    pattern_by_name: dict[str, Pattern] = field(default_factory=dict)
    pattern_parents: dict[str, float] = field(default_factory=dict)

    @property
    def objective_sense(self) -> str:
        return "minimize"


def _used_length(counts: tuple[int, ...], item_lengths: list[float], kerf: float) -> float:
    pieces = sum(counts)
    if pieces == 0:
        return 0.0
    material = sum(c * length for c, length in zip(counts, item_lengths))
    return material + kerf * (pieces - 1)


def enumerate_patterns(
    parent_length: float,
    item_lengths: list[float],
    kerf: float,
    pattern_limit: int,
    start_id: int,
) -> list[Pattern]:
    """Enumerate every feasible non-empty pattern on one parent length."""
    patterns: list[Pattern] = []
    n = len(item_lengths)
    counts = [0] * n

    def dfs(index: int) -> None:
        if len(patterns) >= pattern_limit:
            raise PatternLimitError(
                f"pattern enumeration exceeded pattern_limit={pattern_limit}; "
                "a column-generation approach is required at this size"
            )
        if index == n:
            if sum(counts) == 0:
                return
            used = _used_length(tuple(counts), item_lengths, kerf)
            if used > parent_length + _EPS:
                return
            remnant = parent_length - used
            patterns.append((tuple(counts), remnant))
            return
        # Analytical upper bound for copies of this item, accounting for the
        # kerf added per extra piece. Closed-form (no probing loop) so the
        # enumeration always terminates even when one copy cannot fit.
        prior_pieces = sum(counts[:index])
        prior_material = sum(
            counts[j] * item_lengths[j] for j in range(index)
        )
        # Used length with c copies of this item:
        #   prior_material + c * L + kerf * (prior_pieces + c - 1)
        # (the kerf term only applies once the first piece exists).
        if prior_pieces == 0:
            # First piece: c * L + kerf * (c - 1) <= parent_length
            numerator = parent_length + kerf
            denominator = item_lengths[index] + kerf
        else:
            base = prior_material + kerf * (prior_pieces - 1)
            numerator = parent_length - base
            denominator = item_lengths[index] + kerf
        max_copies = max(0, int(numerator // denominator)) if denominator > 0 else 0
        max_copies = min(max_copies, pattern_limit)

        for copies in range(max_copies + 1):
            counts[index] = copies
            dfs(index + 1)
        counts[index] = 0

    dfs(0)
    result: list[Pattern] = []
    for pid, (count_tuple, remnant) in enumerate(patterns):
        result.append(Pattern(start_id + pid, parent_length, count_tuple, remnant, False))
    return result


class PatternLimitError(RuntimeError):
    """Raised when exhaustive pattern enumeration exceeds the safety cap."""


def build_parent_classes(instance: Instance) -> list[ParentClass]:
    """Discover stock and reachable remnant length classes and their patterns.

    Remnant classes are found by fixed-point iteration: cutting a parent can
    yield a reusable leftover length, which becomes a new cuttable parent until
    no new reusable length appears.
    """
    item_lengths = [item.length for item in instance.items]
    kerf = instance.cutting.kerf
    limit = instance.cutting.pattern_limit
    min_remnant = instance.cutting.min_remnant_length
    reuse = instance.allow_remnant_reuse

    # Seed with purchasable stock classes, keyed by normalised length.
    classes: dict[float, ParentClass] = {}
    for stock in instance.stock:
        key = _key(stock.length)
        if key in classes:  # two stock types of identical length share patterns
            classes[key].stock_id = classes[key].stock_id or stock.id
            continue
        classes[key] = ParentClass(length=stock.length, is_remnant=False, stock_id=stock.id)

    next_id = 0
    pending = list(classes.keys())
    while pending:
        key = pending.pop(0)
        parent = classes[key]
        if parent.patterns:
            continue
        found = enumerate_patterns(parent.length, item_lengths, kerf, limit, next_id)
        next_id += len(found)
        for pattern in found:
            reusable = reuse and pattern.remnant_length + _EPS >= min_remnant and pattern.pieces > 0
            pattern = Pattern(
                pattern.id,
                pattern.parent_length,
                pattern.counts,
                pattern.remnant_length,
                reusable,
            )
            parent.patterns.append(pattern)
            if reusable:
                rkey = _key(pattern.remnant_length)
                if rkey not in classes:
                    classes[rkey] = ParentClass(length=pattern.remnant_length, is_remnant=True)
                    pending.append(rkey)
    return list(classes.values())


def build_model(instance: Instance) -> ModelData:
    """Construct the neutral MILP model for a CSLS instance."""
    parents = build_parent_classes(instance)
    t_count = instance.periods
    variables: dict[str, Variable] = {}
    constraints: list[Constraint] = []
    objective: list[tuple[float, str]] = []

    stock_by_id = {s.id: s for s in instance.stock}
    # Map normalised length -> parent class for remnant routing.
    parent_by_key = {_key(p.length): p for p in parents}

    def add_var(name: str, kind: str, lb: float = 0.0, ub: float = float("inf")) -> None:
        variables[name] = Variable(name, kind, lb, ub)

    pattern_names: list[str] = []
    # x: pieces cut per pattern per period; z: pattern setup binary.
    for parent in parents:
        for pattern in parent.patterns:
            pname = f"x_p{pattern.id}"
            pattern_names.append(pname)
            for t in range(t_count):
                add_var(f"{pname}_t{t}", "integer", 0.0)
                add_var(f"z_p{pattern.id}_t{t}", "binary", 0.0, 1.0)

    # q: purchased stock per stock type per period.
    for stock in instance.stock:
        for t in range(t_count):
            add_var(f"q_{stock.id}_t{t}", "integer", 0.0, float(stock.supply_cap))

    # Stock inventory per stock type per period.
    for stock in instance.stock:
        for t in range(t_count):
            add_var(f"Is_{stock.id}_t{t}", "integer", 0.0)

    # Remnant inventory per remnant parent class per period.
    remnant_parents = [p for p in parents if p.is_remnant]
    for parent in remnant_parents:
        rkey = _key(parent.length)
        for t in range(t_count):
            add_var(f"R_{rkey}_t{t}", "integer", 0.0)

    # Finished-item inventory and backlog.
    for item in instance.items:
        for t in range(t_count):
            add_var(f"Ii_{item.id}_t{t}", "integer", 0.0)
            add_var(f"b_{item.id}_t{t}", "integer", 0.0)

    def prev(name: str, t: int) -> str | None:
        return f"{name}_t{t - 1}" if t > 0 else None

    # 1. Purchasable stock flow: I_s,t = I_s,t-1 + q_s,t - sum x on that parent.
    for stock in instance.stock:
        parent = parent_by_key[_key(stock.length)]
        cut_names = [f"x_p{p.id}" for p in parent.patterns]
        for t in range(t_count):
            terms: list[tuple[float, str]] = [(1.0, f"Is_{stock.id}_t{t}")]
            if t > 0:
                terms.append((-1.0, f"Is_{stock.id}_t{t-1}"))
            terms.append((-1.0, f"q_{stock.id}_t{t}"))
            for pname in cut_names:
                terms.append((1.0, f"{pname}_t{t}"))
            constraints.append(Constraint(f"stockflow_{stock.id}_t{t}", tuple(terms), "==", 0.0))

    # 2. Remnant flow: R_m,t = R_m,t-1 + generated - consumed on parent m.
    for parent in remnant_parents:
        rkey = _key(parent.length)
        consumed = [f"x_p{p.id}" for p in parent.patterns]
        # Patterns (on any parent) whose reusable remnant lands on this length.
        generated: list[str] = []
        for other in parents:
            for pattern in other.patterns:
                if pattern.reusable and _key(pattern.remnant_length) == rkey:
                    generated.append(f"x_p{pattern.id}")
        for t in range(t_count):
            terms = [(1.0, f"R_{rkey}_t{t}")]
            if t > 0:
                terms.append((-1.0, f"R_{rkey}_t{t-1}"))
            for pname in generated:
                terms.append((-1.0, f"{pname}_t{t}"))
            for pname in consumed:
                terms.append((1.0, f"{pname}_t{t}"))
            constraints.append(Constraint(f"remflow_{rkey}_t{t}", tuple(terms), "==", 0.0))

    # 3. Demand balance with backlog.
    big_m = float(sum(sum(i.demand) for i in instance.items)) + 1.0
    for idx, item in enumerate(instance.items):
        producing: list[tuple[int, str]] = []
        for parent in parents:
            for pattern in parent.patterns:
                if pattern.counts[idx] > 0:
                    producing.append((pattern.counts[idx], f"x_p{pattern.id}"))
        for t in range(t_count):
            terms: list[tuple[float, str]] = []
            for coeff, pname in producing:
                terms.append((float(coeff), f"{pname}_t{t}"))
            if t > 0:
                terms.append((1.0, f"Ii_{item.id}_t{t-1}"))
                terms.append((1.0, f"b_{item.id}_t{t-1}"))
            terms.append((-1.0, f"Ii_{item.id}_t{t}"))
            terms.append((1.0, f"b_{item.id}_t{t}"))
            constraints.append(
                Constraint(f"demand_{item.id}_t{t}", tuple(terms), "==", float(item.demand[t]))
            )

    # 4. Setup linkage x <= M * z.
    for parent in parents:
        for pattern in parent.patterns:
            for t in range(t_count):
                terms = [
                    (1.0, f"x_p{pattern.id}_t{t}"),
                    (-big_m, f"z_p{pattern.id}_t{t}"),
                ]
                constraints.append(Constraint(f"setup_p{pattern.id}_t{t}", tuple(terms), "<=", 0.0))

    # 5. Objective.
    for stock in instance.stock:
        for t in range(t_count):
            objective.append((stock.cost, f"q_{stock.id}_t{t}"))
            objective.append((instance.costs.holding_stock, f"Is_{stock.id}_t{t}"))
    for parent in remnant_parents:
        rkey = _key(parent.length)
        for t in range(t_count):
            objective.append((instance.costs.holding_remnant, f"R_{rkey}_t{t}"))
    for item in instance.items:
        for t in range(t_count):
            objective.append((instance.costs.holding_item, f"Ii_{item.id}_t{t}"))
            objective.append((instance.costs.shortage, f"b_{item.id}_t{t}"))
    for parent in parents:
        for pattern in parent.patterns:
            for t in range(t_count):
                objective.append((instance.costs.setup, f"z_p{pattern.id}_t{t}"))

    pattern_by_name: dict[str, Pattern] = {}
    pattern_parents: dict[str, float] = {}
    for parent in parents:
        for pattern in parent.patterns:
            name = f"x_p{pattern.id}"
            pattern_by_name[name] = pattern
            pattern_parents[name] = parent.length

    return ModelData(
        instance=instance,
        parents=parents,
        variables=variables,
        constraints=constraints,
        objective_terms=objective,
        pattern_by_name=pattern_by_name,
        pattern_parents=pattern_parents,
    )
