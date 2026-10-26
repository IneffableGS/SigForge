"""Compatibility alias: ``wave2b`` was renamed to ``mean_reversion_cost_sensitivity``.

Kept only because hash-locked preregistered research code imports this
path (docs/architecture/naming-conventions.md §5). New code imports the
new module; this alias resolves to the very same module object."""

import sys

from sigforge.layer7_evolution.research import mean_reversion_cost_sensitivity as _impl

sys.modules[__name__] = _impl
