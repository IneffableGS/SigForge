from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

from sigforge.application.data_gate import DataGatePath, evaluate_data_gate
from sigforge.core.config.settings import DataGateSettings
from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer1_data.quality import FieldStatus, assess_data_quality
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer2_forecast.training.artifact import (
    artifact_path_for,
    load_artifact_metadata,
)
from sigforge.layer3_research.schema import Research
from sigforge.layer3_scenario.schema import ScenarioForecast

if TYPE_CHECKING:
    from sigforge.core.config.settings import LayerHealthSettings, SigForgeSettings
    from sigforge.layer2_forecast.engine import ForecastEngine
    from sigforge.layer6_memory.store import MemoryStore


class LayerCheck(BaseModel):
    layer: str
    ok: bool
    message: str = ""
    details: dict[str, Any] = Field(default_factory=dict)


class LayerHealthReport(BaseModel):
    ok: bool
    checks: list[LayerCheck] = Field(default_factory=list)
    blocked_at: str | None = None


class LayerHealthError(RuntimeError):
    """Raised when a pipeline layer fails health checks — analyze/trade must not proceed."""

    def __init__(self, message: str, *, layer: str, report: LayerHealthReport) -> None:
        super().__init__(message)
        self.layer = layer
        self.report = report


def _forbidden(status: FieldStatus, cfg: LayerHealthSettings) -> bool:
    return status.value in set(cfg.forbidden_field_statuses)


def _is_optional_field(field: str, cfg: LayerHealthSettings) -> bool:
    return field in set(cfg.optional_data_fields)


def _record_field_issue(
    *,
    field: str,
    message: str,
    cfg: LayerHealthSettings,
    messages: list[str],
    details: dict[str, Any],
) -> None:
    if _is_optional_field(field, cfg):
        details.setdefault("optional_field_warnings", []).append(message)
        return
    messages.append(message)


def _collect_source_errors(snapshot: MarketSnapshot) -> list[tuple[str, str]]:
    errors: list[tuple[str, str]] = []
    sources = snapshot.metadata.get("sources") or {}
    if not isinstance(sources, dict):
        return errors
    for name, meta in sources.items():
        if not isinstance(meta, dict):
            continue
        if err := meta.get("error"):
            errors.append((str(name), str(err)))
        raw_fb = meta.get("fallback_errors")
        if raw_fb is None:
            continue
        if isinstance(raw_fb, list):
            for item in raw_fb:
                errors.append((str(name), str(item)))
        else:
            errors.append((str(name), str(raw_fb)))
    return errors


def check_l1_data(
    snapshot: MarketSnapshot,
    cfg: LayerHealthSettings,
    *,
    mode: str = "paper",
    path: DataGatePath = DataGatePath.ANALYZE,
    data_gate_settings: DataGateSettings | None = None,
    min_ohlcv_bars: int = 10,
) -> LayerCheck:
    quality = assess_data_quality(snapshot)
    details: dict[str, Any] = {
        "score": quality.score,
        "core_score": quality.core_score,
        "context_score": quality.context_score,
        "warnings": list(quality.warnings),
        "blocks": {k: v.model_dump() for k, v in quality.blocks.items()},
    }
    messages: list[str] = []
    gate_enabled = data_gate_settings is not None and data_gate_settings.enabled

    if gate_enabled:
        src_errors = _collect_source_errors(snapshot)
        if src_errors:
            details["source_errors"] = [{"field": n, "error": e} for n, e in src_errors]
        verdict = evaluate_data_gate(
            quality=quality,
            mode=mode,
            path=path,
            source_errors=src_errors,
            settings=data_gate_settings,
            ohlcv_bars=len(snapshot.ohlcv),
            min_bars=min_ohlcv_bars,
        )
        gate_dump = verdict.model_dump()
        details["data_gate"] = gate_dump
        snapshot.metadata["data_gate"] = gate_dump
        snapshot.metadata["data_quality"] = quality.model_dump()

        # Dual-gate transition: min_data_quality_score is warning-only while data_gate owns pass/fail.
        if quality.score < cfg.min_data_quality_score:
            warn = (
                f"数据质量分 {quality.score} 低于阈值 {cfg.min_data_quality_score}"
            )
            details.setdefault("warnings", []).append(warn)
            messages.append(warn)

        if verdict.reasons:
            messages.append(f"data_gate={verdict.verdict} reasons={verdict.reasons}")

        if path == DataGatePath.ANALYZE:
            ok = not verdict.abort_analyze
        elif path == DataGatePath.TRADE_OPEN:
            # Soft block (verdict=block) must not abort data layer — closes still need to
            # reach should_block_open_for_data_gate; only unusable bars / placeholder fail hard.
            ok = not verdict.abort_analyze
        else:
            ok = True

        if ok and not messages:
            msg = "L1 数据质量通过"
        elif ok:
            msg = "; ".join(messages)
        else:
            msg = "; ".join(messages) if messages else f"data_gate blocked ({verdict.verdict})"
        return LayerCheck(layer="L1", ok=ok, message=msg, details=details)

    if quality.score < cfg.min_data_quality_score:
        messages.append(
            f"数据质量分 {quality.score} 低于阈值 {cfg.min_data_quality_score}"
        )

    for field in cfg.required_data_fields:
        block = quality.blocks.get(field)
        if block is None:
            _record_field_issue(
                field=field,
                message=f"缺少数据字段评估: {field}",
                cfg=cfg,
                messages=messages,
                details=details,
            )
            continue
        if _forbidden(block.status, cfg):
            _record_field_issue(
                field=field,
                message=f"{field} 状态为 {block.status.value}（不允许）",
                cfg=cfg,
                messages=messages,
                details=details,
            )
        if cfg.block_ohlcv_fallback and field == "ohlcv" and block.status == FieldStatus.FALLBACK:
            messages.append(f"OHLCV 使用了备用数据源 ({block.source or 'fallback'})")

    if cfg.block_source_errors:
        src_errors = _collect_source_errors(snapshot)
        if src_errors:
            details["source_errors"] = [{"field": n, "error": e} for n, e in src_errors]
            for name, err in src_errors:
                _record_field_issue(
                    field=name,
                    message=f"{name} 拉取错误: {err[:120]}",
                    cfg=cfg,
                    messages=messages,
                    details=details,
                )
                if "451" in err and not _is_optional_field(name, cfg):
                    messages.append("检测到 HTTP 451（地区限制），禁止在受限数据源下分析/下单")

    ok = not messages
    return LayerCheck(
        layer="L1",
        ok=ok,
        message="; ".join(messages) if messages else "L1 数据质量通过",
        details=details,
    )


def _ml_artifact_is_bootstrap(artifact_dir: str, symbol: str, horizon: int) -> bool:
    path = artifact_path_for(artifact_dir, symbol, horizon=horizon)
    meta = load_artifact_metadata(path)
    if not meta:
        return False
    return bool(meta.get("bootstrap"))


def check_l2_forecast(
    forecast: Forecast,
    settings: SigForgeSettings,
    engine: ForecastEngine | None,
    *,
    symbol: str,
    horizon: int,
    cfg: LayerHealthSettings,
) -> LayerCheck:
    messages: list[str] = []
    details: dict[str, Any] = {"model_health": dict(forecast.model_health)}

    registered = set(engine._models.keys()) if engine else set()
    details["registered_models"] = sorted(registered)

    if cfg.forbid_l2_fallback:
        fallbacks = [mid for mid, st in forecast.model_health.items() if st == "fallback"]
        if fallbacks:
            messages.append(f"L2 模型处于 fallback: {', '.join(fallbacks)}")

    models_cfg = settings.forecast.models
    if cfg.require_ml_direction_ok and "ml-direction" in models_cfg and settings.forecast.prediction.enabled:
        if "ml-direction" not in registered:
            messages.append(
                "ml-direction 未注册（无 .joblib 产物）；请运行 `sf forecast-train`"
            )
        else:
            status = forecast.model_health.get("ml-direction")
            if status not in ("ok",):
                messages.append(f"ml-direction 状态为 {status!r}，需要 ok")
            if cfg.reject_bootstrap_artifacts:
                art_dir = settings.forecast.prediction.artifact_dir
                if _ml_artifact_is_bootstrap(art_dir, symbol, horizon):
                    messages.append(
                        "ml-direction 使用 bootstrap 合成数据训练，禁止用于分析/下单"
                    )

    for model_id in cfg.required_l2_models:
        if model_id not in registered:
            messages.append(f"必需 L2 模型未注册: {model_id}")
        elif forecast.model_health.get(model_id) != "ok":
            messages.append(f"必需 L2 模型 {model_id} 非 ok")

    ok = not messages
    return LayerCheck(
        layer="L2",
        ok=ok,
        message="; ".join(messages) if messages else "L2 预测层通过",
        details=details,
    )


def check_l3_scenario(
    scenario: ScenarioForecast | None,
    settings: SigForgeSettings,
    cfg: LayerHealthSettings,
) -> LayerCheck:
    if not settings.scenario.enabled:
        return LayerCheck(layer="L3.5", ok=True, message="scenario 已禁用，跳过")
    if not cfg.require_scenario_when_enabled:
        return LayerCheck(layer="L3.5", ok=True, message="scenario 门禁未启用")
    if scenario is None:
        return LayerCheck(
            layer="L3.5",
            ok=False,
            message="Scenario 未产出（L3.5 被跳过）；请确认 scenario.run_only_when_news=false",
        )
    return LayerCheck(
        layer="L3.5",
        ok=True,
        message="L3.5 Scenario 通过",
        details={"engine": scenario.engine, "rounds": scenario.rounds},
    )


def check_l3_research(research: Research, cfg: LayerHealthSettings) -> LayerCheck:
    if research.confidence < cfg.min_research_confidence:
        return LayerCheck(
            layer="L3",
            ok=False,
            message=f"L3 Research 置信度过低: {research.confidence:.2f} < {cfg.min_research_confidence}",
            details={"confidence": research.confidence},
        )
    return LayerCheck(
        layer="L3",
        ok=True,
        message="L3 Research 通过",
        details={"confidence": research.confidence, "sentiment": research.sentiment_score},
    )


def check_l6_memory_preflight(
    memory: MemoryStore | None,
    cfg: LayerHealthSettings,
) -> LayerCheck:
    if not cfg.require_memory_operational:
        return LayerCheck(layer="L6", ok=True, message="L6 预检未启用")
    if memory is None:
        return LayerCheck(layer="L6", ok=False, message="MemoryStore 未配置")
    mode = getattr(memory, "_embedding_mode", None)
    if mode == "fake":
        return LayerCheck(
            layer="L6",
            ok=False,
            message="L6 embedding 为 fake（ARM/无 API Key）；请配置 OPENAI_API_KEY 或 embedding_backend: local",
            details={"embedding_mode": mode},
        )
    return LayerCheck(
        layer="L6",
        ok=True,
        message="L6 Memory 可用",
        details={"embedding_mode": mode or "unknown"},
    )


def check_l6_memory_recall(
    reasoning_chain: list[Any],
    cfg: LayerHealthSettings,
) -> LayerCheck:
    if not cfg.require_memory_query:
        return LayerCheck(layer="L6", ok=True, message="L6 query 门禁未启用")
    steps = [
        s
        for s in reasoning_chain
        if getattr(s, "step", None) == "memory_recall" or (isinstance(s, dict) and s.get("step") == "memory_recall")
    ]
    if not steps:
        return LayerCheck(
            layer="L6",
            ok=False,
            message="L4 未执行 memory.query（L6 半闭环）；记忆未注入决策",
        )
    step = steps[0]
    summary = getattr(step, "summary", None) or (step.get("summary") if isinstance(step, dict) else "")
    return LayerCheck(
        layer="L6",
        ok=True,
        message="L6 memory.query 已执行",
        details={"recall_summary": str(summary)[:200], "docs_found": "empty" not in str(summary).lower()},
    )


def build_report(checks: list[LayerCheck]) -> LayerHealthReport:
    blocked = next((c.layer for c in checks if not c.ok), None)
    return LayerHealthReport(ok=blocked is None, checks=checks, blocked_at=blocked)


def require_healthy(checks: list[LayerCheck], cfg: LayerHealthSettings) -> LayerHealthReport:
    report = build_report(checks)
    if not cfg.enabled or report.ok:
        return report
    failed = next(c for c in checks if not c.ok)
    raise LayerHealthError(
        f"层健康检查失败 [{failed.layer}]: {failed.message}",
        layer=failed.layer,
        report=report,
    )


def assess_static_layer_health(
    settings: SigForgeSettings,
    *,
    memory: MemoryStore | None = None,
    forecast_engine: ForecastEngine | None = None,
) -> LayerHealthReport:
    """Offline probe for admin doctor — no full analyze run."""
    cfg = settings.layer_health
    checks: list[LayerCheck] = []
    checks.append(check_l6_memory_preflight(memory, cfg))

    if cfg.require_ml_direction_ok and settings.forecast.prediction.enabled:
        from sigforge.layer2_forecast.training.bootstrap import ml_artifacts_present

        art_dir = settings.forecast.prediction.artifact_dir
        registered = set(forecast_engine._models.keys()) if forecast_engine else set()
        ok = "ml-direction" in registered or ml_artifacts_present(art_dir)
        msg = "ml-direction 已注册" if ok else "ml-direction 无 artifact / 未注册"
        if ok and cfg.reject_bootstrap_artifacts and ml_artifacts_present(art_dir):
            for sym in settings.symbols[:3]:
                for h in settings.forecast.multi_horizon.horizons or [settings.forecast.default_horizon]:
                    if _ml_artifact_is_bootstrap(art_dir, sym, h):
                        ok = False
                        msg = "ml-direction 为 bootstrap 合成模型"
                        break
        checks.append(
            LayerCheck(layer="L2", ok=ok, message=msg, details={"artifact_dir": art_dir})
        )

    if settings.scenario.enabled and cfg.require_scenario_when_enabled:
        checks.append(
            LayerCheck(
                layer="L3.5",
                ok=not settings.scenario.run_only_when_news,
                message=(
                    "scenario.run_only_when_news=false"
                    if not settings.scenario.run_only_when_news
                    else "run_only_when_news=true 可能导致 L3.5 跳过"
                ),
            )
        )

    return build_report(checks)
