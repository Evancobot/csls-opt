"""CSLS-Opt: open-source toolkit for integrated cutting-stock and lot-sizing.

Package layout (planned):
    model.py     - solver-agnostic MILP model construction
    solve.py     - backend adapter (HiGHS / CBC / Gurobi)
    diagnose.py  - optimality gap, infeasibility (IIS), shadow prices
    cli.py       - command line entry point

This package intentionally contains no domain-specific (e.g. shipyard) field
names; industry data enters only through replaceable adapters.
"""

__version__ = "0.1.0"
