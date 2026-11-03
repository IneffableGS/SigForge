"""Explicit replay-seam classification (Q-06).

Governed research replay needs a ``ReplayManifest`` plus an admitted
``ResearchDataAdmission``. The legacy entry points stay available for legacy
tooling -- they are NOT deleted -- but they are classified as
``legacy_non_admissible`` and can never produce a governed data layer → research-unit layer outcome.

Mirrors the shape of ``execution_seam_classification``: one explicit table, an
unknown path is an error (never a silent default).
"""

from __future__ import annotations

from sigforge.contracts.research_eligibility import ResearchDataAdmission

CLASS_GOVERNED = "governed"
CLASS_LEGACY_NON_ADMISSIBLE = "legacy_non_admissible"
CLASS_REPLAY_SOURCE_READER = "replay_source_reader"
CLASS_MEASUREMENT_SCOPE = "measurement_scope"

_REPLAY_CLASSIFICATIONS: dict[str, str] = {
    # legacy bar replay: no dataset identity, no ReplayManifest (Q-06)
    "replay_backtest": CLASS_LEGACY_NON_ADMISSIBLE,
    "full_replay_backtest": CLASS_LEGACY_NON_ADMISSIBLE,
    "execution_backtest": CLASS_LEGACY_NON_ADMISSIBLE,
    "backtest_spine": CLASS_LEGACY_NON_ADMISSIBLE,
    # resolve_research_paths(None) reads live-updated files instead of an
    # immutable dataset: legacy, non-admissible, kept for legacy tooling.
    "research_paths_live_fallback": CLASS_LEGACY_NON_ADMISSIBLE,
    # reads only the declared local dataset files (keeps dataset identity)
    "l1_acquisition_iter_quote_rows": CLASS_REPLAY_SOURCE_READER,
    "binance_ws_self_collected_provider": CLASS_REPLAY_SOURCE_READER,
    # the measurement plane replays venue fills under its own scope
    "futures_measurement_replay": CLASS_MEASUREMENT_SCOPE,
    # the only governed seam: requires an admitted ResearchDataAdmission
    "l1_research_data_admission": CLASS_GOVERNED,
}

#: Every seam that may stay in use but can never yield a governed admission.
LEGACY_NON_ADMISSIBLE_PATHS: tuple[str, ...] = tuple(
    sorted(
        path
        for path, cls in _REPLAY_CLASSIFICATIONS.items()
        if cls == CLASS_LEGACY_NON_ADMISSIBLE
    )
)


class ReplayClassificationError(RuntimeError):
    """A replay seam failed its governed admission requirement."""


def classify_replay_path(path: str) -> str:
    """Return the governed class of a known replay seam."""
    try:
        return _REPLAY_CLASSIFICATIONS[path.strip().lower()]
    except KeyError as exc:
        raise ValueError(f"unknown replay path: {path!r}") from exc


def is_governed_replay_path(path: str) -> bool:
    return classify_replay_path(path) == CLASS_GOVERNED


def assert_governed_replay(
    *, path: str, admission: ResearchDataAdmission | None
) -> None:
    """Fail-closed gate for a governed replay.

    A legacy seam never passes, and a governed seam needs an admitted admission
    -- which in turn required a ReplayManifest, dataset identity, a Research
    Requirement and an eligibility verdict.
    """
    classification = classify_replay_path(path)
    if classification != CLASS_GOVERNED:
        raise ReplayClassificationError(
            f"LEGACY_REPLAY_NOT_ADMISSIBLE:{classification}"
        )
    if admission is None:
        raise ReplayClassificationError("RESEARCH_DATA_ADMISSION_REQUIRED")
    if not admission.admitted:
        raise ReplayClassificationError(
            "RESEARCH_DATA_ADMISSION_NOT_ADMITTED:"
            + ",".join(admission.verdict.reasons)
        )


__all__ = [
    "CLASS_GOVERNED",
    "CLASS_LEGACY_NON_ADMISSIBLE",
    "CLASS_MEASUREMENT_SCOPE",
    "CLASS_REPLAY_SOURCE_READER",
    "LEGACY_NON_ADMISSIBLE_PATHS",
    "ReplayClassificationError",
    "assert_governed_replay",
    "classify_replay_path",
    "is_governed_replay_path",
]
