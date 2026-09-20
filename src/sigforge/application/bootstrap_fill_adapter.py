"""``execution_fills`` -> ``RealFill`` adapter for Bootstrap Measurement.

Read-only projection of the EXISTING execution truth:

* it never contacts the exchange, never writes ``execution_fills`` and never
  touches historical rows
* a fill can only be consumed after it is explicitly BOUND to a measurement
  that already exists in the bootstrap store (append-only binding; a second,
  different declaration fails closed)
* a fill already bound to another measurement can never be reused
* malformed rows keep the existing fail-closed behaviour of
  ``parse_execution_fill`` (NULL provenance stays NULL - never zero-filled)

Because binding requires a pre-existing bootstrap measurement, the historical
pilot fills (``23271204159:1`` / ``23291391107:1``) can never be promoted into
Bootstrap Measurement evidence by the mere existence of this adapter.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from sigforge.application.bootstrap_measurement_store import (
    BootstrapMeasurementStore,
    BootstrapMeasurementStoreError,
)
from sigforge.application.economic_lifecycle import RealFill, parse_execution_fill

REASON_MEASUREMENT_NOT_FOUND = "MEASUREMENT_NOT_FOUND"
REASON_FILL_BINDING_MISSING = "FILL_BINDING_MISSING"
REASON_FILL_NOT_FOUND = "FILL_NOT_FOUND"
REASON_FILL_ALREADY_BOUND = "FILL_ALREADY_BOUND_TO_ANOTHER_MEASUREMENT"


class BootstrapFillAdapterError(RuntimeError):
    """Fail-closed adapter error (machine-readable reason)."""


FillReader = Callable[[str], Mapping[str, Any] | None]


def repository_fill_reader(repository: Any) -> FillReader:
    """Adapt a repository exposing ``get_fill(fill_id)`` into a reader."""

    def _read(fill_id: str) -> Mapping[str, Any] | None:
        row = repository.get_fill(fill_id)
        return row if isinstance(row, Mapping) else None

    return _read


def bind_measurement_fills(
    *,
    store: BootstrapMeasurementStore,
    measurement_id: str,
    entry_fill_ids: Sequence[str],
    exit_fill_ids: Sequence[str] = (),
) -> dict:
    """Declare (append-only) which real fills belong to one measurement."""
    measurement = store.find_measurement(measurement_id)
    if measurement is None:
        raise BootstrapFillAdapterError(f"{REASON_MEASUREMENT_NOT_FOUND}:{measurement_id}")
    return store.append_fill_binding(
        {
            "measurement_id": measurement_id,
            "authorization_id": str(measurement.get("authorization_id") or ""),
            "entry_fill_ids": list(entry_fill_ids),
            "exit_fill_ids": list(exit_fill_ids),
        }
    )


def load_bound_measurement_fills(
    *,
    store: BootstrapMeasurementStore,
    fill_reader: FillReader,
    measurement_id: str,
) -> tuple[RealFill, ...]:
    """Read the bound real fills of one measurement (fail-closed)."""
    binding = store.fill_binding(measurement_id)
    if binding is None:
        raise BootstrapFillAdapterError(
            f"{REASON_FILL_BINDING_MISSING}:{measurement_id}"
        )
    entry_ids = tuple(str(value) for value in binding.get("entry_fill_ids") or ())
    exit_ids = tuple(str(value) for value in binding.get("exit_fill_ids") or ())
    if not entry_ids:
        raise BootstrapFillAdapterError(f"{REASON_FILL_BINDING_MISSING}:{measurement_id}")

    _assert_not_bound_elsewhere(
        store=store, measurement_id=measurement_id, fill_ids=entry_ids + exit_ids
    )

    fills: list[RealFill] = []
    for fill_id in entry_ids + exit_ids:
        row = fill_reader(fill_id)
        if row is None:
            raise BootstrapFillAdapterError(f"{REASON_FILL_NOT_FOUND}:{fill_id}")
        try:
            fills.append(parse_execution_fill(row))
        except BootstrapMeasurementStoreError:  # pragma: no cover - defensive
            raise
        except Exception as exc:  # noqa: BLE001 - malformed fill fails closed
            raise BootstrapFillAdapterError(f"MALFORMED_FILL:{fill_id}") from exc
    return tuple(fills)


def measurement_fill_ids(
    *, store: BootstrapMeasurementStore, measurement_id: str
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Read-only: the declared (entry, exit) fill ids of one measurement."""
    binding = store.fill_binding(measurement_id)
    if binding is None:
        return (), ()
    return (
        tuple(str(value) for value in binding.get("entry_fill_ids") or ()),
        tuple(str(value) for value in binding.get("exit_fill_ids") or ()),
    )


def _assert_not_bound_elsewhere(
    *,
    store: BootstrapMeasurementStore,
    measurement_id: str,
    fill_ids: Sequence[str],
) -> None:
    wanted = {str(fill_id) for fill_id in fill_ids}
    for row in store.fill_bindings():
        other = str(row.get("measurement_id") or "")
        if other == measurement_id:
            continue
        other_ids = {
            str(value)
            for value in tuple(row.get("entry_fill_ids") or ())
            + tuple(row.get("exit_fill_ids") or ())
        }
        overlap = wanted.intersection(other_ids)
        if overlap:
            raise BootstrapFillAdapterError(
                f"{REASON_FILL_ALREADY_BOUND}:{sorted(overlap)[0]}:{other}"
            )
