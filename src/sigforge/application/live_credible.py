from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sigforge.application.profile_router import resolve_layer_health
from sigforge.layer2_forecast.registry_report import forecast_registry_status
from sigforge.layer2_forecast.training.artifact import artifact_path_for

if TYPE_CHECKING:
    from sigforge.application.factory import SigForgeApp

LIVE_CREDIBLE_PROFILE = "live_credible"
# Floor for preflight — matches P0/cloud runbook (60–70), not a hard 80.
# Actual runtime gate still uses config layer_health.min_data_quality_score.
_MIN_PREFLIGHT_QUALITY_SCORE = 60


@dataclass
class PreflightCheck:
    name: str
    ok: bool
    message: str
    hint: str = ""


@dataclass
class LivePreflightReport:
    symbol: str
    profile: str
    ok: bool
    checks: list[PreflightCheck] = field(default_factory=list)

    def lines(self) -> list[str]:
        out = [f"live-preflight {self.symbol} profile={self.profile} ok={self.ok}"]
        for c in self.checks:
            mark = "OK" if c.ok else "FAIL"
            line = f"  [{mark}] {c.name}: {c.message}"
            if c.hint and not c.ok:
                line += f" — {c.hint}"
            out.append(line)
        return out


def ml_artifact_ready(settings, symbol: str, *, horizons: list[int] | None = None) -> PreflightCheck:
    art_dir = Path(settings.forecast.prediction.artifact_dir)
    base = symbol.split(":", 1)[0]
    hs = horizons or list(settings.forecast.multi_horizon.horizons or [settings.forecast.default_horizon])
    missing: list[int] = []
    for h in hs:
        path = artifact_path_for(art_dir, base, horizon=h)
        if not path.exists():
            missing.append(h)
    if not missing:
        return PreflightCheck(
            name="ml-direction artifact",
            ok=True,
            message=f"joblib present for horizons {hs}",
        )
    return PreflightCheck(
        name="ml-direction artifact",
        ok=False,
        message=f"missing horizons {missing} under {art_dir}",
        hint=f"sf forecast-train {base} --all-horizons",
    )


def run_live_preflight(app: SigForgeApp, symbol: str, *, profile: str = LIVE_CREDIBLE_PROFILE) -> LivePreflightReport:
    """Static checks before live-credible analyze/trade (no full analysis pipeline run)."""
    settings = app.settings
    checks: list[PreflightCheck] = []
    # Effective ml-direction requirement: per-profile override may set
    # require_ml_direction_ok=false (runtime layer-health already treats it as
    # an optional ML-health gate). The preflight mirrors that semantics.
    effective_lh = (
        resolve_layer_health(settings, profile)
        if profile
        else settings.layer_health
    )
    require_ml = bool(effective_lh.require_ml_direction_ok)

    if not settings.layer_health.enabled:
        checks.append(
            PreflightCheck(
                name="layer_health",
                ok=False,
                message="layer_health.enabled is false",
                hint="set layer_health.enabled: true in config/sigforge.yaml",
            )
        )
    else:
        lh = resolve_layer_health(settings, profile)
        score_ok = lh.min_data_quality_score >= _MIN_PREFLIGHT_QUALITY_SCORE
        checks.append(
            PreflightCheck(
                name="layer_health profile",
                ok=score_ok,
                message=(
                    f"min_score={lh.min_data_quality_score} "
                    f"require_ml={lh.require_ml_direction_ok} "
                    f"require_scenario={lh.require_scenario_when_enabled}"
                ),
                hint=(
                    ""
                    if score_ok
                    else (
                        f"set layer_health.min_data_quality_score >= "
                        f"{_MIN_PREFLIGHT_QUALITY_SCORE} "
                        f"(P0/cloud may use 60–70; runtime still uses the configured score)"
                    )
                ),
            )
        )

    registry = forecast_registry_status(settings.forecast, app.forecast_engine)
    for model_id in ("kronos-small", "macro-timesfm", "chronos-2", "ml-direction"):
        # Only require models that are configured (or always require ml-direction)
        if model_id == "ml-direction" and not require_ml:
            continue
        if model_id != "ml-direction" and model_id not in settings.forecast.models:
            # also accept aliases present in models list
            aliases = {
                "kronos-small": {"kronos-small", "kronos"},
                "macro-timesfm": {"macro-timesfm", "timesfm", "macro"},
                "chronos-2": {"chronos-2", "amazon-chronos", "chronos2"},
            }
            if not (aliases.get(model_id, {model_id}) & set(settings.forecast.models)):
                continue
        info = registry["models"].get(model_id, {})
        registered = info.get("registered", False)
        status = info.get("status", "unknown")
        ok = registered and status not in {"disabled", "missing_artifact", "not_registered", "deprecated"}
        hint = info.get("hint", "")
        if model_id == "kronos-small" and registered and not ok:
            hint = hint or 'pip install -e ".[forecast]" and ensure Kronos repo (auto_clone or KRONOS_REPO_PATH)'
        if model_id == "macro-timesfm" and registered:
            ok = True
            status = "registered"
        if model_id == "chronos-2" and registered:
            ok = True  # allow heuristic fallback when package missing
            status = status if status != "unknown" else "registered"
            hint = hint or 'pip install -e ".[chronos]" for real Chronos-2'
        checks.append(
            PreflightCheck(
                name=f"L2 {model_id}",
                ok=ok,
                message=f"status={status} registered={registered}",
                hint=hint,
            )
        )

    if require_ml:
        checks.append(ml_artifact_ready(settings, symbol))

    if not settings.evolution.debate_llm_enabled and profile == LIVE_CREDIBLE_PROFILE:
        prof = settings.analysis.profiles.get(profile)
        want_llm = prof and prof.runtime and prof.runtime.debate_llm
        if want_llm:
            checks.append(
                PreflightCheck(
                    name="debate_llm",
                    ok=False,
                    message="evolution.debate_llm_enabled is false",
                    hint="set evolution.debate_llm_enabled: true and configure OPENAI_API_KEY",
                )
            )

    api_key = __import__("os").getenv("OPENAI_API_KEY", "") or __import__("os").getenv("LLM_API_KEY", "")
    if profile == LIVE_CREDIBLE_PROFILE and not api_key.strip():
        checks.append(
            PreflightCheck(
                name="llm_api_key",
                ok=False,
                message="OPENAI_API_KEY / LLM_API_KEY not set",
                hint="required for L3 LLM + optional debate_llm",
            )
        )

    ok = all(c.ok for c in checks)
    return LivePreflightReport(symbol=symbol, profile=profile, ok=ok, checks=checks)


def require_live_preflight(app: SigForgeApp, symbol: str, *, profile: str = LIVE_CREDIBLE_PROFILE) -> None:
    report = run_live_preflight(app, symbol, profile=profile)
    if report.ok:
        return
    failed = [c for c in report.checks if not c.ok]
    msg = "; ".join(f"{c.name}: {c.message}" for c in failed)
    raise RuntimeError(f"live-preflight failed for {symbol}: {msg}")
