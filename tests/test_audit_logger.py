import json
from datetime import datetime, timezone
from decimal import Decimal

from sigforge.audit.logger import AuditLogger
from sigforge.contracts.execution import OrderResult, RiskCheckResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent


def _intent():
    return TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime(2030, 1, 1, tzinfo=timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )


def _read_lines(log_dir):
    files = list(log_dir.glob("audit-*.jsonl"))
    assert files
    return [json.loads(line) for line in files[0].read_text(encoding="utf-8").splitlines()]


def test_log_proposal_writes_record(tmp_path):
    audit = AuditLogger(log_dir=tmp_path)
    audit.log_proposal(_intent(), RiskCheckResult(passed=True), trace_id="tr1")
    records = _read_lines(tmp_path)
    assert records[-1]["event"] == "proposal"
    assert records[-1]["trace_id"] == "tr1"


def test_log_execution_writes_result(tmp_path):
    audit = AuditLogger(log_dir=tmp_path)
    audit.log_execution("appr-1", OrderResult(success=True, order_id="o1"), trace_id="tr2")
    records = _read_lines(tmp_path)
    assert records[-1]["event"] == "execution"
    assert records[-1]["result"]["order_id"] == "o1"


def test_log_rejection(tmp_path):
    audit = AuditLogger(log_dir=tmp_path)
    audit.log_rejection("appr-1", "user")
    records = _read_lines(tmp_path)
    assert records[-1]["event"] == "rejection"
    assert records[-1]["reason"] == "user"
