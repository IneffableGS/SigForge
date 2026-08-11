"""Phase B1 - Production Alpha Signal Pipeline: runtime wiring seam.

AnalyzeService.analyze(alpha_provider=None) default equivalence and the
run_council forwarding seam (advisory; default decision path unchanged).
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from sigforge.application.factory import AnalyzeService, build_paper_app


@pytest.mark.asyncio
async def test_analyze_default_equivalence_with_provider_none(tmp_path) -> None:
    app = build_paper_app(
        data_dir=tmp_path / "data",
        with_execution=False,
        static_data=True,
    )
    service = AnalyzeService(app)
    baseline = await service.analyze("BTC/USDT")
    with_provider = await service.analyze(
        "BTC/USDT",
        alpha_provider=lambda _symbol, _horizon, _regime: [],
    )
    assert baseline.decision.action == with_provider.decision.action
    assert baseline.intent.intent_type.value == with_provider.intent.intent_type.value
    assert baseline.intent.symbol == with_provider.intent.symbol
    assert baseline.report.symbol == with_provider.report.symbol
    assert baseline.report.timeframe == with_provider.report.timeframe
    assert baseline.report.core_conclusion == with_provider.report.core_conclusion
    # The provider returned no signals: no alpha shadow may appear.
    assert with_provider.state.get("alpha_signals") is None
    assert with_provider.state.get("alpha_shadow") is None


@pytest.mark.asyncio
async def test_run_council_forwards_alpha_resolver() -> None:
    from sigforge.application.decision_pipeline import run_council

    captured: dict = {}

    async def fake_analyze(*_args, **kwargs) -> tuple[dict, None]:
        captured.update(kwargs)
        return {"decision": None}, None

    app = SimpleNamespace(decision=SimpleNamespace(analyze=fake_analyze))
    marker = lambda _s, _r: {"eligible": []}  # noqa: E731
    await run_council(
        app,
        "BTC/USDT",
        snapshot=SimpleNamespace(),
        forecast=None,
        research=None,
        scenario=None,
        trace_id="t1",
        alpha_resolver=marker,
    )
    assert captured.get("alpha_resolver") is marker
