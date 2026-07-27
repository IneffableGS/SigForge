from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

from sigforge.contracts.position import Position
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.protector import Protector
from sigforge.layer5_execution.safety.kill import KillSwitch
from sigforge.layer5_execution.safety.machine import SafetyStateMachine
from sigforge.layer5_execution.safety.state import SafetyState
from sigforge.persistence.repository import Repository


def _seed_truth(repo, verified=True):
    repo.save_execution_truth_state(SimpleNamespace(truth_verified=verified))


def _position(repo, **o):
    base = dict(
        position_id="p1", symbol="BTC/USDT", side="long", size=Decimal("0.1"),
        entry_price=Decimal("100"), signal_id="i1", opened_at=datetime.now(timezone.utc),
        stop_loss_price=Decimal("98"), take_profit_price=Decimal("106"),
    )
    base.update(o)
    pos = Position(**base)
    repo.save_position(pos)
    return pos


def _protector(repo, ex):
    return Protector(
        ex,
        repo,
        execution_backend="native",
        kill_switch=KillSwitch(repo),
        protector_stops_v0=True,
        escalate_after_misses=3,
    )


def test_orphan_three_rounds_triggers_real_halt(tmp_path):
    repo = Repository(tmp_path / "int.db")
    SafetyStateMachine(repo)  # seed NORMAL
    _seed_truth(repo)
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    ex.fail_stop_loss = True  # orphan SL replenish always fails
    _position(repo)
    protector = _protector(repo, ex)

    for _ in range(2):
        report = protector.run_once()
        assert report["escalations"] == []
    assert SafetyStateMachine(repo).state == SafetyState.NORMAL

    report = protector.run_once()  # third consecutive miss
    assert report["escalations"]
    assert SafetyStateMachine(repo).state == SafetyState.HALTED


def test_healthy_round_does_not_halt(tmp_path):
    repo = Repository(tmp_path / "int2.db")
    SafetyStateMachine(repo)
    _seed_truth(repo)
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    _position(repo)  # SL replenishes fine (no fault injection)
    protector = _protector(repo, ex)

    for _ in range(5):
        report = protector.run_once()
        assert report["escalations"] == []
    assert SafetyStateMachine(repo).state == SafetyState.NORMAL


def test_success_resets_before_threshold(tmp_path):
    repo = Repository(tmp_path / "int3.db")
    SafetyStateMachine(repo)
    _seed_truth(repo)
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    ex.fail_stop_loss = True
    _position(repo)
    protector = _protector(repo, ex)

    protector.run_once()
    protector.run_once()  # miss_count == 2
    ex.fail_stop_loss = False  # recovers before third miss
    report = protector.run_once()
    assert report["escalations"] == []
    assert SafetyStateMachine(repo).state == SafetyState.NORMAL
