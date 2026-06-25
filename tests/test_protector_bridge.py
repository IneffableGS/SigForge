from datetime import datetime, timezone
from decimal import Decimal

from sigforge.contracts.position import Position
from sigforge.layer5_execution.bridge.schema import EngineTarget
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.protector import Protector
from sigforge.persistence.repository import Repository


def _position(repo, **overrides):
    base = dict(
        position_id="p1",
        symbol="BTC/USDT",
        side="long",
        size=Decimal("0.1"),
        entry_price=Decimal("100"),
        signal_id="i1",
        opened_at=datetime.now(timezone.utc),
        stop_loss_price=Decimal("98"),
        take_profit_price=Decimal("106"),
    )
    base.update(overrides)
    pos = Position(**base)
    repo.save_position(pos)
    return pos


def test_orphan_sl_inserts_bridge_force_reduce(tmp_path):
    repo = Repository(tmp_path / "p.db")
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    bridge = SignalBridge(tmp_path / "s.db")
    protector = Protector(
        ex,
        repo,
        signal_bridge=bridge,
        execution_backend="freqtrade",
        resolve_engine_target=lambda: EngineTarget.FREQTRADE,
    )
    _position(repo)

    report = protector.run_once()

    assert "p1" in report["force_reduced"]
    assert report["replenished_sl"] == []
    assert repo.get_position("p1").stop_loss_order_id is None
    pending = bridge.list_pending(engine_target=EngineTarget.FREQTRADE)
    assert len(pending) == 1
    assert pending[0]["intent_type"] == "force_reduce"
    assert pending[0]["metadata"]["reason"] == "orphan_sl"


def test_orphan_sl_uses_native_engine_target_on_fallback(tmp_path):
    repo = Repository(tmp_path / "p2.db")
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    bridge = SignalBridge(tmp_path / "s.db")
    protector = Protector(
        ex,
        repo,
        signal_bridge=bridge,
        execution_backend="freqtrade",
        resolve_engine_target=lambda: EngineTarget.NATIVE,
    )
    _position(repo)

    report = protector.run_once()

    assert "p1" in report["force_reduced"]
    pending = bridge.list_pending(engine_target=EngineTarget.NATIVE)
    assert len(pending) == 1
    assert pending[0]["intent_type"] == "force_reduce"
