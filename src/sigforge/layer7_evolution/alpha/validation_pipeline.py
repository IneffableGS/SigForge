"""Alpha Validation Data Pipeline.

Produces reproducible round-trip outcome records from REAL OMS fills into the
EvaluationLedger so the alpha loop (AlphaScoreSet -> AlphaDecision -> bandit
observation -> shadow feedback) has data evidence. Observation-only: never
places orders, never updates policy / weights, never touches OMS / risk /
safety / truth.

Data lifecycle:
  OMS execution_fills (entry + reduce close)
    -> pair round-trips by symbol/time
    -> write outcome records (kind configurable, default shadow_alpha)
    -> ShadowEvaluationPipeline -> AlphaScoreSet
    -> run_alpha_decision -> AlphaDecision + audit
    -> record_bandit_observation -> bandit_pending
    -> AlphaFeedbackLoop -> scorecard observation
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


_ENTRY_SIDES = frozenset({"buy"})
_EXIT_SIDES = frozenset({"sell"})
_ENTRY_INTENTS = frozenset(
    {"open_long", "open_short", "add", "add_position"}
)
_EXIT_INTENTS = frozenset(
    {"close", "reduce", "force_reduce", "reverse"}
)


@dataclass(frozen=True)
class RoundTripPair:
    symbol: str
    entry_fill_id: str
    exit_fill_id: str
    side: str
    entry_price: float
    exit_price: float
    qty: float
    return_pct: float
    pnl_usdt: float
    entry_filled_at: str
    exit_filled_at: str
    decision_id: str | None = None
    strategy_id: str | None = None
    regime: str | None = None

    def to_payload(self, *, family: str) -> dict[str, Any]:
        return {
            "decision_id": self.decision_id,
            "strategy_id": self.strategy_id,
            "regime": self.regime,
            "symbol": self.symbol,
            "family": family,
            "pnl": self.pnl_usdt,
            "return_pct": self.return_pct,
            "qty": self.qty,
            "entry_price": self.entry_price,
            "exit_price": self.exit_price,
            "opened_at": self.entry_filled_at,
            "closed_at": self.exit_filled_at,
            "entry_fill_id": self.entry_fill_id,
            "exit_fill_id": self.exit_fill_id,
        }


@dataclass(frozen=True)
class ValidationPipelineConfig:
    family: str = "drill"
    symbol: str = "BTC/USDT"
    # Optional attribution metadata; missing values are recorded as None and
    # never guessed.
    decision_id: str | None = None
    strategy_id: str | None = None
    regime: str | None = None
    # Evaluation ledger kind written by the pipeline; ShadowEvaluationPipeline
    # must include it in source_kinds to consume the records.
    source_kind: str = "shadow_alpha"


def _is_entry(fill: dict) -> bool:
    side = str(fill.get("side") or "").lower()
    intent = str(fill.get("intent_type") or "").lower()
    return side in _ENTRY_SIDES or intent in _ENTRY_INTENTS


def _is_exit(fill: dict) -> bool:
    side = str(fill.get("side") or "").lower()
    intent = str(fill.get("intent_type") or "").lower()
    return side in _EXIT_SIDES or intent in _EXIT_INTENTS


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def pair_fills(
    fills: list[dict],
    *,
    decision_id: str | None = None,
    strategy_id: str | None = None,
    regime: str | None = None,
) -> list[RoundTripPair]:
    """Pair entry+exit fills by symbol/time (time-ascending input expected)."""

    ordered = sorted(
        fills,
        key=lambda f: str(f.get("filled_at") or ""),
    )
    pairs: list[RoundTripPair] = []
    pending_entry: dict[str, dict] = {}
    for fill in ordered:
        symbol = str(fill.get("symbol") or "")
        if not symbol:
            continue
        if _is_entry(fill):
            pending_entry[symbol] = fill
            continue
        if _is_exit(fill) and symbol in pending_entry:
            entry = pending_entry.pop(symbol)
            pair = _build_pair(
                entry,
                fill,
                decision_id=decision_id,
                strategy_id=strategy_id,
                regime=regime,
            )
            if pair is not None:
                pairs.append(pair)
    return pairs


def _build_pair(
    entry: dict,
    exit_fill: dict,
    *,
    decision_id: str | None = None,
    strategy_id: str | None = None,
    regime: str | None = None,
) -> RoundTripPair | None:
    entry_price = _to_float(entry.get("price"))
    exit_price = _to_float(exit_fill.get("price"))
    qty = _to_float(entry.get("amount"))
    if entry_price is None or exit_price is None or not qty or entry_price <= 0:
        return None
    side = str(entry.get("side") or "").lower()
    direction = -1.0 if side == "sell" else 1.0
    return_pct = (
        direction * (exit_price - entry_price) / entry_price
    )
    pnl = direction * (exit_price - entry_price) * qty
    return RoundTripPair(
        symbol=str(entry.get("symbol") or ""),
        entry_fill_id=str(entry.get("fill_id") or ""),
        exit_fill_id=str(exit_fill.get("fill_id") or ""),
        side=side or "buy",
        entry_price=entry_price,
        exit_price=exit_price,
        qty=qty,
        return_pct=return_pct,
        pnl_usdt=pnl,
        entry_filled_at=str(entry.get("filled_at") or ""),
        exit_filled_at=str(exit_fill.get("filled_at") or ""),
        decision_id=decision_id,
        strategy_id=strategy_id,
        regime=regime,
    )


class AlphaValidationPipeline:
    """Reproducible round-trip outcome projection (real fills -> ledger)."""

    def __init__(
        self,
        config: ValidationPipelineConfig | None = None,
    ) -> None:
        self._config = config or ValidationPipelineConfig()

    def sync_from_repository(
        self,
        repository: Any,
        ledger: Any,
    ) -> dict[str, Any]:
        """Pair OMS fills and write idempotent outcome records."""

        fills = repository.list_fills_for_symbol(self._config.symbol)
        pairs = pair_fills(
            list(fills or []),
            decision_id=self._config.decision_id,
            strategy_id=self._config.strategy_id,
            regime=self._config.regime,
        )
        existing = self._existing_entry_ids(ledger)
        written = 0
        skipped = 0
        for pair in pairs:
            if pair.entry_fill_id in existing:
                skipped += 1
                continue
            ledger.append(
                trace_id=f"validation-{pair.entry_fill_id}",
                symbol=pair.symbol,
                kind=self._config.source_kind,
                payload=pair.to_payload(family=self._config.family),
            )
            existing.add(pair.entry_fill_id)
            written += 1
        returns = [p.return_pct for p in pairs]
        return {
            "symbol": self._config.symbol,
            "source_kind": self._config.source_kind,
            "family": self._config.family,
            "pairs_total": len(pairs),
            "written": written,
            "skipped": skipped,
            "mean_return_pct": (
                sum(returns) / len(returns) if returns else None
            ),
            "last_pair": pairs[-1].to_payload(family=self._config.family)
            if pairs
            else None,
        }

    def _existing_entry_ids(self, ledger: Any) -> set[str]:
        try:
            records = ledger.by_kind(self._config.source_kind) or []
        except Exception:  # noqa: BLE001 - idempotency must never raise
            return set()
        out: set[str] = set()
        for rec in records:
            payload = rec.get("payload") or {}
            entry_id = payload.get("entry_fill_id")
            if entry_id:
                out.add(str(entry_id))
        return out
