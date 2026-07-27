from __future__ import annotations

from decimal import Decimal

from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.safety.kill import KillSwitch
from sigforge.layer5_execution.safety.flatten import EmergencyFlatten
from sigforge.persistence.repository import Repository
from tests.integration.spine_fixtures import make_limits


def _pipeline(tmp_path, *, protector_stops_v0, execution_backend):
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "pw.db")
    pipe = ExecutionPipeline(
        ex,
        repo,
        make_limits(),
        audit_dir=tmp_path / "audit",
        execution_backend=execution_backend,
        protector_stops_v0=protector_stops_v0,
    )
    return pipe, ex, repo


def test_flag_on_native_injects_safety(tmp_path):
    pipe, _ex, _repo = _pipeline(
        tmp_path, protector_stops_v0=True, execution_backend="native"
    )
    assert pipe.protector_stops_v0 is True
    assert pipe.protector.protector_stops_v0 is True
    assert isinstance(pipe.protector.kill_switch, KillSwitch)
    assert isinstance(pipe.protector.emergency_flatten, EmergencyFlatten)


def test_flag_off_no_safety(tmp_path):
    pipe, _ex, _repo = _pipeline(
        tmp_path, protector_stops_v0=False, execution_backend="native"
    )
    assert pipe.protector_stops_v0 is False
    assert pipe.protector.protector_stops_v0 is False
    assert pipe.protector.kill_switch is None
    assert pipe.protector.emergency_flatten is None


def test_flag_on_non_native_no_safety(tmp_path):
    # Escalation is native-only; bridge/paper backends must not wire Safety.
    pipe, _ex, _repo = _pipeline(
        tmp_path, protector_stops_v0=True, execution_backend="paper"
    )
    assert pipe.protector.kill_switch is None
    assert pipe.protector.emergency_flatten is None


def test_run_protector_logs_report(tmp_path):
    pipe, _ex, _repo = _pipeline(
        tmp_path, protector_stops_v0=False, execution_backend="paper"
    )
    calls = []
    original = pipe.audit.log_protector

    def spy(report, trace_id=None):
        calls.append((report, trace_id))
        return original(report, trace_id=trace_id)

    pipe.audit.log_protector = spy
    report = pipe.run_protector(trace_id="t-123")
    assert calls and calls[0][1] == "t-123"
    assert calls[0][0] is report
    assert "checked" in report
