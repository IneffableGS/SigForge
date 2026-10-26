"""Compatibility alias: ``wave2a`` was renamed to ``regime_mean_reversion``.

Kept only because hash-locked preregistered research code imports this
path (docs/architecture/naming-conventions.md §5). New code imports the
new module; this alias resolves to the very same module object."""

import sys

from sigforge.layer7_evolution.research import regime_mean_reversion as _impl

sys.modules[__name__] = _impl
