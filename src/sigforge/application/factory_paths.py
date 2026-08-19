"""SigForge app assembly ? path/artifact rebasing utilities (D020 behavior-neutral split)."""

from __future__ import annotations

from pathlib import Path

from sigforge.core.config.settings import SigForgeSettings


def _resolve_signal_bridge_path(settings: SigForgeSettings, data_dir: Path) -> Path:
    return _resolve_bridge_path(
        Path(settings.execution.freqtrade.signal_bridge), data_dir
    )


def _resolve_bridge_path(bridge_path: Path, data_dir: Path) -> Path:
    """Single SignalBridge path convention (S1-A).

    Canonical profile-data design: config paths are repo-relative
    (``data/sigforge_signals.db``). The default repo data dir keeps that path
    as-is (``data/sigforge_signals.db``); an isolated profile data dir rebases
    the repo-relative path under the active data root
    (``data/<profile>/data/sigforge_signals.db``) so a profile run never
    reads/writes canonical state. Absolute paths are kept unchanged.
    """
    if bridge_path.is_absolute():
        return bridge_path
    if bridge_path.parts and bridge_path.parts[0] == data_dir.name:
        return bridge_path
    return data_dir / bridge_path


def signal_store_path(data_dir: Path) -> Path:
    """Canonical SignalStore DB location for a data dir.

    Contract (Sprint 2A): SignalStore lives at ``<data_dir>/sigforge_signals.db``
    while SignalBridge lives at the resolver path (``<data_dir>/data/...`` for
    isolated profiles). The default repo data dir intentionally shares one
    file (both stores' tables coexist there); isolated profiles keep them in
    distinct files.
    """
    return data_dir / "sigforge_signals.db"


def _rebase_artifact_dir(
    settings: SigForgeSettings | None,
    data_dir: Path,
) -> SigForgeSettings | None:
    """Rebase ``forecast.prediction.artifact_dir`` under the active data dir.

    Mirror of the SignalBridge resolver convention: absolute paths stay;
    repo-relative ``data/...`` paths keep their identity for the default data
    dir (name ``data``) and are rebased under isolated profile dirs.
    """
    if settings is None:
        return None
    forecast = getattr(settings, "forecast", None)
    if forecast is None:
        return settings
    prediction = getattr(forecast, "prediction", None)
    if prediction is None:
        return settings
    raw = Path(prediction.artifact_dir)
    if raw.is_absolute():
        return settings
    # Idempotency: an earlier rebase (e.g. build_app already rebased, then
    # _build_cognitive_stack rebases again) must not nest the path twice.
    # ``data/<profile>/data/models`` must stay put rather than becoming
    # ``data/<profile>/data/<profile>/data/models``.
    try:
        raw.resolve().relative_to(data_dir.resolve())
    except ValueError:
        pass
    else:
        return settings
    resolved = data_dir / raw
    return settings.model_copy(
        update={
            "forecast": forecast.model_copy(
                update={
                    "prediction": prediction.model_copy(
                        update={"artifact_dir": str(resolved)}
                    )
                }
            )
        }
    )
