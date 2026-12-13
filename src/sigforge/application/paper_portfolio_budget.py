"""Shared exposure holds for flat-start, isolated FakeExchange drills only.

This guard neither authorizes nor submits orders. The existing attempt ledger
owns execution state. An uncertain or partially filled attempt retains its whole
hold across worker restarts. No leverage credit, netting, or profit recycling.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Iterator

from sigforge.application.production_execution_attempt_ledger import (
    STATE_COMPLETE,
    STATE_RESERVED,
    ProductionExecutionAttemptLedger,
)
from sigforge.application.production_execution_authorization_store import (
    ProductionExecutionAuthorizationStore,
)
from sigforge.application.production_execution_authorization_verifier import (
    verify_authorization_for_intent,
)
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.persistence.repository import Repository


class PaperBudgetError(ValueError):
    """Simulation stopped before additional risk could be taken."""


def _units(value: Decimal) -> int:
    """Exact nonnegative micro-USDT. Reject rather than round a hold down."""
    if not isinstance(value, Decimal) or not value.is_finite() or not 0 <= value <= 10**10:
        raise PaperBudgetError("INVALID_USDT")
    scaled = value * 1_000_000
    if int(scaled) != scaled or Decimal(int(scaled)).scaleb(-6) != value:
        raise PaperBudgetError("SUB_MICRO_USDT")
    return int(scaled)


@dataclass(frozen=True)
class PaperPortfolioBudget:
    """One private scratch file per simulated account and run, shared by workers."""

    path: Path
    account: str

    @classmethod
    def create(cls, directory: Path, account: str, *, capital: Decimal, loss_limit: Decimal):
        if not account.strip() or not 0 < _units(loss_limit) <= _units(capital):
            raise PaperBudgetError("INVALID_LIMIT")
        path = directory.resolve() / "paper-budget.sqlite"
        path.touch(exist_ok=False)
        budget = cls(path, account)
        with budget._write() as db:
            db.execute("CREATE TABLE limits(account TEXT PRIMARY KEY, capital INTEGER, loss INTEGER)")
            db.execute("INSERT INTO limits VALUES(?,?,?)", (account, _units(capital), _units(loss_limit)))
            db.execute(
                "CREATE TABLE holds(attempt TEXT PRIMARY KEY, decision TEXT UNIQUE, intent TEXT UNIQUE,"
                " ledger TEXT, symbol TEXT, exposure INTEGER, loss INTEGER, settled_loss INTEGER)"
            )
        return budget

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        # mode=rw prevents a missing account from silently becoming a fresh one.
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def reserve(
        self,
        intent: TradeIntent,
        attempt_id: str,
        *,
        authorization_store: ProductionExecutionAuthorizationStore,
        ledger: ProductionExecutionAttemptLedger,
        exchange: FakeExchange,
        now: datetime,
    ) -> None:
        """Require an already reserved D7 attempt and a canonical opening intent."""
        if type(exchange) is not FakeExchange:
            raise PaperBudgetError("FAKE_EXCHANGE_REQUIRED")
        entry = intent.entry
        stop = intent.exit.stop_loss_pct
        if (
            intent.intent_type not in (IntentType.OPEN_LONG, IntentType.OPEN_SHORT)
            or not entry or entry.notional_usdt is None or not stop or stop <= 0
            or intent.intent_id != intent.computed_intent_id or intent.valid_until <= now
            or not intent.decision_provenance
        ):
            raise PaperBudgetError("INVALID_INTENT")
        target = entry.notional_usdt
        risk = target * stop
        exposure, loss = _units(target), _units(risk)
        if not exposure or not loss:
            raise PaperBudgetError("EMPTY_HOLD")

        with self._write() as db:
            row = db.execute("SELECT capital,loss FROM limits WHERE account=?", (self.account,)).fetchone()
            if not row:
                raise PaperBudgetError("ACCOUNT_MISMATCH")
            attempt = ledger.latest(attempt_id)
            if (
                attempt.state != STATE_RESERVED or attempt.trade_intent_id != intent.intent_id
                or attempt.authorization_id != intent.authorization_id
                or attempt.strategy_decision_id != intent.decision_provenance.strategy_decision_id
            ):
                raise PaperBudgetError("ATTEMPT_MISMATCH")
            verdict = verify_authorization_for_intent(
                intent, authorization_store=authorization_store, attempt_ledger=ledger,
                account_scope=self.account, requested_capital=target, requested_loss_usdt=risk, now=now,
            )
            if not verdict.ok:
                raise PaperBudgetError(str(verdict.reasons))
            if db.execute("SELECT 1 FROM holds WHERE decision=?", (attempt.strategy_decision_id,)).fetchone():
                raise PaperBudgetError("DUPLICATE_DECISION")
            used, at_risk = db.execute(
                "SELECT COALESCE(SUM(CASE WHEN settled_loss IS NULL THEN exposure ELSE 0 END),0),"
                " COALESCE(SUM(COALESCE(settled_loss,loss)),0) FROM holds"
            ).fetchone()
            if used + exposure > min(row[0], _units(exchange.fetch_balance_usdt())):
                raise PaperBudgetError("CAPITAL_LIMIT")
            if at_risk + loss > row[1]:
                raise PaperBudgetError("LOSS_LIMIT")
            if db.execute("SELECT 1 FROM holds WHERE symbol=? AND settled_loss IS NULL", (intent.symbol,)).fetchone():
                raise PaperBudgetError("UNRESOLVED_SYMBOL")
            if (exchange.fetch_position_size(intent.symbol) != 0 or exchange.fetch_open_orders(intent.symbol)
                    or exchange.fetch_open_conditional_orders(intent.symbol)):
                raise PaperBudgetError("NOT_FLAT")
            db.execute(
                "INSERT INTO holds VALUES (?,?,?,?,?,?,?,NULL)",
                (attempt_id, attempt.strategy_decision_id, intent.intent_id, str(ledger.path.resolve()),
                 intent.symbol, exposure, loss),
            )

    def settle_flat(
        self, attempt_id: str, *, ledger: ProductionExecutionAttemptLedger, exchange: FakeExchange,
        repository: Repository,
    ) -> Decimal:
        """Charge gross paper losses. Only a complete entry/protection pair can settle.

        The drill uses fee-free fills, without funding. Partial, ambiguous, corrected
        or missing legs must never be treated as a zero loss or a released hold.
        """
        if type(exchange) is not FakeExchange:
            raise PaperBudgetError("FAKE_EXCHANGE_REQUIRED")
        with self._write() as db:
            row = db.execute(
                "SELECT intent,symbol,settled_loss,exposure FROM holds WHERE attempt=? AND ledger=?"
                " AND EXISTS(SELECT 1 FROM limits WHERE account=?)",
                (attempt_id, str(ledger.path.resolve()), self.account),
            ).fetchone()
            attempt = ledger.latest(attempt_id)
            if not row or attempt.state != STATE_COMPLETE or attempt.trade_intent_id != row[0]:
                raise PaperBudgetError("UNRESOLVED_ATTEMPT")
            symbol = row[1]
            if (exchange.fetch_position_size(symbol) != 0 or repository.get_open_position_for_symbol(symbol)
                    or exchange.fetch_open_orders(symbol) or exchange.fetch_open_conditional_orders(symbol)):
                raise PaperBudgetError("NOT_FLAT")
            fills = repository.effective_fills_for_symbol(symbol)
            pair = [i for i, f in enumerate(fills) if f["trace_id"] == row[0]]
            if len(pair) != 1 or pair[0] + 1 >= len(fills):
                raise PaperBudgetError("INCOMPLETE_FILLS")
            opening, closing_fill = fills[pair[0]:pair[0] + 2]
            if (not attempt.exchange_order_id or opening["fill_id"] != attempt.exchange_order_id
                    or closing_fill["intent_type"] != "close"
                    or {opening["side"], closing_fill["side"]} != {"buy", "sell"}
                    or Decimal(opening["amount"]) != Decimal(closing_fill["amount"])):
                raise PaperBudgetError("UNMATCHED_FILLS")
            cash = Decimal(0)
            for fill in (opening, closing_fill):
                venue = exchange.fetch_order(fill["fill_id"].split(":")[0], symbol)
                amount, price = Decimal(fill["amount"]), Decimal(fill["price"])
                if (venue["symbol"] != symbol or venue["side"] != fill["side"]
                        or venue["status"] not in ("closed", "filled")
                        or Decimal(str(venue["amount"])) != amount or Decimal(str(venue["average"])) != price
                        or amount <= 0 or price <= 0 or Decimal(fill["fee_usdt"] or "0") != 0):
                    raise PaperBudgetError("FILL_MISMATCH")
                if fill is opening and _units(amount * price) > row[3]:
                    raise PaperBudgetError("EXPOSURE_BREACH")
                cash += amount * price * (1 if fill["side"] == "sell" else -1)
            loss = _units(max(Decimal(0), -cash))
            if row[2] is not None and row[2] != loss:
                raise PaperBudgetError("SETTLEMENT_CONFLICT")
            db.execute("UPDATE holds SET settled_loss=? WHERE attempt=?", (loss, attempt_id))
            return cash
