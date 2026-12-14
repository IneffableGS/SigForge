"""Machine-verifiable production pre-authorization & autonomous paper execution coordinator.

Integrates with the canonical execution authority spine (D7 authorization store,
attempt ledger, ``PaperPortfolioBudget``, ``ExecutionPipeline``, and ``Repository``)
without creating a parallel authority or second OMS, and without modifying any
Frozen Zone module or S1/S2/S4 strategy identity.

In ``paper`` plane, an owner-signed active ``PreAuthorizationMandate`` authorizes
autonomous target-position management (open, reduce, flatten, SL/TP protection,
rebalance, crash recovery, and cost/funding economic attribution) within strict
capital, loss, symbol, rate, and kill-switch bounds.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Callable, Mapping
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

from sigforge.application.paper_portfolio_budget import PaperBudgetError, PaperPortfolioBudget
from sigforge.application.production_execution_attempt_ledger import (
    STATE_COMPLETE,
    STATE_RESERVED,
    STATE_SUBMITTED,
    STATE_SUBMITTING,
    ProductionExecutionAttemptLedger,
)
from sigforge.application.production_execution_authorization_store import (
    ProductionExecutionAuthorizationStore,
)
from sigforge.contracts.intent import TradeIntent
from sigforge.core.canonical_json import canonical_json
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.persistence.repository import Repository

STATE_DRAFT = "DRAFT"
STATE_ACTIVE = "ACTIVE"
STATE_SUSPENDED = "SUSPENDED"
STATE_REVOKED = "REVOKED"
STATE_EXPIRED = "EXPIRED"

VALID_MANDATE_STATES = frozenset({STATE_DRAFT, STATE_ACTIVE, STATE_SUSPENDED, STATE_REVOKED, STATE_EXPIRED})


class PreAuthorizationError(ValueError):
    """Fail-closed violation of a production pre-authorization contract."""


@dataclass(frozen=True)
class StrategyScopeBinding:
    strategy_identity: str
    strategy_version: str
    symbol: str
    max_notional_usdt: Decimal

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy_identity": self.strategy_identity,
            "strategy_version": self.strategy_version,
            "symbol": self.symbol,
            "max_notional_usdt": str(self.max_notional_usdt),
        }


@dataclass(frozen=True)
class PreAuthorizationMandate:
    """Immutable, hash-verifiable owner pre-authorization mandate."""

    mandate_id: str
    account_scope: str
    granted_by: str
    granted_at: datetime
    valid_from: datetime
    expires_at: datetime
    scopes: tuple[StrategyScopeBinding, ...]
    capital_budget_usdt: Decimal
    max_loss_usdt: Decimal
    max_entries: int
    max_orders_per_hour: int = 30
    fee_bps: Decimal = Decimal("5")
    gap_buffer_bps: Decimal = Decimal("10")
    kill_switch_bound: bool = True
    execution_plane: str = "paper"

    def __post_init__(self) -> None:
        if not self.mandate_id.strip() or not self.account_scope.strip():
            raise PreAuthorizationError("INVALID_MANDATE_IDENTITY")
        granter = self.granted_by.strip().upper()
        if not granter or granter in {"AI", "AGENT", "AUTO", "SYSTEM", "BOT"}:
            raise PreAuthorizationError("OWNER_APPROVER_REQUIRED")
        if self.execution_plane != "paper":
            raise PreAuthorizationError("ONLY_PAPER_PLANE_AUTHORIZED_WITHOUT_FROZEN_GATE")
        if not self.kill_switch_bound:
            raise PreAuthorizationError("KILL_SWITCH_BINDING_REQUIRED")
        if self.valid_from.utcoffset() is None or self.expires_at.utcoffset() is None:
            raise PreAuthorizationError("TZ_AWARE_WINDOW_REQUIRED")
        if self.valid_from >= self.expires_at:
            raise PreAuthorizationError("INVALID_WINDOW")
        if not self.scopes:
            raise PreAuthorizationError("EMPTY_SCOPES")
        if self.capital_budget_usdt <= 0 or not (Decimal("0") < self.max_loss_usdt <= self.capital_budget_usdt):
            raise PreAuthorizationError("INVALID_RISK_LIMITS")
        if self.max_entries <= 0 or self.max_orders_per_hour <= 0:
            raise PreAuthorizationError("INVALID_RATE_LIMITS")
        seen_symbols: set[str] = set()
        for sc in self.scopes:
            if not sc.symbol.strip() or not sc.strategy_identity.strip() or not sc.strategy_version.strip():
                raise PreAuthorizationError("INVALID_SCOPE_BINDING")
            if sc.max_notional_usdt <= 0 or sc.max_notional_usdt > self.capital_budget_usdt:
                raise PreAuthorizationError("INVALID_SCOPE_CAP")
            if sc.symbol in seen_symbols:
                raise PreAuthorizationError(f"DUPLICATE_SYMBOL_SCOPE:{sc.symbol}")
            seen_symbols.add(sc.symbol)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mandate_id": self.mandate_id,
            "account_scope": self.account_scope,
            "granted_by": self.granted_by,
            "granted_at": self.granted_at.isoformat(),
            "valid_from": self.valid_from.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "scopes": [s.to_dict() for s in self.scopes],
            "capital_budget_usdt": str(self.capital_budget_usdt),
            "max_loss_usdt": str(self.max_loss_usdt),
            "max_entries": int(self.max_entries),
            "max_orders_per_hour": int(self.max_orders_per_hour),
            "fee_bps": str(self.fee_bps),
            "gap_buffer_bps": str(self.gap_buffer_bps),
            "kill_switch_bound": bool(self.kill_switch_bound),
            "execution_plane": self.execution_plane,
        }

    @property
    def mandate_sha256(self) -> str:
        return hashlib.sha256(canonical_json(self.to_dict()).encode("utf-8")).hexdigest()


class PreAuthorizationStore:
    """ACID SQLite store for pre-authorization mandate lifecycle and audit trail."""

    def __init__(self, path: Path) -> None:
        self.path = path.resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._write() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS mandates ("
                "  mandate_id TEXT PRIMARY KEY,"
                "  mandate_sha256 TEXT NOT NULL,"
                "  account_scope TEXT NOT NULL,"
                "  state TEXT NOT NULL,"
                "  payload_json TEXT NOT NULL,"
                "  updated_at TEXT NOT NULL"
                ")"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS mandate_events ("
                "  seq INTEGER PRIMARY KEY AUTOINCREMENT,"
                "  mandate_id TEXT NOT NULL,"
                "  event_type TEXT NOT NULL,"
                "  actor TEXT NOT NULL,"
                "  reason TEXT NOT NULL,"
                "  at TEXT NOT NULL"
                ")"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS economic_attribution ("
                "  seq INTEGER PRIMARY KEY AUTOINCREMENT,"
                "  mandate_id TEXT NOT NULL,"
                "  attempt_id TEXT UNIQUE NOT NULL,"
                "  symbol TEXT NOT NULL,"
                "  gross_pnl_usdt TEXT NOT NULL,"
                "  fee_usdt TEXT NOT NULL,"
                "  slippage_usdt TEXT NOT NULL,"
                "  funding_usdt TEXT NOT NULL,"
                "  net_pnl_usdt TEXT NOT NULL,"
                "  source_plane TEXT NOT NULL,"
                "  settled_at TEXT NOT NULL"
                ")"
            )

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(str(self.path))) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def register(self, mandate: PreAuthorizationMandate, *, now: datetime) -> str:
        sha = mandate.mandate_sha256
        payload = json.dumps(mandate.to_dict(), sort_keys=True)
        with self._write() as db:
            if db.execute("SELECT 1 FROM mandates WHERE mandate_id=?", (mandate.mandate_id,)).fetchone():
                raise PreAuthorizationError(f"MANDATE_EXISTS:{mandate.mandate_id}")
            db.execute(
                "INSERT INTO mandates VALUES(?,?,?,?,?,?)",
                (mandate.mandate_id, sha, mandate.account_scope, STATE_DRAFT, payload, now.isoformat()),
            )
            db.execute(
                "INSERT INTO mandate_events(mandate_id,event_type,actor,reason,at) VALUES(?,?,?,?,?)",
                (mandate.mandate_id, "REGISTERED", mandate.granted_by, "initial registration", now.isoformat()),
            )
        return sha

    def transition(
        self,
        mandate_id: str,
        target_state: str,
        *,
        actor: str,
        reason: str,
        now: datetime,
    ) -> None:
        if target_state not in VALID_MANDATE_STATES:
            raise PreAuthorizationError(f"INVALID_STATE:{target_state}")
        with self._write() as db:
            row = db.execute("SELECT state FROM mandates WHERE mandate_id=?", (mandate_id,)).fetchone()
            if not row:
                raise PreAuthorizationError(f"MANDATE_NOT_FOUND:{mandate_id}")
            current = row[0]
            if current == STATE_REVOKED:
                raise PreAuthorizationError("REVOKED_MANDATE_IS_TERMINAL")
            allowed = {
                STATE_DRAFT: {STATE_ACTIVE, STATE_REVOKED},
                STATE_ACTIVE: {STATE_SUSPENDED, STATE_REVOKED, STATE_EXPIRED},
                STATE_SUSPENDED: {STATE_ACTIVE, STATE_REVOKED, STATE_EXPIRED},
                STATE_EXPIRED: {STATE_REVOKED},
            }.get(current, set())
            if target_state not in allowed:
                raise PreAuthorizationError(f"INVALID_TRANSITION:{current}->{target_state}")
            db.execute(
                "UPDATE mandates SET state=?, updated_at=? WHERE mandate_id=?",
                (target_state, now.isoformat(), mandate_id),
            )
            db.execute(
                "INSERT INTO mandate_events(mandate_id,event_type,actor,reason,at) VALUES(?,?,?,?,?)",
                (mandate_id, f"STATE_{target_state}", actor, reason, now.isoformat()),
            )

    def get(self, mandate_id: str) -> dict[str, Any] | None:
        with closing(sqlite3.connect(str(self.path))) as db:
            row = db.execute(
                "SELECT mandate_id,mandate_sha256,account_scope,state,payload_json,updated_at "
                "FROM mandates WHERE mandate_id=?",
                (mandate_id,),
            ).fetchone()
            if not row:
                return None
            events = [
                {"seq": r[0], "event_type": r[1], "actor": r[2], "reason": r[3], "at": r[4]}
                for r in db.execute(
                    "SELECT seq,event_type,actor,reason,at FROM mandate_events WHERE mandate_id=? ORDER BY seq",
                    (mandate_id,),
                )
            ]
        payload = json.loads(row[4])
        recomputed = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
        return {
            "mandate_id": row[0],
            "mandate_sha256": row[1],
            "integrity_ok": recomputed == row[1],
            "account_scope": row[2],
            "state": row[3],
            "payload": payload,
            "updated_at": row[5],
            "events": events,
        }

    def list_mandates(self) -> list[dict[str, Any]]:
        with closing(sqlite3.connect(str(self.path))) as db:
            ids = [r[0] for r in db.execute("SELECT mandate_id FROM mandates ORDER BY updated_at DESC")]
        return [m for mid in ids if (m := self.get(mid)) is not None]

    def record_attribution(
        self,
        *,
        mandate_id: str,
        attempt_id: str,
        symbol: str,
        gross_pnl_usdt: Decimal,
        fee_usdt: Decimal,
        slippage_usdt: Decimal,
        funding_usdt: Decimal,
        net_pnl_usdt: Decimal,
        settled_at: datetime,
    ) -> None:
        with self._write() as db:
            db.execute(
                "INSERT OR IGNORE INTO economic_attribution("
                "  mandate_id,attempt_id,symbol,gross_pnl_usdt,fee_usdt,slippage_usdt,"
                "  funding_usdt,net_pnl_usdt,source_plane,settled_at"
                ") VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    mandate_id,
                    attempt_id,
                    symbol,
                    str(gross_pnl_usdt),
                    str(fee_usdt),
                    str(slippage_usdt),
                    str(funding_usdt),
                    str(net_pnl_usdt),
                    "PAPER_SIMULATION",
                    settled_at.isoformat(),
                ),
            )

    def list_attributions(self, mandate_id: str | None = None) -> list[dict[str, Any]]:
        with closing(sqlite3.connect(str(self.path))) as db:
            if mandate_id is None:
                rows = db.execute(
                    "SELECT mandate_id,attempt_id,symbol,gross_pnl_usdt,fee_usdt,slippage_usdt,"
                    "funding_usdt,net_pnl_usdt,source_plane,settled_at FROM economic_attribution ORDER BY seq"
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT mandate_id,attempt_id,symbol,gross_pnl_usdt,fee_usdt,slippage_usdt,"
                    "funding_usdt,net_pnl_usdt,source_plane,settled_at FROM economic_attribution "
                    "WHERE mandate_id=? ORDER BY seq",
                    (mandate_id,),
                ).fetchall()
        return [
            {
                "mandate_id": r[0],
                "attempt_id": r[1],
                "symbol": r[2],
                "gross_pnl_usdt": r[3],
                "fee_usdt": r[4],
                "slippage_usdt": r[5],
                "funding_usdt": r[6],
                "net_pnl_usdt": r[7],
                "source_plane": r[8],
                "settled_at": r[9],
            }
            for r in rows
        ]


class AutonomousPaperCoordinator:
    """Coordinates autonomous paper trading under a verified ``PreAuthorizationMandate``.

    Binds ``PreAuthorizationStore`` + ``PaperPortfolioBudget`` + ``ExecutionPipeline``
    (with ``FakeExchange``) + ``Repository``, enforcing:
      - kill-switch fail-closed auto-degradation (close-only when abnormal),
      - whole-account reconciliation before every entry,
      - per-hour order rate limiting,
      - crash/restart idempotent recovery,
      - full cost & funding economic attribution on settlement.
    """

    def __init__(
        self,
        *,
        mandate: PreAuthorizationMandate,
        store: PreAuthorizationStore,
        budget: PaperPortfolioBudget,
        exchange: FakeExchange,
        repository: Repository,
        pipeline: ExecutionPipeline,
        kill_switch_ok: Callable[[], bool] = lambda: True,
    ) -> None:
        if type(exchange) is not FakeExchange:
            raise PreAuthorizationError("FAKE_EXCHANGE_REQUIRED")
        self.mandate = mandate
        self.store = store
        self.budget = budget
        self.exchange = exchange
        self.repository = repository
        self.pipeline = pipeline
        self._kill_switch_ok = kill_switch_ok
        self._recent_order_times: list[datetime] = []

    def bind_and_activate(self, *, now: datetime) -> str:
        """Register & activate mandate and bind the backing ``PaperPortfolioBudget`` window."""
        sha = self.store.register(self.mandate, now=now)
        self.store.transition(
            self.mandate.mandate_id,
            STATE_ACTIVE,
            actor=self.mandate.granted_by,
            reason="owner activated paper pre-authorization mandate",
            now=now,
        )
        scopes = {
            sc.symbol: (sc.strategy_identity, sc.strategy_version, sc.max_notional_usdt)
            for sc in self.mandate.scopes
        }
        self.budget.bind_window(
            valid_from=self.mandate.valid_from,
            expires=self.mandate.expires_at,
            scopes=scopes,
            max_entries=self.mandate.max_entries,
        )
        return sha

    def revoke(self, *, actor: str, reason: str, now: datetime) -> None:
        """Immediately revoke both mandate store and paper budget window."""
        self.store.transition(self.mandate.mandate_id, STATE_REVOKED, actor=actor, reason=reason, now=now)
        self.budget.revoke_window()

    def _assert_active_for_new_risk(self, now: datetime) -> None:
        rec = self.store.get(self.mandate.mandate_id)
        if not rec or not rec["integrity_ok"]:
            raise PreAuthorizationError("MANDATE_INTEGRITY_FAILED")
        if rec["state"] != STATE_ACTIVE:
            raise PreAuthorizationError(f"MANDATE_NOT_ACTIVE:{rec['state']}")
        if not (self.mandate.valid_from <= now < self.mandate.expires_at):
            self.store.transition(
                self.mandate.mandate_id,
                STATE_EXPIRED,
                actor="SYSTEM_CLOCK",
                reason="mandate validity window elapsed",
                now=now,
            )
            raise PreAuthorizationError("MANDATE_EXPIRED")
        if not self._kill_switch_ok():
            raise PreAuthorizationError("KILL_SWITCH_DEGRADED_CLOSE_ONLY")
        cutoff = now - timedelta(hours=1)
        self._recent_order_times = [t for t in self._recent_order_times if t >= cutoff]
        if len(self._recent_order_times) >= self.mandate.max_orders_per_hour:
            raise PreAuthorizationError("ORDER_RATE_LIMIT_EXCEEDED")

    def execute_autonomous_entry(
        self,
        *,
        intent: TradeIntent,
        attempt_id: str,
        authorization_store: ProductionExecutionAuthorizationStore,
        ledger: ProductionExecutionAttemptLedger,
        now: datetime,
    ) -> dict[str, Any]:
        """Autonomously open a position inside an active paper mandate (no per-trade HITL)."""
        self._assert_active_for_new_risk(now)
        self.budget.reserve(
            intent,
            attempt_id,
            authorization_store=authorization_store,
            ledger=ledger,
            exchange=self.exchange,
            now=now,
        )
        proposal = self.pipeline.propose(intent)
        if not proposal.approval:
            reason = getattr(proposal, "rejection_reason", None) or getattr(proposal, "error", None) or str(proposal)
            raise PreAuthorizationError(f"PROPOSAL_REJECTED:{reason}")

        self.budget.begin_submission(
            intent,
            attempt_id,
            authorization_store=authorization_store,
            ledger=ledger,
            exchange=self.exchange,
            repository=self.repository,
            now=now,
        )
        order = self.pipeline.confirm_and_execute(proposal.approval.approval_id)
        if not order.success:
            raise PreAuthorizationError(f"EXECUTION_FAILED:{order.error}")
        self._recent_order_times.append(now)

        # Mirror fill onto FakeExchange position state and advance canonical attempt ledger.
        prev_pos = self.exchange.fetch_position_size(intent.symbol)
        signed_qty = order.amount if intent.intent_type.value == "open_long" else -order.amount
        self.exchange.set_position_size(intent.symbol, prev_pos + signed_qty)
        observed = self.exchange.query_order(intent.symbol, client_order_id=order.client_order_id)
        if observed is None:
            raise PreAuthorizationError("ORDER_NOT_OBSERVED_AFTER_SUBMIT")
        ledger.mark(attempt_id, STATE_SUBMITTED, exchange_order_id=observed["id"], now=now)
        ledger.mark(attempt_id, STATE_COMPLETE, now=now)
        return {
            "attempt_id": attempt_id,
            "order_id": observed["id"],
            "symbol": intent.symbol,
            "filled_qty": str(order.amount),
            "fill_price": str(order.fill_price),
            "mandate_id": self.mandate.mandate_id,
            "mandate_sha256": self.mandate.mandate_sha256,
        }

    def close_and_settle_position(
        self,
        *,
        attempt_id: str,
        symbol: str,
        ledger: ProductionExecutionAttemptLedger,
        trigger_order_id: str,
        now: datetime,
        allow_fees: bool = True,
        funding_usdt: Decimal = Decimal("0"),
        slippage_usdt: Decimal = Decimal("0"),
    ) -> dict[str, Any]:
        """Process protective fill, cancel sibling orders, settle hold, and record economic attribution.

        Closing & risk reduction remains allowed even if the kill switch is tripped or mandate expired.
        """
        pos = self.repository.get_open_position_for_symbol(symbol)
        if pos is None:
            raise PreAuthorizationError(f"NO_OPEN_POSITION:{symbol}")
        self.exchange.fill_order(trigger_order_id)
        prot = self.pipeline.run_protector()
        if pos.position_id not in prot.get("closed_positions", []):
            raise PreAuthorizationError(f"PROTECTOR_DID_NOT_CLOSE:{pos.position_id}")
        for sibling in self.exchange.fetch_open_conditional_orders(symbol):
            self.exchange.cancel_conditional_order(symbol, sibling["algoId"])

        net_cash = self.budget.settle_flat(
            attempt_id,
            ledger=ledger,
            exchange=self.exchange,
            repository=self.repository,
            allow_fees=allow_fees,
            funding_usdt=funding_usdt,
        )
        fills = self.repository.effective_fills_for_symbol(symbol)
        total_fees = sum((Decimal(f["fee_usdt"] or "0") for f in fills[-2:]), Decimal("0"))
        gross_pnl = net_cash + total_fees - (funding_usdt if allow_fees else Decimal("0"))
        self.store.record_attribution(
            mandate_id=self.mandate.mandate_id,
            attempt_id=attempt_id,
            symbol=symbol,
            gross_pnl_usdt=gross_pnl,
            fee_usdt=total_fees,
            slippage_usdt=slippage_usdt,
            funding_usdt=funding_usdt if allow_fees else Decimal("0"),
            net_pnl_usdt=net_cash,
            settled_at=now,
        )
        return {
            "attempt_id": attempt_id,
            "symbol": symbol,
            "gross_pnl_usdt": str(gross_pnl),
            "fee_usdt": str(total_fees),
            "slippage_usdt": str(slippage_usdt),
            "funding_usdt": str(funding_usdt if allow_fees else Decimal("0")),
            "net_pnl_usdt": str(net_cash),
            "source_plane": "PAPER_SIMULATION",
        }

    def recover_after_restart(
        self,
        *,
        ledgers: Mapping[str, ProductionExecutionAttemptLedger],
        now: datetime,
    ) -> dict[str, Any]:
        """Idempotent restart recovery: audit unresolved attempts and auto-suspend on anomalies."""
        recon = self.budget.reconcile_account(exchange=self.exchange, repository=self.repository)
        unresolved: list[dict[str, Any]] = []
        for aid, ledger in sorted(ledgers.items()):
            latest = ledger.latest(aid)
            if latest.state in (STATE_RESERVED, STATE_SUBMITTING, STATE_SUBMITTED):
                unresolved.append(
                    {
                        "attempt_id": aid,
                        "state": latest.state,
                        "trade_intent_id": latest.trade_intent_id,
                        "exchange_order_id": latest.exchange_order_id,
                    }
                )
        degraded = False
        if not recon["clean"] or any(u["state"] == STATE_SUBMITTING for u in unresolved):
            rec = self.store.get(self.mandate.mandate_id)
            if rec and rec["state"] == STATE_ACTIVE:
                self.store.transition(
                    self.mandate.mandate_id,
                    STATE_SUSPENDED,
                    actor="RESTART_RECOVERY",
                    reason=f"anomalies={recon['anomalies']} unresolved={len(unresolved)}",
                    now=now,
                )
                degraded = True
        return {
            "mandate_id": self.mandate.mandate_id,
            "reconciliation": recon,
            "unresolved_attempts": unresolved,
            "auto_suspended": degraded,
            "recovered_at": now.isoformat(),
        }

    def snapshot(self, *, now: datetime) -> dict[str, Any]:
        """Structured read-only status projection for workbench UI and ops monitoring."""
        rec = self.store.get(self.mandate.mandate_id)
        recon = self.budget.reconcile_account(exchange=self.exchange, repository=self.repository)
        attributions = self.store.list_attributions(self.mandate.mandate_id)
        return {
            "mandate": rec,
            "kill_switch_normal": bool(self._kill_switch_ok()),
            "reconciliation": recon,
            "attributions": attributions,
            "observed_at": now.isoformat(),
            "execution_plane": self.mandate.execution_plane,
            "authorizes_live_orders": False,
        }
