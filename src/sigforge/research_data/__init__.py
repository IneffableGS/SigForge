"""Research-scope data infrastructure.

This package is intentionally NOT wired into any production path. It provides
independent adapters that produce canonical research datasets consumable by
the existing research evaluator contract.

No module in this package imports layer5_execution, application, core,
risk/oms/approval, or any production trading path.
"""

from . import canonical, cryptohftdata

__all__ = ["canonical", "cryptohftdata"]
