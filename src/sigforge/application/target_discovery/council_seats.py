"""Domain-isolated Multi-Seat Research Evaluators and Non-Linear Conflict Arbitrator.

Implements:
1. Strict blind-pass domain isolation (each seat reads ONLY its projected ``EvidenceItem`` slice).
2. Pure deterministic quantitative scoring baselines (100% reproducible from frozen bundles).
3. Optional Grounded LLM Dual-Mode nuance (temperature=0, strict evidence_id allowlist, +/-12pt bounded delta).
4. Conflict-aware Moderator synthesis: confidence/freshness renormalization, hype-without-structure cap,
   cross-seat dispersion penalty, and critical risk veto gate.
"""
from __future__ import annotations

import asyncio
import json
import math
from typing import Any

from sigforge.application.target_discovery.models import (
    EvidenceItem,
    SEAT_META,
    SeatAssessment,
)
from sigforge.intelligence import llm_client


def _clamp(val: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, float(val)))


def _project_evidence(items: list[EvidenceItem], domain: str) -> list[EvidenceItem]:
    return [i for i in items if i.domain == domain]


def _pick_ids(items: list[EvidenceItem], polarity: str | None = None) -> list[str]:
    return [i.evidence_id for i in items if polarity is None or i.polarity == polarity]


def _ev_refs(items: list[EvidenceItem], ids: list[str]) -> list[dict[str, Any]]:
    wanted = set(ids)
    return [
        {"id": i.evidence_id, "label": i.label, "summary": i.summary, "source": i.source}
        for i in items
        if i.evidence_id in wanted
    ]


def _evaluate_catalyst(bundle: dict[str, Any], items: list[EvidenceItem]) -> SeatAssessment:
    qv = float(bundle.get("quote_volume_24h") or 0.0)
    st = bundle.get("struct") or {}
    vol_surge = float(st.get("volume_surge_ratio_24h") or 1.0)
    pings = int(st.get("volume_ping_count") or 0)
    att_item = next((i for i in items if i.label in ("新闻舆情与全市场注意力", "舆情与关注度")), None)
    ann_item = next((i for i in items if i.label == "Binance 近期上线/公告事件"), None)

    score = 38.0
    score += min(28.0, max(0.0, (vol_surge - 0.9) * 18.0))
    score += min(16.0, pings * 4.5)
    if qv >= 200_000_000:
        score += 8.0
    elif qv >= 60_000_000:
        score += 4.0

    cov = "PARTIAL"
    conf = 0.65
    h24 = 0.0
    h72 = 0.0
    rank_trades = 0.0
    has_social = False
    if att_item:
        val = att_item.value or {}
        h24 = float(val.get("headlines_24h") or 0)
        h72 = float(val.get("headlines_72h") or 0)
        rank_trades = float(val.get("rank_trade_count_pct") or 0.0)
        score += min(10.0, h24 * 4.0)
        if val.get("trending_rank"):
            has_social = True
            score += max(3.0, 12.0 - float(val["trending_rank"]))
        if val.get("wiki_surge_ratio") and float(val["wiki_surge_ratio"]) >= 1.3:
            has_social = True
            score += 5.0
        if h72 > 0:
            has_social = True
        if rank_trades >= 85.0:
            score += 6.0
        elif rank_trades >= 65.0:
            score += 3.0
        if has_social or val.get("news_db_status") == "FULL":
            cov = "FULL"
            conf = 0.78 if has_social else 0.72
    if ann_item:
        score += 7.0
        cov = "FULL"
        conf = max(conf, 0.80)

    support_ids = _pick_ids(items, "support") or [i.evidence_id for i in items[:1]]
    obj_ids: list[str] = []
    risks: list[str] = []
    if vol_surge < 1.1 and pings == 0:
        obj_ids.extend(i.evidence_id for i in items[:1])
    if h72 > 0 and h24 == 0:
        risks.append("直指新闻仅存在于24~72h窗口，近24h暂无新增事件延续")

    cat_parts = [f"24h 量能相对72h基线 {vol_surge:.2f}x（1m买盘脉冲 {pings} 次）"]
    if rank_trades > 0:
        cat_parts.append(f"全市场成交笔数 P{rank_trades:.0f} 分位")
    if ann_item:
        cat_parts.append("叠加 Binance 公告事件")
    elif has_social:
        cat_parts.append("叠加外部新闻/热搜催化" if h24 > 0 else "含24~72h旧闻关注（近24h主要靠盘面成交驱动）")
    else:
        cat_parts.append("外部RSS未直接点名该币，主要由盘面成交与关注度分位驱动")

    return SeatAssessment(
        seat_id="catalyst",
        name=SEAT_META["catalyst"]["name"],
        domain="catalyst",
        base_weight=SEAT_META["catalyst"]["base_weight"],
        effective_weight=0.0,
        score=round(_clamp(score), 2),
        confidence=round(min(0.95, conf), 2),
        coverage=cov,
        method="deterministic",
        rationale="，".join(cat_parts) + "。",
        support_evidence=_ev_refs(items, support_ids),
        objection_evidence=_ev_refs(items, obj_ids),
        risks=risks,
        cited_evidence_ids=[i.evidence_id for i in items],
        signals={
            "vol_surge": vol_surge,
            "volume_pings": pings,
            "has_social_news": has_social,
            "rank_trade_count_pct": rank_trades,
        },
    )


def _recommend_archetype(st: dict[str, Any]) -> tuple[str, int, int, str]:
    divs = st.get("recent_divergences") or []
    align = str(st.get("divergence_alignment") or "")
    adx = float(st.get("adx_14_1h") or 18.0)
    atr_exp = float(st.get("atr_expansion_ratio") or 1.0)
    if divs and "conflict" in align:
        if adx >= 24.0 and atr_exp >= 1.15:
            return "generic_strategy", 5, 60, "1h与15m背离方向存在冲突，趋势动能占优，改配通用多周期趋势过滤规则"
        return "generic_strategy", 15, 60, "1h与15m背离方向冲突（大级别与次级反抽反向），改配15m/60m通用位置过滤规则"
    if divs and adx < 32.0:
        return "divergence_reversal", 5, 60, "5m/1h 多周期背离方向一致且 S/R 反转结构清晰，适配大背离反转或带背离规则"
    if adx >= 25.0 and atr_exp >= 1.15:
        return "generic_strategy", 5, 60, "ADX 与波动率同步扩张，趋势结构较连贯，适配通用规则动量/SuperTrend突破"
    return "generic_strategy", 15, 60, "呈中低波震荡或宽幅切换结构，适合通用多周期 RSI/布林带均值回归规则"


def _evaluate_structure(bundle: dict[str, Any], items: list[EvidenceItem]) -> SeatAssessment:
    st = bundle.get("struct") or {}
    atr_pct = float(st.get("atr_pct_1h") or 0.0)
    atr_exp = float(st.get("atr_expansion_ratio") or 1.0)
    adx = float(st.get("adx_14_1h") or 15.0)
    wick = float(st.get("wick_ratio_24h") or 0.5)
    divs = st.get("recent_divergences") or []
    align = str(st.get("divergence_alignment") or "")

    score = 42.0
    if 0.6 <= atr_pct <= 4.5:
        score += 18.0
    elif 0.35 <= atr_pct < 0.6:
        score += 9.0
    score += min(16.0, max(0.0, (atr_exp - 0.95) * 20.0))
    if adx >= 24.0:
        score += 12.0
    elif adx >= 18.0:
        score += 6.0
    if divs:
        if "conflict" in align:
            score -= 6.0
        else:
            score += min(14.0, len(divs) * 7.0)
    if wick >= 0.68:
        score -= 14.0

    arch, exec_tf, htf, arch_reason = _recommend_archetype(st)
    support_ids = _pick_ids(items, "support") or [i.evidence_id for i in items[:2]]
    risks: list[str] = []
    if wick >= 0.62:
        risks.append(f"24h平均影线占比 {wick:.1%} ≥警戒线0.62，易出现假突破扫损")
    if "conflict" in align:
        risks.append("跨周期背离方向冲突（1h与15m反向），回测前需确认主趋势还是次级反抽")
    conf = 0.84 if int(st.get("bars_1h") or 0) >= 100 else 0.65
    if "conflict" in align:
        conf = max(0.55, conf - 0.10)
    atr_state = "扩张" if atr_exp >= 1.15 else ("收缩" if atr_exp <= 0.85 else "平稳")
    return SeatAssessment(
        seat_id="structure",
        name=SEAT_META["structure"]["name"],
        domain="structure",
        base_weight=SEAT_META["structure"]["base_weight"],
        effective_weight=0.0,
        score=round(_clamp(score), 2),
        confidence=round(conf, 2),
        coverage="FULL" if int(st.get("bars_1h") or 0) >= 90 else "PARTIAL",
        method="deterministic",
        rationale=f"1h ATR={atr_pct:.2f}%（较72h中位数{atr_state} {atr_exp:.2f}x），ADX={adx:.1f}。{arch_reason}。",
        support_evidence=_ev_refs(items, support_ids),
        objection_evidence=_ev_refs(items, [i.evidence_id for i in items if i.polarity == "objection"]),
        risks=risks,
        cited_evidence_ids=[i.evidence_id for i in items],
        signals={
            "archetype": arch,
            "exec_tf": exec_tf,
            "htf": htf,
            "atr_pct_1h": atr_pct,
            "adx_14_1h": adx,
            "divergences": divs,
            "divergence_alignment": align or "none",
        },
    )


def _evaluate_derivatives(bundle: dict[str, Any], items: list[EvidenceItem]) -> SeatAssessment:
    oi_item = next(
        (i for i in items if i.label in ("持仓量四象限归因与资金费率分布", "持仓量与资金费率结构")), None
    )
    ratio_item = next((i for i in items if i.label == "多空比与主动成交失衡"), None)
    liq_item = next((i for i in items if i.label == "24h 合约清算清洗"), None)

    oi_val = (oi_item.value if oi_item else {}) or {}
    rat_val = (ratio_item.value if ratio_item else {}) or {}
    liq_val = (liq_item.value if liq_item else {}) or {}

    oi_chg = oi_val.get("oi_chg_24h_pct")
    oi_attr = oi_val.get("oi_attribution") or ""
    signed_funding_bps = float(oi_val.get("funding_bps") or 0.0)
    abs_funding_bps = abs(signed_funding_bps)
    taker = rat_val.get("taker_ratio")
    top_pos = rat_val.get("top_pos_ls")
    ls_notes = rat_val.get("divergence_notes") or []
    total_liq = float(liq_val.get("total_usd") or 0.0)

    score = 45.0
    if oi_chg is not None:
        score += min(18.0, abs(float(oi_chg)) * 0.9)
    if taker is not None:
        imb = abs(float(taker) - 1.0)
        score += min(14.0, imb * 45.0)
    if abs_funding_bps >= 1.5:
        score += min(10.0, abs_funding_bps * 1.5)
    if total_liq >= 500_000:
        score += min(12.0, math.log10(max(total_liq, 1.0) / 100_000.0) * 6.0)

    has_cov = sum(1 for v in (oi_chg, taker, total_liq if liq_item else None) if v is not None)
    cov = "FULL" if has_cov >= 2 and liq_item else ("PARTIAL" if has_cov >= 1 else "UNAVAILABLE")
    conf = 0.85 if cov == "FULL" else (0.72 if (cov == "PARTIAL" and top_pos is not None) else (0.68 if cov == "PARTIAL" else 0.0))
    if cov == "UNAVAILABLE":
        score_out: float | None = None
        rationale = "缺少 OI / 主动成交与清算数据源覆盖。"
    else:
        score_out = round(_clamp(score), 2)
        oi_note = f"（{oi_attr}）" if oi_attr else ""
        rationale = (
            f"OI 24h变动 {oi_chg if oi_chg is not None else '--'}%{oi_note}，Taker 买/卖比 {taker if taker is not None else '--'}，"
            f"有符号费率 {signed_funding_bps:+.2f} bps"
            + (f"，24h清算 ${total_liq / 1e6:.2f}M。" if liq_item else "（暂无 Coinalyze 爆仓记录）。")
        )
    support_ids = _pick_ids(items, "support") or [i.evidence_id for i in items[:1]]
    risks = [str(n) for n in ls_notes]
    obj_ids = [ratio_item.evidence_id] if (ratio_item and ls_notes) else []
    return SeatAssessment(
        seat_id="derivatives",
        name=SEAT_META["derivatives"]["name"],
        domain="derivatives",
        base_weight=SEAT_META["derivatives"]["base_weight"],
        effective_weight=0.0,
        score=score_out,
        confidence=round(conf, 2),
        coverage=cov,
        method="deterministic",
        rationale=rationale,
        support_evidence=_ev_refs(items, support_ids),
        objection_evidence=_ev_refs(items, obj_ids),
        risks=risks,
        cited_evidence_ids=[i.evidence_id for i in items],
        signals={
            "oi_chg_24h_pct": oi_chg,
            "oi_regime": oi_val.get("oi_regime"),
            "funding_bps": signed_funding_bps,
            "taker_ratio": taker,
            "top_pos_ls": top_pos,
            "total_liq_usd": total_liq if liq_item else None,
        },
    )


def _evaluate_onchain_whale(bundle: dict[str, Any], items: list[EvidenceItem]) -> SeatAssessment:
    hl_item = items[0] if items else None
    if not hl_item:
        return SeatAssessment(
            seat_id="onchain_whale",
            name=SEAT_META["onchain_whale"]["name"],
            domain="onchain_whale",
            base_weight=SEAT_META["onchain_whale"]["base_weight"],
            effective_weight=0.0,
            score=None,
            confidence=0.0,
            coverage="UNAVAILABLE",
            method="deterministic",
            rationale="该标的未在 Hyperliquid 鲸鱼跟踪队列且非 BTC/ETH/SOL 链上直连覆盖，权重自动归零并重分配。",
            cited_evidence_ids=[],
            signals={"covered": False},
        )
    val = hl_item.value or {}
    smart = val.get("smart") or {}
    whale = val.get("whale") or {}
    s_shift = abs(float(smart.get("net_shift_24h_usd") or 0.0))
    w_shift = abs(float(whale.get("net_shift_24h_usd") or 0.0))
    s_ratio = float(smart.get("net_ratio") or 0.0)
    w_ratio = float(whale.get("net_ratio") or 0.0)
    s_pct = smart.get("pct_rank_7d")
    cross_consistent = val.get("cross_exchange_consistent", True)
    cross_note = str(val.get("cross_note") or "")
    lag = float(hl_item.lag_sec or 0.0)

    score = 48.0 + min(26.0, max(s_shift, w_shift) / 100_000.0 * 5.0) + min(16.0, max(abs(s_ratio), abs(w_ratio)) * 22.0)
    freshness = 1.0 if lag <= 7200 else (0.75 if lag <= 86_400 else 0.45)
    cov = "FULL" if lag <= 7200 else "STALE"
    obj_ids: list[str] = []
    risks: list[str] = []
    if s_ratio * w_ratio < -0.05:
        obj_ids.append(hl_item.evidence_id)
        risks.append("Smart 聪明钱与大资金 Whale 队列净持仓方向明显分歧")
    if cross_consistent is False and cross_note:
        obj_ids.append(hl_item.evidence_id)
        risks.append(cross_note)
    pct_txt = f"（7日第{s_pct:.0f}分位）" if s_pct is not None else ""
    return SeatAssessment(
        seat_id="onchain_whale",
        name=SEAT_META["onchain_whale"]["name"],
        domain="onchain_whale",
        base_weight=SEAT_META["onchain_whale"]["base_weight"],
        effective_weight=0.0,
        score=round(_clamp(score), 2),
        confidence=round(0.80 * freshness, 2),
        coverage=cov,
        method="deterministic",
        rationale=f"Hyperliquid Smart 净敞口比 {s_ratio:+.2f}{pct_txt}（24h绝对变化 ${s_shift:,.0f}），Whale 净敞口比 {w_ratio:+.2f}。",
        support_evidence=_ev_refs(items, [hl_item.evidence_id]) if hl_item.polarity == "support" else [],
        objection_evidence=_ev_refs(items, obj_ids),
        risks=risks,
        cited_evidence_ids=[hl_item.evidence_id],
        signals={"smart_net_ratio": s_ratio, "whale_net_ratio": w_ratio, "pct_rank_7d": s_pct, "lag_sec": lag},
    )


def _evaluate_feasibility(bundle: dict[str, Any], items: list[EvidenceItem]) -> SeatAssessment:
    book = bundle.get("book") or {}
    qv = float(bundle.get("quote_volume_24h") or 0.0)
    cov_1m = bundle.get("minute_coverage") or {}
    spread = float(book.get("worst_spread_bps") or book.get("spread_bps") or 99.0)
    depth = float(book.get("worst_depth_10_usdt") or book.get("depth_10_usdt") or 0.0)
    cv_pct = book.get("depth_cv_pct")
    slip = book.get("worst_est_slippage_10k_bps") or book.get("est_slippage_10k_bps")

    score = 52.0
    if spread <= 2.5:
        score += 18.0
    elif spread <= 6.0:
        score += 11.0
    elif spread <= 10.0:
        score += 5.0
    if depth >= 300_000:
        score += 14.0
    elif depth >= 80_000:
        score += 8.0
    if qv >= 100_000_000:
        score += 8.0
    if not cov_1m.get("needs_hydration"):
        score += 8.0
    if cv_pct is not None and float(cv_pct) >= 35.0:
        score -= 5.0

    risks: list[str] = []
    if slip is None or float(slip) > 8.0:
        risks.append(f"1万U市价冲击估算滑点 {slip if slip is not None else '>前10档深度'} bps 偏高")
    if cv_pct is not None and float(cv_pct) >= 35.0:
        risks.append(f"多次盘口采样深度波动偏大（CV={float(cv_pct):.1f}%）")
    if cov_1m.get("needs_hydration"):
        risks.append("本地分钟库尚无最新完整1m数据，带入回测时将自动从 Binance Data Vision 拉取补齐")
    elif cov_1m.get("completeness_pct") is not None and float(cov_1m["completeness_pct"]) < 98.0:
        risks.append(f"1m历史库完整度 {float(cov_1m['completeness_pct']):.1f}%（缺口 {cov_1m.get('missing_bars', 0)} 根）")
    support_ids = _pick_ids(items, "support") or [i.evidence_id for i in items[:1]]
    return SeatAssessment(
        seat_id="feasibility",
        name=SEAT_META["feasibility"]["name"],
        domain="feasibility",
        base_weight=SEAT_META["feasibility"]["base_weight"],
        effective_weight=0.0,
        score=round(_clamp(score), 2),
        confidence=0.90,
        coverage="FULL",
        method="deterministic",
        rationale=(
            f"最差BBO点差 {spread:.2f} bps，前10档最差单边深度 ${depth:,.0f}"
            + (f"（深度CV={float(cv_pct):.1f}%）" if cv_pct is not None else "")
            + f"；{'1m历史库已就绪' if not cov_1m.get('needs_hydration') else '支持一键从 Binance Data Vision 补齐1m历史'}。"
        ),
        support_evidence=_ev_refs(items, support_ids),
        objection_evidence=[],
        risks=risks,
        cited_evidence_ids=[i.evidence_id for i in items],
        signals={"spread_bps": spread, "depth_10_usdt": depth, "depth_cv_pct": cv_pct, "needs_1m_hydration": bool(cov_1m.get("needs_hydration"))},
    )


def _evaluate_risk_critique(bundle: dict[str, Any], items: list[EvidenceItem]) -> SeatAssessment:
    """Critique-only blind seat: inspects ONLY risk flags & microstructure traps (never scores other seats)."""
    st = bundle.get("struct") or {}
    wick = float(st.get("wick_ratio_24h") or 0.0)
    atr_pct = float(st.get("atr_pct_1h") or 0.0)
    lag = float(st.get("latest_lag_sec") or 0.0)
    align = str(st.get("divergence_alignment") or "")

    safety_score = 86.0
    risks: list[str] = []
    for it in items:
        if it.polarity == "objection":
            risks.append(it.summary)
            safety_score -= 14.0 if it.label == "高影线插针噪音预警" else 11.0
    if "conflict" in align:
        safety_score -= 4.0
        risks.append("多周期背离方向冲突（1h与15m反向），回测参数需配合高周期过滤")
    if atr_pct >= 6.5:
        safety_score -= 20.0
        risks.append(f"极端小时波动率 (ATR={atr_pct:.2f}%)，日内回测对滑点极其敏感")
    if lag > 3600:
        safety_score -= 15.0
        risks.append(f"最新 K 线距快照延迟 {lag:.0f}s")

    veto = bool(safety_score < 32.0 or wick >= 0.88)
    risk_level = (
        "CRITICAL"
        if veto
        else "HIGH"
        if safety_score < 56.0
        else "MEDIUM"
        if safety_score < 76.0
        else "LOW"
    )
    return SeatAssessment(
        seat_id="risk_critique",
        name=SEAT_META["risk_critique"]["name"],
        domain="risk",
        base_weight=SEAT_META["risk_critique"]["base_weight"],
        effective_weight=0.0,
        score=round(_clamp(safety_score), 2),
        confidence=0.85,
        coverage="FULL",
        method="deterministic",
        rationale=(
            f"风险等级 {risk_level}（安全性分 {safety_score:.1f}）：发现 {len(risks)} 项反向/结构风险提示（影线阈值为 警戒0.62/预警0.72/否决0.88）。"
            if risks
            else "风险等级 LOW：微结构噪音（<0.62警戒线）、费率分布与时效均处于可研究区间，未见否决硬伤。"
        ),
        support_evidence=[],
        objection_evidence=_ev_refs(items, _pick_ids(items, "objection")),
        risks=risks,
        cited_evidence_ids=[i.evidence_id for i in items],
        signals={"safety_score": round(_clamp(safety_score), 2), "risk_level": risk_level, "veto": veto},
        veto=veto,
        risk_level=risk_level,
    )


async def _llm_enrich_seat(
    client: Any,
    symbol: str,
    seat: SeatAssessment,
    allowed_items: list[EvidenceItem],
) -> SeatAssessment:
    """Optionally enrich rationale & +/-12pt nuance strictly grounded on allowed_items."""
    if seat.coverage == "UNAVAILABLE" or seat.score is None or not allowed_items:
        return seat
    allowed_ids = {i.evidence_id for i in allowed_items}
    evidence_payload = [
        {"id": i.evidence_id, "label": i.label, "summary": i.summary, "source": i.source, "polarity": i.polarity}
        for i in allowed_items
    ]
    sys_prompt = (
        "You are an independent institutional crypto research seat performing blind critique.\n"
        "Strict rules:\n"
        "1. Read ONLY the provided JSON evidence items. Never reference prices or indicators outside them.\n"
        "2. Do NOT recommend buying, selling, or leverage. Evaluate ONLY research/backtest quality.\n"
        "3. Cite ONLY valid evidence ids from allowed_ids.\n"
        "4. Return strict JSON with keys: score_delta (float in [-12, 12]), thesis_zh (string <= 160 chars), "
        "cited_ids (list of ids), extra_risks (list of short Chinese strings)."
    )
    usr_prompt = json.dumps(
        {
            "symbol": symbol,
            "seat_id": seat.seat_id,
            "seat_name": seat.name,
            "baseline_score": seat.score,
            "baseline_rationale": seat.rationale,
            "allowed_evidence": evidence_payload,
        },
        ensure_ascii=False,
    )
    try:
        raw = await asyncio.wait_for(client.chat(system=sys_prompt, user=usr_prompt, max_tokens=320, temperature=0.0), timeout=12.0)
        match_start = raw.find("{")
        match_end = raw.rfind("}")
        if match_start == -1 or match_end == -1:
            raise ValueError("LLM did not return JSON")
        parsed = json.loads(raw[match_start : match_end + 1])
        delta = max(-12.0, min(12.0, float(parsed.get("score_delta", 0.0) or 0.0)))
        new_score = round(_clamp(seat.score + delta), 2)
        thesis = str(parsed.get("thesis_zh") or "").strip()[:180] or seat.rationale
        cited = [str(eid) for eid in (parsed.get("cited_ids") or []) if str(eid) in allowed_ids] or seat.cited_evidence_ids
        extra_risks = [str(x).strip()[:120] for x in (parsed.get("extra_risks") or []) if str(x).strip()]
        merged_risks = list(dict.fromkeys([*seat.risks, *extra_risks[:2]]))
        return SeatAssessment(
            **{
                **seat.to_dict(),
                "score": new_score,
                "method": "deterministic+llm",
                "rationale": thesis,
                "cited_evidence_ids": cited,
                "risks": merged_risks,
            }
        )
    except Exception as exc:  # noqa: BLE001 - strict transparent fallback
        return SeatAssessment(**{**seat.to_dict(), "fallback_note": f"LLM降级至确定性规则: {str(exc)[:80]}"})


def _arbitrate_finalist(bundle: dict[str, Any], raw_seats: list[SeatAssessment]) -> dict[str, Any]:
    """Synthesize blind seats via quality-weighted normalization & non-linear conflict penalties."""
    available = [s for s in raw_seats if s.score is not None and s.coverage != "UNAVAILABLE"]
    weighted_sum = sum(s.base_weight * max(0.2, s.confidence) for s in available)

    seats: list[SeatAssessment] = []
    for s in raw_seats:
        if s.score is None or s.coverage == "UNAVAILABLE" or weighted_sum <= 0:
            seats.append(SeatAssessment(**{**s.to_dict(), "effective_weight": 0.0}))
        else:
            eff = round((s.base_weight * max(0.2, s.confidence)) / weighted_sum, 4)
            seats.append(SeatAssessment(**{**s.to_dict(), "effective_weight": eff}))

    avail_seats = [s for s in seats if s.effective_weight > 0 and s.score is not None]
    base_composite = sum(s.effective_weight * float(s.score or 0.0) for s in avail_seats)

    by_id = {s.seat_id: s for s in seats}
    cat_score = float(by_id["catalyst"].score or 0.0)
    str_score = float(by_id["structure"].score or 0.0)
    der_score = float(by_id["derivatives"].score or 50.0) if by_id["derivatives"].score is not None else None
    fea_score = float(by_id["feasibility"].score or 0.0)
    risk_seat = by_id["risk_critique"]

    conflict_notes: list[str] = []
    disagreement_penalty = 0.0
    scores_list = [float(s.score) for s in avail_seats if s.score is not None]
    if len(scores_list) >= 3:
        mean_s = sum(scores_list) / len(scores_list)
        stdev_s = math.sqrt(sum((v - mean_s) ** 2 for v in scores_list) / len(scores_list))
        if stdev_s > 16.0:
            disagreement_penalty = min(10.0, round((stdev_s - 16.0) * 0.45, 2))
            conflict_notes.append(f"席位分歧度较高 (σ={stdev_s:.1f})，触发分歧惩罚 -{disagreement_penalty:.1f} 分")

    if der_score is not None and abs(str_score - der_score) >= 30.0:
        disagreement_penalty = min(12.0, round(disagreement_penalty + 3.0, 2))
        conflict_notes.append(f"技术结构分 ({str_score:.0f}) 与衍生品资金流分 ({der_score:.0f}) 出现明显背离")

    str_sigs = by_id["structure"].signals
    if "conflict" in str(str_sigs.get("divergence_alignment") or ""):
        conflict_notes.append("1h 与 15m 背离方向冲突（大级别 vs 次级反抽），需高周期位置过滤")

    hype_cap_applied = False
    adjusted = base_composite - disagreement_penalty
    if cat_score >= 82.0 and (str_score < 45.0 or fea_score < 50.0):
        adjusted = min(adjusted, 55.0)
        hype_cap_applied = True
        conflict_notes.append("高热点但缺少技术结构或深度支持，触发单维度虚火上限封顶 (≤55)")

    risk_veto = bool(risk_seat.veto)
    if risk_veto:
        adjusted = min(adjusted, 39.0)
        conflict_notes.append("风险反证席触发 CRITICAL 硬伤否决，禁止推荐为头号回测标的")

    composite_score = round(_clamp(adjusted), 2)
    support_summary = [ev["summary"] for s in seats for ev in s.support_evidence[:2]][:6]
    objection_summary = [ev["summary"] for s in seats for ev in s.objection_evidence[:2]][:6]
    risks = list(dict.fromkeys([r for s in seats for r in s.risks]))[:8]
    evidence_completeness = round(len(avail_seats) / len(seats), 2)

    return {
        "symbol": bundle["symbol"],
        "base_asset": bundle["base_asset"],
        "tick_size": bundle["tick_size"],
        "last_price": bundle["last_price"],
        "quote_volume_24h": bundle["quote_volume_24h"],
        "price_change_pct_24h": bundle["price_change_pct_24h"],
        "intraday_range_pct_24h": bundle["intraday_range_pct_24h"],
        "hotspot_score": bundle["hotspot_score"],
        "composite_score": composite_score,
        "base_weighted_score": round(base_composite, 2),
        "disagreement_penalty": disagreement_penalty,
        "hype_cap_applied": hype_cap_applied,
        "risk_veto": risk_veto,
        "risk_level": risk_seat.risk_level or "MEDIUM",
        "evidence_completeness": evidence_completeness,
        "available_seats_count": len(avail_seats),
        "total_seats_count": len(seats),
        "recommended_archetype": str_sigs.get("archetype", "generic_strategy"),
        "suggested_exec_tf": int(str_sigs.get("exec_tf") or 5),
        "suggested_htf": int(str_sigs.get("htf") or 60),
        "conflict_notes": conflict_notes,
        "support_summary": support_summary,
        "objection_summary": objection_summary,
        "risks": risks,
        "minute_coverage": bundle["minute_coverage"],
        "seats": [s.to_dict() for s in seats],
        "evidence_items": [i.to_dict() for i in bundle["evidence_items"]],
        "provenance": bundle["provenance"],
        "evidence_bundle_sha256": bundle["evidence_bundle_sha256"],
    }


async def evaluate_finalists(
    finalist_bundles: list[dict[str, Any]],
    *,
    mode: str = "deterministic",
    llm_factory: Any = None,
) -> tuple[list[dict[str, Any]], str, str | None]:
    """Evaluate all surviving finalists in parallel blind passes + arbitrate rankings."""
    use_llm = mode == "dual_llm"
    client = None
    llm_model: str | None = None
    actual_mode = "deterministic"
    if use_llm:
        try:
            client = llm_factory() if llm_factory else llm_client.create_chat_client(temperature=0.0)
            if client is not None:
                llm_model = str(getattr(client, "model", None) or "configured-llm")
                actual_mode = "dual_llm"
        except Exception:  # noqa: BLE001 - transparent fallback when key missing
            client = None
            actual_mode = "deterministic"

    async def eval_one(bundle: dict[str, Any]) -> dict[str, Any]:
        items: list[EvidenceItem] = bundle["evidence_items"]
        seats = [
            _evaluate_catalyst(bundle, _project_evidence(items, "catalyst")),
            _evaluate_structure(bundle, _project_evidence(items, "structure")),
            _evaluate_derivatives(bundle, _project_evidence(items, "derivatives")),
            _evaluate_onchain_whale(bundle, _project_evidence(items, "onchain_whale")),
            _evaluate_feasibility(bundle, _project_evidence(items, "feasibility")),
            _evaluate_risk_critique(bundle, _project_evidence(items, "risk")),
        ]
        if client is not None:
            seats = list(
                await asyncio.gather(
                    *(
                        _llm_enrich_seat(client, bundle["symbol"], s, _project_evidence(items, s.domain))
                        for s in seats
                    )
                )
            )
        return _arbitrate_finalist(bundle, seats)

    try:
        evaluated = list(await asyncio.gather(*(eval_one(b) for b in finalist_bundles)))
    finally:
        if client is not None and hasattr(client, "aclose"):
            try:
                await client.aclose()
            except Exception:  # noqa: BLE001
                pass

    # Rank: non-vetoed first, then composite_score desc, evidence_completeness desc, quote_volume_24h desc
    evaluated.sort(
        key=lambda c: (
            not bool(c.get("risk_veto")),
            float(c.get("composite_score") or 0.0),
            float(c.get("evidence_completeness") or 0.0),
            float(c.get("quote_volume_24h") or 0.0),
        ),
        reverse=True,
    )
    for idx, row in enumerate(evaluated, 1):
        row["rank"] = idx
    return evaluated, actual_mode, llm_model
