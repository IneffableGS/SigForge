from __future__ import annotations

from sigforge.persistence.signal_store import SignalStore


class SignalOutcomeService:
    """DSA-style decision signal outcome — verify bias vs forward price move."""

    def __init__(self, store: SignalStore) -> None:
        self._store = store

    @staticmethod
    def _bias_correct(bias: str, return_pct: float, threshold: float = 0.002) -> bool:
        if bias in {"bullish", "long"}:
            return return_pct > threshold
        if bias in {"bearish", "short"}:
            return return_pct < -threshold
        return abs(return_pct) < threshold * 2

    @staticmethod
    def _agent_correct(bias: str, return_pct: float, threshold: float = 0.002) -> bool:
        if bias == "long":
            return return_pct > threshold
        if bias == "short":
            return return_pct < -threshold
        return abs(return_pct) < threshold * 2

    def evaluate_with_price(
        self,
        signal_id: int,
        bias: str,
        price_at: float,
        price_after: float,
        agent_votes: dict | None = None,
    ) -> bool:
        if price_at <= 0:
            return False
        ret = (price_after - price_at) / price_at
        correct = self._bias_correct(bias, ret)
        agent_correct = {}
        if agent_votes:
            for aid, vote in agent_votes.items():
                agent_correct[aid] = self._agent_correct(vote.get("bias", "neutral"), ret)
        self._store.mark_outcome(
            signal_id,
            price_after=price_after,
            return_pct=ret,
            correct=correct,
            agent_correct=agent_correct or None,
        )
        return correct

    async def evaluate_pending(self, hub, horizon_bars: int = 6) -> list[dict]:
        """Mark pending signals using latest close as proxy (paper/backtest friendly)."""
        results = []
        for sig in self._store.list_pending_outcomes():
            from sigforge.layer1_data.models import SnapshotQuery

            snapshot = await hub.get_snapshot(
                SnapshotQuery(symbol=sig.symbol, ohlcv_limit=max(horizon_bars + 5, 20)),
                publish=False,
            )
            if not snapshot.ohlcv:
                continue
            price_after = snapshot.ohlcv[-1].close
            votes = self._store.get_agent_votes(sig.id)
            ret = (price_after - sig.price_at_signal) / sig.price_at_signal
            ok = self.evaluate_with_price(sig.id, sig.bias, sig.price_at_signal, price_after, votes)
            results.append({"trace_id": sig.trace_id, "correct": ok, "return_pct": ret})
        return results
