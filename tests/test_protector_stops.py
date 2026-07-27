from datetime import datetime, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.position import Position
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.protector import Protector
from sigforge.persistence.repository import Repository


class RecordingKill:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def trigger(self, *, reason: str, source: str, **kwargs):
        self.calls.append((reason, source))
        return {"ok": True}


class RecordingFlatten:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def request(self, *, reason: str, source: str, **kwargs):
        self.calls.append((reason, source))
        return {"ok": True}


def _seed_truth_ok(repo: Repository) -> None:
    repo.set_state(
        "execution_truth_state",
        '{"truth_verified": true, "opens_blocked": false, "recovery_state": "synced"}',
    )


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


@pytest.fixture()
def env(tmp_path):
    repo = Repository(tmp_path / "p3f.db")
    _seed_truth_ok(repo)
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    return repo, ex


def _protector(repo, ex, kill, flat=None, misses=3):
    return Protector(
        ex, repo,
        kill_switch=kill, emergency_flatten=flat,
        protector_stops_v0=True, escalate_after_misses=misses,
    )


def test_fake_exchange_fail_stop_loss_toggle():
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    ex.fail_stop_loss = True
    raised = False
    try:
        ex.create_stop_loss("BTC/USDT", "sell", Decimal("0.1"), Decimal("98"))
    except RuntimeError:
        raised = True
    assert raised is True


def test_misses_below_threshold_no_escalation(env):
    repo, ex = env
    ex.fail_stop_loss = True
    _position(repo)
    kill = RecordingKill()
    prot = _protector(repo, ex, kill, misses=3)
    prot.run_once()
    prot.run_once()
    assert kill.calls == []


def test_misses_at_threshold_escalates_halt(env):
    repo, ex = env
    ex.fail_stop_loss = True
    _position(repo)
    kill = RecordingKill()
    prot = _protector(repo, ex, kill, misses=3)
    prot.run_once(); prot.run_once()
    report = prot.run_once()
    assert kill.calls == [("orphan_protection:p1", "auto:protector")]
    assert report["escalations"][0]["kind"] == "orphan_protection"


def test_success_resets_counter(env):
    repo, ex = env
    ex.fail_stop_loss = True
    _position(repo)
    kill = RecordingKill()
    prot = _protector(repo, ex, kill, misses=3)
    prot.run_once(); prot.run_once()
    ex.fail_stop_loss = False
    prot.run_once()
    state = prot._load_protector_state()
    assert state.get("p1", {}).get("miss_count", 0) == 0
    assert kill.calls == []


def test_counter_persists_across_new_protector(env):
    repo, ex = env
    ex.fail_stop_loss = True
    _position(repo)
    kill = RecordingKill()
    _protector(repo, ex, kill, misses=3).run_once()
    _protector(repo, ex, kill, misses=3).run_once()
    _protector(repo, ex, kill, misses=3).run_once()
    assert kill.calls == [("orphan_protection:p1", "auto:protector")]


def test_closed_position_entry_removed(env):
    repo, ex = env
    ex.fail_stop_loss = True
    _position(repo)
    kill = RecordingKill()
    prot = _protector(repo, ex, kill, misses=3)
    prot.run_once()
    repo.close_position("p1")
    prot.run_once()
    state = prot._load_protector_state()
    assert "p1" not in state


def test_truth_degraded_skips(env):
    repo, ex = env
    repo.set_state("execution_truth_state", '{"truth_verified": false}')
    ex.fail_stop_loss = True
    _position(repo)
    kill = RecordingKill()
    prot = _protector(repo, ex, kill, misses=3)
    report = prot.run_once()
    assert report["skipped_untrusted"] is True
    assert kill.calls == []
    assert report["replenished_sl"] == []


def test_liquidation_force_reduce_failure_emergency(env):
    repo, ex = env
    _position(repo, leverage=3, liquidation_price=Decimal("67"), stop_loss_order_id="x")
    ex.set_price("BTC/USDT", Decimal("70"))
    ex.fail_entry = True
    kill = RecordingKill()
    flat = RecordingFlatten()
    prot = _protector(repo, ex, kill, flat, misses=3)
    prot.run_once()
    assert kill.calls == [("liquidation_unrecoverable:p1", "auto:protector_unrecoverable")]
    assert flat.calls == [("liquidation_unrecoverable:p1", "auto:protector_unrecoverable")]


def test_flag_off_zero_side_effects(env):
    repo, ex = env
    ex.fail_stop_loss = True
    _position(repo)
    kill = RecordingKill()
    prot = Protector(ex, repo, kill_switch=kill, protector_stops_v0=False)
    report = prot.run_once()
    assert kill.calls == []
    assert report.get("escalations", []) == []
    assert prot._load_protector_state() == {}