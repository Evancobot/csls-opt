"""Pytest bootstrap: make the top-level reference ``adapters`` package importable.

The toolkit itself is imported from ``src`` (configured via pyproject
``pythonpath``); the example domain adapters live at the repository root and
are intentionally not part of the installed ``cslsopt`` package.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
