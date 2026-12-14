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
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from pathlib import Path
from typing import Iterator

from sigforge.application.production_execution_attempt_ledger import (
    STATE_COMPLETE,
    STATE_RESERVED,
    STATE_SUBMITTING,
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
from sigforge.layer5_execution.risk.sizing import compute_order_amount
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


def _ceil_cash(amount: Decimal) -> Decimal:
    return amount.quantize(Decimal("0.000001"), rounding=ROUND_CEILING)


def target_deltas(
    capital: Decimal, weights: dict[str, Decimal], signed_inventory: dict[str, Decimal],
    pending: dict[str, tuple[Decimal, Decimal]],
) -> dict[str, Decimal]:
    """Signed USDT targets less current inventory; wait for outstanding buys/sells.

    Excludes netting credit across symbols. Reductions are suggestions only.
    """
    if not weights or set(weights) != set(signed_inventory) or set(weights) != set(pending) or not _units(capital):
        raise PaperBudgetError("INCOMPLETE_TARGETS")
    if any(not isinstance(w, Decimal) or not w.is_finite() for w in weights.values()) or sum(
        abs(w) for w in weights.values()
    ) > 1:
        raise PaperBudgetError("INVALID_WEIGHTS")
    out = {}
    for symbol, weight in weights.items():
        buys, sells = pending[symbol]
        _units(buys)
        _units(sells)
        _units(abs(signed_inventory[symbol]))
        if buys or sells:
            raise PaperBudgetError("WAIT_FOR_RECONCILIATION")
        amount = (capital * abs(weight)).quantize(Decimal("0.000001"), rounding=ROUND_FLOOR)
        out[symbol] = amount.copy_sign(weight) - signed_inventory[symbol]
    return out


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

    @staticmethod
    def _check_size(intent: TradeIntent, exchange: FakeExchange) -> None:
        entry = intent.entry
        if (not entry or entry.type != "market" or entry.price is not None or intent.leverage != 1
                or intent.margin_mode != "isolated" or not entry.notional_usdt):
            raise PaperBudgetError("UNSUPPORTED_SIZE")
        px = exchange.fetch_ticker_price(intent.symbol)
        qty = compute_order_amount(exchange.fetch_balance_usdt(), entry.size_pct_equity, px,
                                   intent.leverage, entry.notional_usdt)
        actual = exchange.amount_to_precision_ceil(intent.symbol, qty) * exchange.price_to_precision(intent.symbol, px)
        if actual <= 0 or actual > entry.notional_usdt:
            raise PaperBudgetError("ROUNDED_EXPOSURE")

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
        self._check_size(intent, exchange)
        risk = _ceil_cash(target * stop)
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
            spent = db.execute("SELECT COALESCE(SUM(settled_loss),0) FROM holds").fetchone()[0]
            if used + exposure > min(row[0], _units(exchange.fetch_balance_usdt())):
                raise PaperBudgetError("CAPITAL_LIMIT")
            if at_risk + loss > row[1]:
                raise PaperBudgetError("LOSS_LIMIT")
            if used + exposure + spent > row[0]:
                raise PaperBudgetError("CAPITAL_LIMIT")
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

    def bind_window(
        self, *, valid_from: datetime, expires: datetime,
        scopes: dict[str, tuple[str, str, Decimal]], max_entries: int,
    ) -> None:
        """Pin one simulated long-only mandate. D7 is additionally required on every entry."""
        if (not scopes or valid_from.utcoffset() is None or expires.utcoffset() is None
                or valid_from >= expires or type(max_entries) is not int or max_entries <= 0):
            raise PaperBudgetError("INVALID_WINDOW")
        with self._write() as db:
            if db.execute("SELECT 1 FROM holds").fetchone():
                raise PaperBudgetError("NOT_EMPTY")
            db.execute("CREATE TABLE window(account TEXT PRIMARY KEY, start TEXT, expiry TEXT, entries INTEGER,"
                       " revoked INTEGER)")
            db.execute("INSERT INTO window VALUES(?,?,?,?,0)", (
                self.account, valid_from.isoformat(), expires.isoformat(), max_entries))
            db.execute("CREATE TABLE scope(symbol TEXT PRIMARY KEY, identity TEXT, version TEXT, cap INTEGER)")
            for symbol, (identity, version, cap) in scopes.items():
                if not symbol or not identity or not version or not _units(cap):
                    raise PaperBudgetError("INVALID_SCOPE")
                db.execute("INSERT INTO scope VALUES(?,?,?,?)", (symbol, identity, version, _units(cap)))

    def revoke_window(self) -> None:
        with self._write() as db:
            if db.execute("UPDATE window SET revoked=1 WHERE account=?", (self.account,)).rowcount != 1:
                raise PaperBudgetError("ACCOUNT_MISMATCH")

    def begin_submission(
        self, intent: TradeIntent, attempt_id: str, *, authorization_store: ProductionExecutionAuthorizationStore,
        ledger: ProductionExecutionAttemptLedger, exchange: FakeExchange, repository: Repository, now: datetime,
    ) -> None:
        """Serialize final paper admission with revocation. A crash leaves a full hold.

        The simulator supplies a single isolated FakeExchange for all configured
        symbols. Pending external orders or unknown positions block admission.
        """
        if type(exchange) is not FakeExchange:
            raise PaperBudgetError("FAKE_EXCHANGE_REQUIRED")
        self._check_size(intent, exchange)
        p = intent.decision_provenance
        if (not p or not p.is_canonical_strategy_decision or intent.intent_id != intent.computed_intent_id
                or intent.intent_type != IntentType.OPEN_LONG or intent.valid_until <= now):
            raise PaperBudgetError("INVALID_INTENT")
        with self._write() as db:
            window = db.execute("SELECT start,expiry,entries,revoked FROM window WHERE account=?",
                                (self.account,)).fetchone()
            if (not window or window[3] != 0
                    or not datetime.fromisoformat(window[0]) <= now < datetime.fromisoformat(window[1])):
                raise PaperBudgetError("WINDOW_CLOSED")
            if db.execute("SELECT COUNT(*) FROM holds").fetchone()[0] > window[2]:
                raise PaperBudgetError("ENTRY_LIMIT")
            scopes = {symbol: (identity, version, limit) for symbol, identity, version, limit
                      in db.execute("SELECT * FROM scope")}
            scope = scopes.get(intent.symbol)
            target = intent.entry.notional_usdt
            if (not scope or scope[:2] != (p.strategy_identity, p.strategy_version) or _units(target) > scope[2]):
                raise PaperBudgetError("OUTSIDE_SCOPE")
            holds = {a: (i, path, symbol, exposure, loss) for a, i, path, symbol, exposure, loss in db.execute(
                "SELECT attempt,intent,ledger,symbol,exposure,loss FROM holds WHERE settled_loss IS NULL")}
            risk = _ceil_cash(target * intent.exit.stop_loss_pct)
            if holds.get(attempt_id) != (intent.intent_id, str(ledger.path.resolve()), intent.symbol,
                                         _units(target), _units(risk)):
                raise PaperBudgetError("HOLD_MISMATCH")
            attempt = ledger.latest(attempt_id)
            if (attempt.state != STATE_RESERVED or attempt.trade_intent_id != intent.intent_id
                    or attempt.authorization_id != intent.authorization_id
                    or attempt.strategy_decision_id != p.strategy_decision_id):
                raise PaperBudgetError("ATTEMPT_MISMATCH")
            verdict = verify_authorization_for_intent(
                intent, authorization_store=authorization_store, attempt_ledger=ledger,
                account_scope=self.account, requested_capital=target, requested_loss_usdt=risk, now=now)
            if not verdict.ok:
                raise PaperBudgetError(str(verdict.reasons))

            positions = repository.list_open_positions()
            open_symbols = {h[2] for a, h in holds.items() if a != attempt_id}
            if (len(positions) != len(open_symbols) or {pos.symbol for pos in positions} != open_symbols
                    or not open_symbols <= scopes.keys() or exchange.fetch_open_orders()):
                raise PaperBudgetError("UNRECONCILED_ACCOUNT")
            protection = set()
            for pos in positions:
                if not pos.stop_loss_order_id or not pos.take_profit_order_ids:
                    raise PaperBudgetError("UNPROTECTED")
                protection.update([pos.stop_loss_order_id, *pos.take_profit_order_ids])
            conditional = exchange.fetch_open_conditional_orders()
            if ({o["algoId"] for o in conditional} != protection
                    or any(o["reduceOnly"] is not True for o in conditional)):
                raise PaperBudgetError("UNKNOWN_CONDITIONAL")
            for symbol in scopes.keys() - open_symbols:
                if exchange.fetch_position_size(symbol) != 0:
                    raise PaperBudgetError("UNTRACKED_INVENTORY")

            capital, loss_cap = db.execute("SELECT capital,loss FROM limits WHERE account=?",
                                           (self.account,)).fetchone()
            spent = db.execute("SELECT COALESCE(SUM(settled_loss),0) FROM holds").fetchone()[0]
            gross, loss = _units(target), spent + _units(risk)
            for aid, (iid, path, symbol, exposure, charge) in holds.items():
                if aid == attempt_id:
                    continue
                previous = ProductionExecutionAttemptLedger(path).latest(aid)
                if previous.state != STATE_COMPLETE or previous.trade_intent_id != iid:
                    raise PaperBudgetError("UNKNOWN_ATTEMPT")
                venue = exchange.fetch_order(previous.exchange_order_id, symbol)
                pos = next(pos for pos in positions if pos.symbol == symbol)
                qty = exchange.fetch_position_size(symbol)
                mark = exchange.fetch_ticker_price(symbol)
                if (qty != pos.size or qty <= 0 or mark <= 0 or venue["side"] != "buy"
                        or Decimal(str(venue["filled"])) != qty or venue["symbol"] != symbol):
                    raise PaperBudgetError("POSITION_MISMATCH")
                marked = _units(_ceil_cash(mark * qty))
                if marked > scopes[symbol][2]:
                    raise PaperBudgetError("SYMBOL_LIMIT")
                gross += max(exposure, marked)
                loss += max(charge, exposure - marked)
            if spent + gross > min(capital, _units(exchange.fetch_balance_usdt())) or loss > loss_cap:
                raise PaperBudgetError("PORTFOLIO_LIMIT")
            ledger.mark(attempt_id, STATE_SUBMITTING, now=now)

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
            loss = _units(_ceil_cash(max(Decimal(0), -cash)))
            if row[2] is not None and row[2] != loss:
                raise PaperBudgetError("SETTLEMENT_CONFLICT")
            db.execute("UPDATE holds SET settled_loss=? WHERE attempt=?", (loss, attempt_id))
            return cash
