from __future__ import annotations

import json
import re
import warnings
from dataclasses import dataclass

from sigforge.intelligence.llm_client import create_chat_client, llm_configured
from sigforge.core.config.settings import load_sigforge_settings

from sigforge.layer1_data.models import MarketSnapshot, NewsItem
from sigforge.layer2_factor.registry import ALL_FACTOR_IDS
from sigforge.layer2_factor.research import build_factor_report
from sigforge.layer2_factor.store import FactorPanelStore


@dataclass
class FactorHypothesis:
    symbol: str
    description: str
    factor_id: str
    rationale: str = ""
    source: str = "rule"


@dataclass
class HypothesisEvaluation:
    hypothesis: FactorHypothesis
    ic_mean: float | None
    ic_ir: float | None
    sample_n: int
    decay_delta: float | None
    passed: bool
    message: str = ""


def _rule_hypothesis(symbol: str, snapshot: MarketSnapshot) -> FactorHypothesis:
    deriv = snapshot.derivatives or {}
    if deriv.get("liquidation_heatmap_bias"):
        return FactorHypothesis(
            symbol=symbol,
            description="Liquidation heatmap bias predicts short-horizon returns",
            factor_id="liq_bias",
            rationale="derivatives heatmap present",
            source="rule",
        )
    if snapshot.funding_rate is not None and abs(float(snapshot.funding_rate)) > 0.0003:
        return FactorHypothesis(
            symbol=symbol,
            description="Extreme funding rate mean-reverts",
            factor_id="funding_zscore",
            rationale=f"funding={snapshot.funding_rate}",
            source="rule",
        )
    return FactorHypothesis(
        symbol=symbol,
        description="7d momentum continuation",
        factor_id="return_7d",
        rationale="default momentum hypothesis",
        source="rule",
    )


async def generate_factor_hypothesis(
    symbol: str,
    snapshot: MarketSnapshot,
    news: list[NewsItem] | None = None,
    *,
    use_llm: bool = True,
    model: str = "gpt-4o-mini",
) -> FactorHypothesis:
    """Generate a factor hypothesis (legacy single-shot generator).

    DEPRECATED since A2 M4: use the Draft Pipeline
    (sigforge.layer7_evolution.alpha.draft). Kept as the Legacy Adapter for
    regression tests, output alignment, and gray migration until A2 exit.
    """
    warnings.warn(
        "generate_factor_hypothesis is deprecated (A2 M4): use the Draft "
        "Pipeline (sigforge.layer7_evolution.alpha.draft) instead. Kept as "
        "Legacy Adapter until A2 exit.",
        DeprecationWarning,
        stacklevel=2,
    )
    settings = load_sigforge_settings()
    if not use_llm or not llm_configured(settings.llm):
        return _rule_hypothesis(symbol, snapshot)

    client = create_chat_client(settings.llm)
    if client is None:
        return _rule_hypothesis(symbol, snapshot)
    if model:
        client.model = model

    headlines = "\n".join(f"- {n.title}" for n in (news or [])[:5]) or "- (none)"
    factor_list = ", ".join(ALL_FACTOR_IDS[:20])
    prompt = f"""Propose one crypto factor hypothesis for {symbol}.
Available factor ids: {factor_list}
Funding: {snapshot.funding_rate}
Fear/Greed: {snapshot.fear_greed_index}
News:
{headlines}

Return JSON: {{"factor_id": "<id from list>", "description": "...", "rationale": "..."}}"""

    try:
        raw = await client.chat(system="Factor researcher. JSON only.", user=prompt)
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        data = json.loads(match.group(0) if match else raw)
        factor_id = str(data.get("factor_id", "return_7d"))
        if factor_id not in ALL_FACTOR_IDS:
            factor_id = "return_7d"
        return FactorHypothesis(
            symbol=symbol,
            description=str(data.get("description", "")),
            factor_id=factor_id,
            rationale=str(data.get("rationale", "")),
            source="llm",
        )
    except Exception:
        return _rule_hypothesis(symbol, snapshot)


def evaluate_hypothesis(
    store: FactorPanelStore,
    hypothesis: FactorHypothesis,
    *,
    exchange: str,
    horizon: str = "4h",
    window_days: int = 30,
    min_ic: float = 0.02,
) -> HypothesisEvaluation:
    report = build_factor_report(
        store,
        exchange=exchange,
        factor_id=hypothesis.factor_id,
        horizon=horizon,
        window_days=window_days,
    )
    ic_mean = report.ic.ic_mean
    passed = ic_mean is not None and abs(ic_mean) >= min_ic and report.ic.sample_n >= 5
    msg = ""
    if report.ic.sample_n == 0:
        msg = "no factor panel; run factor compute"
    elif not passed:
        msg = f"|IC| below {min_ic} or insufficient samples"
    return HypothesisEvaluation(
        hypothesis=hypothesis,
        ic_mean=ic_mean,
        ic_ir=report.ic.ic_ir,
        sample_n=report.ic.sample_n,
        decay_delta=report.decay.decay_delta,
        passed=passed,
        message=msg,
    )
