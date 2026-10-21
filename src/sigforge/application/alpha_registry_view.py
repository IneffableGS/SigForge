"""Read-only hypothesis registry view over the Alpha Lifecycle Ledger.

Shared by the research bridge (``api``) and the research copilot. Nothing here
writes the on-disk ledger: restores run over an in-memory COPY.
"""

from __future__ import annotations

import dataclasses
import sqlite3
from pathlib import Path
from typing import Any

LEDGER_DB_NAME = "alpha_lifecycle.db"  # same file `sf alpha` uses (cli/alpha.py _paths)


@dataclasses.dataclass
class RegistryView:
    registry: Any
    ledger: Any
    present: set[str]
    source: str

    def hypotheses(self) -> list[Any]:
        return [h for h in self.registry.all() if h.hypothesis_id in self.present]


def readonly_ledger_copy(data_dir: Path) -> Any:
    """In-memory ``LifecycleLedger`` holding a ``?mode=ro`` backup of the on-disk ledger.

    An empty in-memory ledger when ``data_dir/LEDGER_DB_NAME`` does not exist
    (no file is created). The source file is never written.
    """
    from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger

    copy = LifecycleLedger(":memory:")
    path = Path(data_dir) / LEDGER_DB_NAME
    if not path.is_file():
        return copy
    source = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        source.backup(copy._conn)  # noqa: SLF001 - read-only snapshot into the copy
    finally:
        source.close()
    return copy


def hypothesis_registry_view(sf: Any) -> RegistryView | None:
    """``sf.hypothesis_registry`` when wired, else a restore over a ledger COPY.

    ``HypothesisRegistry`` appends creation events for builtins missing from
    the ledger; restoring over an in-memory copy (and only for builtins the
    ledger already holds) keeps the GET free of writes to the source ledger.
    """
    from sigforge.layer7_evolution.alpha.hypothesis_registry import (
        HypothesisRegistry,
        restore_from_ledger,
    )
    from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger

    wired = getattr(sf, "hypothesis_registry", None)
    if wired is not None:
        return RegistryView(wired, wired.ledger, set(wired.ledger.replay()), "hypothesis-registry")
    data_dir = getattr(sf, "data_dir", None)
    if data_dir is None:
        return None
    path = Path(data_dir) / LEDGER_DB_NAME
    if not path.is_file():
        return None
    copy = readonly_ledger_copy(Path(data_dir))
    present = set(copy.replay())
    builtins = HypothesisRegistry(ledger=LifecycleLedger(":memory:")).all()
    registry = restore_from_ledger(copy, hypotheses=[h for h in builtins if h.hypothesis_id in present])
    return RegistryView(registry, copy, present, f"alpha-lifecycle-ledger:{path.name}")
