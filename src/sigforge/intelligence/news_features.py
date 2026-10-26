from __future__ import annotations

from dataclasses import dataclass

from sigforge.layer1_data.models import MarketSnapshot


BULL_WORDS = ("surge", "rally", "etf", "inflow", "breakout", "approval", "上涨", "突破", "利好")
BEAR_WORDS = ("hack", "crash", "ban", "outflow", "liquidat", "sec ", "lawsuit", "下跌", "监管", "利空")


@dataclass
class NewsEventFeatures:
    headline_count: int = 0
    raw_headline_count: int = 0
    bull_score: float = 0.0
    bear_score: float = 0.0
    news_signal: float = 0.0
    urgency: float = 0.0
    news_available: bool = False
    engine: str = "keyword"


_IMPACT_SCORES = {"high": 1.0, "medium": 0.5, "low": 0.1}


def _dedup(items, limit: int = 12):
    """Deduplicate same-story headlines across feeds (title or url key)."""
    seen: set[str] = set()
    out = []
    for item in items:
        key = ((item.title or "").strip().lower()) or ((item.url or "").strip())
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(item)
        if len(out) >= limit:
            break
    return out


def _impact_hint_score(item) -> float:
    hint = (getattr(item, "impact_hint", "") or "").strip().lower()
    return _IMPACT_SCORES.get(hint, 0.0)


def extract_news_event_features(snapshot: MarketSnapshot) -> NewsEventFeatures:
    feats = NewsEventFeatures()
    items = _dedup(snapshot.news or [])
    feats.raw_headline_count = len(snapshot.news or [])
    feats.headline_count = len(items)
    if not items:
        return feats
    feats.news_available = True

    max_impact = 0.0
    for item in items:
        title = item.title.lower()
        if any(w in title for w in BULL_WORDS):
            feats.bull_score += 1.0
        if any(w in title for w in BEAR_WORDS):
            feats.bear_score += 1.0
        max_impact = max(max_impact, _impact_hint_score(item))

    raw = feats.bull_score - feats.bear_score
    count = feats.headline_count
    keyword_signal = max(min(raw / count, 1.0), -1.0) if count else 0.0
    # P1-B: severity, NOT headline count, drives urgency. Keyword magnitude is a
    # weak proxy; impact_hint / LLM urgency are the strong signals.
    kw_sev = min(1.0, abs(raw) / count * 2.0) if count else 0.0

    llm_signal = snapshot.metadata.get("llm_news_signal")
    llm_urgency = snapshot.metadata.get("llm_news_urgency")
    llm_val = None
    if llm_signal is not None:
        try:
            llm_val = float(llm_signal)
            if count:
                feats.news_signal = max(min(keyword_signal * 0.4 + llm_val * 0.6, 1.0), -1.0)
            else:
                feats.news_signal = max(min(llm_val, 1.0), -1.0)
            feats.engine = "keyword+llm" if count else "llm"
        except (TypeError, ValueError):
            feats.news_signal = keyword_signal
    elif count:
        feats.news_signal = keyword_signal

    llm_urgency_val = None
    if llm_urgency is not None:
        try:
            llm_urgency_val = float(llm_urgency)
        except (TypeError, ValueError):
            llm_urgency_val = None

    severity = max(kw_sev, max_impact, llm_urgency_val or 0.0)
    feats.urgency = max(0.0, min(1.0, severity))
    return feats
