from __future__ import annotations

from dataclasses import dataclass

from sigforge.layer1_data.models import MarketSnapshot


_BULL_WORDS = ("surge", "rally", "etf", "inflow", "breakout", "approval", "上涨", "突破", "利好")
_BEAR_WORDS = ("hack", "crash", "ban", "outflow", "liquidat", "sec ", "lawsuit", "下跌", "监管", "利空")


@dataclass
class NewsEventFeatures:
    headline_count: int = 0
    bull_score: float = 0.0
    bear_score: float = 0.0
    news_signal: float = 0.0
    urgency: float = 0.0
    engine: str = "keyword"


def extract_news_event_features(snapshot: MarketSnapshot) -> NewsEventFeatures:
    feats = NewsEventFeatures()
    if not snapshot.news:
        return feats

    feats.headline_count = min(len(snapshot.news), 12)
    for item in snapshot.news[:12]:
        title = item.title.lower()
        if any(w in title for w in _BULL_WORDS):
            feats.bull_score += 1.0
        if any(w in title for w in _BEAR_WORDS):
            feats.bear_score += 1.0

    raw = feats.bull_score - feats.bear_score
    if feats.headline_count:
        keyword_signal = max(min(raw / feats.headline_count, 1.0), -1.0)
        feats.urgency = min(1.0, feats.headline_count / 6.0 + (feats.bear_score + feats.bull_score) * 0.1)
    else:
        keyword_signal = 0.0

    llm_signal = snapshot.metadata.get("llm_news_signal")
    if llm_signal is not None:
        try:
            llm_val = float(llm_signal)
            if feats.headline_count:
                feats.news_signal = max(min(keyword_signal * 0.4 + llm_val * 0.6, 1.0), -1.0)
            else:
                feats.news_signal = max(min(llm_val, 1.0), -1.0)
            feats.engine = "keyword+llm" if feats.headline_count else "llm"
            feats.urgency = max(feats.urgency, min(1.0, abs(llm_val) * 0.8))
        except (TypeError, ValueError):
            feats.news_signal = keyword_signal
    elif feats.headline_count:
        feats.news_signal = keyword_signal

    return feats
