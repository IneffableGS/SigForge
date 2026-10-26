"""Compatibility entry: ``python -m sigforge.cli.experiment0`` -> ``experiment_operator``.

The operator CLI for experiment ``exp-0`` now lives in
``sigforge.cli.experiment_operator``. This path stays because Human Gate
records, runbooks and operator prompts cite the old command; importing it
yields the very same module object (so gate constants cannot diverge).
"""

import sys

from sigforge.cli import experiment_operator as _impl

if __name__ == "__main__":
    raise SystemExit(_impl.main())
sys.modules[__name__] = _impl
