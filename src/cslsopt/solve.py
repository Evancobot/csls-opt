"""HiGHS backend adapter and result decoding.

The solver consumes the neutral :class:`ModelData` produced by ``model.py`` and
returns a plain :class:`SolveResult`, keeping the model layer backend-free.
This backend targets the highspy column/row API (addCol / addRow) and applies
integrality separately via changeColIntegrality.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import highspy
import numpy as np

from .model import ModelData


@dataclass
class SolveResult:
    status: str  # "optimal" | "feasible" | "time_limit" | "infeasible" | "unbounded" | "unknown"
    objective: float | None
    gap: float | None
    solve_time_s: float
    values: dict[str, float] = field(default_factory=dict)
    message: str = ""

    @property
    def is_feasible(self) -> bool:
        return self.status in {"optimal", "feasible"}


def _coalesce(*values: float | None) -> float | None:
    for value in values:
        if value is not None:
            return value
    return None


def solve(model: ModelData, time_limit_s: float | None = None) -> SolveResult:
    """Build and solve the HiGHS model from neutral :class:`ModelData`."""
    highs = highspy.Highs()
    highs.setOptionValue("output_flag", False)
    if time_limit_s is not None:
        highs.setOptionValue("time_limit", float(time_limit_s))

    obj_coeff = {name: 0.0 for name in model.variables}
    for coeff, name in model.objective_terms:
        obj_coeff[name] += coeff

    # Columns are added as continuous; integrality is applied afterwards.
    col_index: dict[str, int] = {}
    integer_flags: list[tuple[int, bool]] = []  # (column index, is_binary)
    for position, (name, var) in enumerate(model.variables.items()):
        ub = var.ub
        highs.addVar(var.lb, ub)  # two-arg overload creates one column
        col_index[name] = position
        if var.kind in ("integer", "binary"):
            integer_flags.append((position, var.kind == "binary"))

    for position, is_binary in integer_flags:
        integrality = highspy.HighsVarType.kInteger
        highs.changeColIntegrality(position, integrality)

    # Rows reference columns by integer index.
    for con in model.constraints:
        indices = np.array([col_index[name] for _, name in con.terms], dtype=np.int32)
        if con.sense == ">=":
            coefficients = np.array([-coeff for coeff, _ in con.terms], dtype=np.float64)
            highs.addRow(-highspy.kHighsInf, -con.rhs, len(indices), indices, coefficients)
        elif con.sense == "<=":
            coefficients = np.array([coeff for coeff, _ in con.terms], dtype=np.float64)
            highs.addRow(-highspy.kHighsInf, con.rhs, len(indices), indices, coefficients)
        else:
            coefficients = np.array([coeff for coeff, _ in con.terms], dtype=np.float64)
            highs.addRow(con.rhs, con.rhs, len(indices), indices, coefficients)

    # Objective coefficients and sense (scalar column API in this highspy build).
    for position, name in enumerate(model.variables.keys()):
        highs.changeColCost(position, float(obj_coeff[name]))
    highs.changeObjectiveSense(highspy.ObjSense.kMinimize)

    start = time.perf_counter()
    highs.run()
    elapsed = time.perf_counter() - start

    model_status = highs.getModelStatus()
    info = highs.getInfo()
    solution = highs.getSolution()

    def info_value(attr: str) -> float | None:
        return getattr(info, attr, None)

    if model_status == highspy.HighsModelStatus.kOptimal:
        status = "optimal"
    elif model_status == highspy.HighsModelStatus.kInfeasible:
        status = "infeasible"
    elif model_status == highspy.HighsModelStatus.kUnbounded:
        status = "unbounded"
    elif model_status == highspy.HighsModelStatus.kTimeLimit:
        status = "time_limit"
    else:
        status = "unknown"

    col_values = list(solution.col_value)
    has_incumbent = len(col_values) == len(model.variables) and any(
        abs(v) > 1e-9 for v in col_values
    )
    if status in {"infeasible", "unbounded", "unknown"} and not has_incumbent:
        return SolveResult(
            status=status,
            objective=None,
            gap=None,
            solve_time_s=elapsed,
            message=f"HiGHS model status: {model_status}",
        )
    if status in {"unknown", "time_limit"} and has_incumbent:
        # A feasible incumbent exists but optimality was not proven in time.
        status = "feasible"
    elif status == "time_limit":
        return SolveResult(
            status="time_limit",
            objective=None,
            gap=None,
            solve_time_s=elapsed,
            message=f"HiGHS model status: {model_status} (no incumbent returned)",
        )

    values = {name: float(value) for name, value in zip(model.variables.keys(), col_values)}
    objective = _coalesce(info_value("objective_function_value"))
    mip_gap = _coalesce(info_value("mip_gap"))
    return SolveResult(
        status=status,
        objective=objective,
        gap=mip_gap,
        solve_time_s=elapsed,
        values=values,
        message=f"HiGHS model status: {model_status}",
    )
