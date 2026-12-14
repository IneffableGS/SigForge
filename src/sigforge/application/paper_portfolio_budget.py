"""Shared exposure holds for flat-start, isolated FakeExchange drills only.

This guard neither authorizes nor submits orders. The existing attempt ledger
owns execution state. An uncertain or partially filled attempt retains its whole
hold across worker restarts. No leverage credit, netting, or profit recycling.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from pathlib import Path
from typing import Any, Iterator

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


def _whole_account_positions(
    exchange: FakeExchange,
    known_symbols: Iterable[str] = (),
) -> dict[str, Decimal]:
    """Read EVERY non-zero position on the account, including out-of-scope symbols.

    Fails closed if the venue position query fails or internal position storage is
    unavailable. Never limits inspection to authorized scope symbols alone (T01).
    """
    raw_positions = getattr(exchange, "_position_sizes", None)
    if not isinstance(raw_positions, dict):
        raise PaperBudgetError("ACCOUNT_SNAPSHOT_UNAVAILABLE")
    raw_prices = getattr(exchange, "_prices", {})
    open_orders = exchange.fetch_open_orders()
    cond_orders = exchange.fetch_open_conditional_orders()
    universe: set[str] = set(known_symbols) | set(raw_positions.keys()) | set(raw_prices.keys())
    for order in open_orders:
        if order.get("symbol"):
            universe.add(str(order["symbol"]))
    for order in cond_orders:
        if order.get("symbol"):
            universe.add(str(order["symbol"]))
    non_zero: dict[str, Decimal] = {}
    for sym in sorted(universe):
        size = exchange.fetch_position_size(sym)
        if not isinstance(size, Decimal) or not size.is_finite():
            raise PaperBudgetError(f"INVALID_POSITION_SIZE:{sym}")
        if size != 0:
            non_zero[sym] = size
    return non_zero


def _verify_protective_orders(
    positions: list[Any],
    conditional: list[dict[str, Any]],
) -> None:
    """Verify protective SL/TP orders match position IDs, symbol, direction, qty, and trigger bounds."""
    protection_ids: set[str] = set()
    for pos in positions:
        if not pos.stop_loss_order_id or not pos.take_profit_order_ids:
            raise PaperBudgetError("UNPROTECTED")
        protection_ids.add(str(pos.stop_loss_order_id))
        protection_ids.update(str(oid) for oid in pos.take_profit_order_ids)

    cond_by_id: dict[str, dict[str, Any]] = {}
    for order in conditional:
        aid = str(order.get("algoId", ""))
        if not aid or aid in cond_by_id or order.get("reduceOnly") is not True:
            raise PaperBudgetError("UNKNOWN_CONDITIONAL")
        cond_by_id[aid] = order

    if set(cond_by_id.keys()) != protection_ids:
        raise PaperBudgetError("UNKNOWN_CONDITIONAL")

    for pos in positions:
        side_norm = str(getattr(pos, "side", "long")).lower()
        is_long = side_norm in ("long", "buy")
        expected_close_side = "SELL" if is_long else "BUY"
        entry_px = Decimal(str(pos.entry_price))
        pos_size = Decimal(str(pos.size))

        sl = cond_by_id.get(str(pos.stop_loss_order_id))
        if sl is None:
            raise PaperBudgetError("UNPROTECTED")
        sl_trigger = Decimal(str(sl.get("triggerPrice") or "0"))
        sl_amount = Decimal(str(sl.get("amount") or "0"))
        if (
            sl.get("symbol") != pos.symbol
            or sl.get("orderType") != "STOP_MARKET"
            or str(sl.get("side", "")).upper() != expected_close_side
            or sl_amount < pos_size
            or sl_trigger <= 0
            or (is_long and sl_trigger >= entry_px)
            or (not is_long and sl_trigger <= entry_px)
        ):
            raise PaperBudgetError("INADEQUATE_PROTECTION")

        tp_total = Decimal("0")
        for tp_id in pos.take_profit_order_ids:
            tp = cond_by_id.get(str(tp_id))
            if tp is None:
                raise PaperBudgetError("UNPROTECTED")
            tp_trigger = Decimal(str(tp.get("triggerPrice") or "0"))
            tp_amount = Decimal(str(tp.get("amount") or "0"))
            if (
                tp.get("symbol") != pos.symbol
                or tp.get("orderType") != "TAKE_PROFIT_MARKET"
                or str(tp.get("side", "")).upper() != expected_close_side
                or tp_amount <= 0
                or tp_trigger <= 0
                or (is_long and tp_trigger <= entry_px)
                or (not is_long and tp_trigger >= entry_px)
            ):
                raise PaperBudgetError("INADEQUATE_PROTECTION")
            tp_total += tp_amount
        if tp_total < pos_size:
            raise PaperBudgetError("INADEQUATE_PROTECTION")


def _worst_case_risk(
    target: Decimal,
    stop_loss_pct: Decimal,
    *,
    fee_bps: Decimal = Decimal("0"),
    gap_buffer_bps: Decimal = Decimal("0"),
) -> Decimal:
    """Worst-case loss hold covering stop distance + gap buffer + round-trip fees."""
    extra_frac = (gap_buffer_bps + Decimal("2") * fee_bps) / Decimal("10000")
    effective_frac = min(Decimal("1"), stop_loss_pct + extra_frac)
    return _ceil_cash(target * effective_frac)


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
    def create(
        cls,
        directory: Path,
        account: str,
        *,
        capital: Decimal,
        loss_limit: Decimal,
        fee_bps: Decimal = Decimal("0"),
        gap_buffer_bps: Decimal = Decimal("0"),
    ):
        if not account.strip() or not 0 < _units(loss_limit) <= _units(capital):
            raise PaperBudgetError("INVALID_LIMIT")
        if (
            not isinstance(fee_bps, Decimal) or not fee_bps.is_finite() or fee_bps < 0 or fee_bps > 1000
            or not isinstance(gap_buffer_bps, Decimal) or not gap_buffer_bps.is_finite()
            or gap_buffer_bps < 0 or gap_buffer_bps > 5000
        ):
            raise PaperBudgetError("INVALID_COST_BUFFER")
        path = directory.resolve() / "paper-budget.sqlite"
        path.touch(exist_ok=False)
        budget = cls(path, account)
        with budget._write() as db:
            db.execute(
                "CREATE TABLE limits(account TEXT PRIMARY KEY, capital INTEGER, loss INTEGER,"
                " fee_bps TEXT NOT NULL DEFAULT '0', gap_buffer_bps TEXT NOT NULL DEFAULT '0')"
            )
            db.execute(
                "INSERT INTO limits VALUES(?,?,?,?,?)",
                (account, _units(capital), _units(loss_limit), str(fee_bps), str(gap_buffer_bps)),
            )
            db.execute(
                "CREATE TABLE holds(attempt TEXT PRIMARY KEY, decision TEXT UNIQUE, intent TEXT UNIQUE,"
                " ledger TEXT, symbol TEXT, exposure INTEGER, loss INTEGER, settled_loss INTEGER)"
            )
        return budget

    @staticmethod
    def _read_limits(db: sqlite3.Connection, account: str) -> tuple[int, int, Decimal, Decimal]:
        cols = {row[1] for row in db.execute("PRAGMA table_info(limits)")}
        if "fee_bps" in cols and "gap_buffer_bps" in cols:
            row = db.execute(
                "SELECT capital,loss,fee_bps,gap_buffer_bps FROM limits WHERE account=?",
                (account,),
            ).fetchone()
            if not row:
                raise PaperBudgetError("ACCOUNT_MISMATCH")
            return int(row[0]), int(row[1]), Decimal(str(row[2])), Decimal(str(row[3]))
        row = db.execute("SELECT capital,loss FROM limits WHERE account=?", (account,)).fetchone()
        if not row:
            raise PaperBudgetError("ACCOUNT_MISMATCH")
        return int(row[0]), int(row[1]), Decimal("0"), Decimal("0")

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

        with self._write() as db:
            capital_limit, loss_limit, fee_bps, gap_buffer_bps = self._read_limits(db, self.account)
            risk = _worst_case_risk(target, stop, fee_bps=fee_bps, gap_buffer_bps=gap_buffer_bps)
            exposure, loss = _units(target), _units(risk)
            if not exposure or not loss:
                raise PaperBudgetError("EMPTY_HOLD")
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
            if used + exposure > min(capital_limit, _units(exchange.fetch_balance_usdt())):
                raise PaperBudgetError("CAPITAL_LIMIT")
            if at_risk + loss > loss_limit:
                raise PaperBudgetError("LOSS_LIMIT")
            if used + exposure + spent > capital_limit:
                raise PaperBudgetError("CAPITAL_LIMIT")
            if db.execute("SELECT 1 FROM holds WHERE symbol=? AND settled_loss IS NULL", (intent.symbol,)).fetchone():
                raise PaperBudgetError("UNRESOLVED_SYMBOL")
            open_hold_symbols = {
                row[0] for row in db.execute("SELECT symbol FROM holds WHERE settled_loss IS NULL")
            }
            if exchange.fetch_open_orders():
                raise PaperBudgetError("UNRECONCILED_OPEN_ORDERS")
            if (exchange.fetch_position_size(intent.symbol) != 0
                    or exchange.fetch_open_conditional_orders(intent.symbol)):
                raise PaperBudgetError("NOT_FLAT")
            # Whole-account inventory check: any non-zero position not covered by an active hold blocks reservation.
            venue_positions = _whole_account_positions(exchange, open_hold_symbols | {intent.symbol})
            untracked = sorted(set(venue_positions) - open_hold_symbols)
            if untracked:
                raise PaperBudgetError(f"UNTRACKED_INVENTORY:{','.join(untracked)}")
            db.execute(
                "INSERT INTO holds VALUES (?,?,?,?,?,?,?,NULL)",
                (attempt_id, attempt.strategy_decision_id, intent.intent_id, str(ledger.path.resolve()),
                 intent.symbol, exposure, loss),
            )

    def bind_window(
        self, *, valid_from: datetime, expires: datetime,
        scopes: dict[str, tuple[str, str, Decimal]], max_entries: int,
    ) -> None:
        """Pin one simulated mandate. D7 is additionally required on every entry."""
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

        Performs a whole-account bidirectional reconciliation across ALL venue positions
        (including symbols outside authorized scopes), pending open orders, protective
        conditional orders (ID, symbol, direction, quantity, trigger), and worst-case risk.
        """
        if type(exchange) is not FakeExchange:
            raise PaperBudgetError("FAKE_EXCHANGE_REQUIRED")
        self._check_size(intent, exchange)
        p = intent.decision_provenance
        if (not p or not p.is_canonical_strategy_decision or intent.intent_id != intent.computed_intent_id
                or intent.intent_type != IntentType.OPEN_LONG or intent.valid_until <= now):
            raise PaperBudgetError("INVALID_INTENT")
        with self._write() as db:
            capital, loss_cap, fee_bps, gap_buffer_bps = self._read_limits(db, self.account)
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
            risk = _worst_case_risk(target, intent.exit.stop_loss_pct, fee_bps=fee_bps, gap_buffer_bps=gap_buffer_bps)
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
            conditional = exchange.fetch_open_conditional_orders()
            _verify_protective_orders(positions, conditional)

            # T01 fix: whole-account inventory snapshot covers ALL venue symbols,
            # not only symbols listed in authorized scopes.
            venue_positions = _whole_account_positions(exchange, set(scopes) | open_symbols | {intent.symbol})
            for sym in sorted(venue_positions):
                if sym not in open_symbols:
                    if sym not in scopes:
                        raise PaperBudgetError(f"UNTRACKED_INVENTORY:OUT_OF_SCOPE:{sym}")
                    raise PaperBudgetError(f"UNTRACKED_INVENTORY:{sym}")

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

    def reconcile_account(
        self,
        *,
        exchange: FakeExchange,
        repository: Repository,
    ) -> dict[str, Any]:
        """Inspect whole-account venue state vs repository & active budget holds (read-only)."""
        if type(exchange) is not FakeExchange:
            raise PaperBudgetError("FAKE_EXCHANGE_REQUIRED")
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            capital, loss_cap, fee_bps, gap_buffer_bps = self._read_limits(db, self.account)
            has_scope = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='scope'"
            ).fetchone() is not None
            scopes = (
                {s: (i, v, lim) for s, i, v, lim in db.execute("SELECT * FROM scope")}
                if has_scope
                else {}
            )
            holds = list(
                db.execute(
                    "SELECT attempt,intent,symbol,exposure,loss,settled_loss FROM holds"
                )
            )
        active_holds = [h for h in holds if h[5] is None]
        active_symbols = {h[2] for h in active_holds}
        repo_positions = repository.list_open_positions()
        repo_symbols = {p.symbol for p in repo_positions}
        open_orders = exchange.fetch_open_orders()
        cond_orders = exchange.fetch_open_conditional_orders()
        venue_positions = _whole_account_positions(exchange, set(scopes) | active_symbols | repo_symbols)
        anomalies: list[str] = []
        for sym in sorted(venue_positions):
            if sym not in active_symbols:
                tag = "OUT_OF_SCOPE_POSITION" if scopes and sym not in scopes else "UNTRACKED_POSITION"
                anomalies.append(f"{tag}:{sym}:{venue_positions[sym]}")
        if repo_symbols != active_symbols:
            anomalies.append(f"REPO_HOLD_MISMATCH:repo={sorted(repo_symbols)},holds={sorted(active_symbols)}")
        if open_orders:
            anomalies.append(f"OPEN_ORDERS:{len(open_orders)}")
        try:
            _verify_protective_orders(repo_positions, cond_orders)
        except PaperBudgetError as exc:
            anomalies.append(f"PROTECTION_ERROR:{exc}")
        return {
            "account": self.account,
            "balance_usdt": str(exchange.fetch_balance_usdt()),
            "capital_limit_usdt": str(Decimal(capital).scaleb(-6)),
            "loss_limit_usdt": str(Decimal(loss_cap).scaleb(-6)),
            "fee_bps": str(fee_bps),
            "gap_buffer_bps": str(gap_buffer_bps),
            "authorized_symbols": sorted(scopes),
            "venue_positions": {k: str(v) for k, v in venue_positions.items()},
            "repo_open_positions": sorted(repo_symbols),
            "active_holds": len(active_holds),
            "settled_holds": len(holds) - len(active_holds),
            "open_orders": len(open_orders),
            "conditional_orders": len(cond_orders),
            "clean": not anomalies,
            "anomalies": anomalies,
        }

    def settle_flat(
        self,
        attempt_id: str,
        *,
        ledger: ProductionExecutionAttemptLedger,
        exchange: FakeExchange,
        repository: Repository,
        allow_fees: bool = False,
        funding_usdt: Decimal = Decimal("0"),
    ) -> Decimal:
        """Charge paper losses after verifying full flat state and matched opening/closing fills.

        Supports exact 1-to-1 closing fills as well as multi-fill partial closes whose quantities
        sum exactly to the opening fill. When ``allow_fees=True``, real fill fees and signed
        ``funding_usdt`` (negative = paid, positive = received) are reconciled into net cashflow.
        Partial, ambiguous, corrected, or missing legs never release a hold.
        """
        if type(exchange) is not FakeExchange:
            raise PaperBudgetError("FAKE_EXCHANGE_REQUIRED")
        if not isinstance(funding_usdt, Decimal) or not funding_usdt.is_finite():
            raise PaperBudgetError("INVALID_FUNDING")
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
            opening = fills[pair[0]]
            if not attempt.exchange_order_id or opening["fill_id"] != attempt.exchange_order_id:
                raise PaperBudgetError("UNMATCHED_FILLS")
            open_qty = Decimal(opening["amount"])
            open_side = opening["side"]
            expected_close_side = "sell" if open_side == "buy" else "buy"
            closing_fills: list[dict[str, Any]] = []
            closed_qty = Decimal("0")
            for cand in fills[pair[0] + 1 :]:
                if cand["intent_type"] != "close" or cand["side"] != expected_close_side:
                    break
                closing_fills.append(cand)
                closed_qty += Decimal(cand["amount"])
                if closed_qty >= open_qty:
                    break
            if not closing_fills or closed_qty != open_qty:
                raise PaperBudgetError("UNMATCHED_FILLS")

            cash = Decimal(0)
            total_fees = Decimal(0)
            for fill in (opening, *closing_fills):
                venue = exchange.fetch_order(fill["fill_id"].split(":")[0], symbol)
                amount, price = Decimal(fill["amount"]), Decimal(fill["price"])
                fee_val = Decimal(fill["fee_usdt"] or "0")
                if not fee_val.is_finite() or fee_val < 0:
                    raise PaperBudgetError("FILL_MISMATCH")
                if not allow_fees and fee_val != 0:
                    raise PaperBudgetError("FILL_MISMATCH")
                venue_fee = venue.get("fee")
                if allow_fees and venue_fee is not None and Decimal(str(venue_fee)) != fee_val:
                    raise PaperBudgetError("FILL_MISMATCH")
                if (venue["symbol"] != symbol or venue["side"] != fill["side"]
                        or venue["status"] not in ("closed", "filled")
                        or Decimal(str(venue["amount"])) != amount or Decimal(str(venue["average"])) != price
                        or amount <= 0 or price <= 0):
                    raise PaperBudgetError("FILL_MISMATCH")
                if fill is opening and _units(amount * price) > row[3]:
                    raise PaperBudgetError("EXPOSURE_BREACH")
                cash += amount * price * (1 if fill["side"] == "sell" else -1)
                total_fees += fee_val
            net_cash = cash - total_fees + (funding_usdt if allow_fees else Decimal("0"))
            loss = _units(_ceil_cash(max(Decimal(0), -net_cash)))
            if row[2] is not None and row[2] != loss:
                raise PaperBudgetError("SETTLEMENT_CONFLICT")
            db.execute("UPDATE holds SET settled_loss=? WHERE attempt=?", (loss, attempt_id))
            return net_cash
