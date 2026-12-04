"""CSLS-Opt: open-source toolkit for integrated cutting-stock and lot-sizing.

Package layout:
    instance.py  - declarative, validated instance data model
    model.py     - pattern enumeration + solver-agnostic MILP construction
    brute.py     - independent brute-force reference solver for tiny instances
    solve.py     - HiGHS backend adapter and result decoding
    diagnose.py  - optimality gap, infeasibility (IIS), shadow prices (planned)
    cli.py       - command line entry point (planned)

This package intentionally contains no domain-specific (e.g. shipyard) field
names; industry data enters only through replaceable adapters.
"""

__version__ = "0.4.0"

from .instance import Instance, StockType, ItemDemand, CuttingParams, Costs
from .model import (
    Pattern,
    ParentClass,
    ModelData,
    build_model,
    build_parent_classes,
    enumerate_patterns,
)
from .solve import SolveResult, solve
from .brute import brute_force_optimal_cost
from .io_json import (
    InstanceLoadError,
    load_instance,
    loads_instance,
    dump_instance,
    dumps_instance,
)
from .generator import GeneratorError, generate_instance
from .baselines import (
    BaselineResult,
    SEQUENTIAL,
    NO_REUSE,
    FULL,
    STRATEGIES,
    run_strategy,
    run_all_strategies,
    material_utilisation,
)

__all__ = [
    "Instance",
    "StockType",
    "ItemDemand",
    "CuttingParams",
    "Costs",
    "Pattern",
    "ParentClass",
    "ModelData",
    "build_model",
    "build_parent_classes",
    "enumerate_patterns",
    "SolveResult",
    "solve",
    "brute_force_optimal_cost",
    "InstanceLoadError",
    "load_instance",
    "loads_instance",
    "dump_instance",
    "dumps_instance",
    "GeneratorError",
    "generate_instance",
    "BaselineResult",
    "SEQUENTIAL",
    "NO_REUSE",
    "FULL",
    "STRATEGIES",
    "run_strategy",
    "run_all_strategies",
    "material_utilisation",
]
