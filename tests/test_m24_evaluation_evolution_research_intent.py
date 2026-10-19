"""M24: EconomicEvaluation -> Evolution -> ResearchIntent -> Research (closure, non-live)."""
from __future__ import annotations
from decimal import Decimal

H1 = "a" * 64
H2 = "b" * 64
H4 = "d" * 64


def _sample(**over):
    from sigforge.application.economic_lifecycle import SampleBinding, build_sample_from_fills, parse_execution_fill
    def _row(fid, **kw):
        row = {"fill_id": fid, "symbol": "SOLUSDT", "side": "buy", "amount": "2", "price": "100", "filled_at": "2026-01-01T00:00:00Z", "fee_usdt": "0.1"}
        row.update(kw)
        return parse_execution_fill(row)
    entry = [_row("m24-e1"), _row("m24-e2", price="102")]
    exit_ = [_row("m24-x1", side="sell", amount="4", price="110")]
    kw = dict(entry_fills=entry, exit_fills=exit_, binding=SampleBinding(research_unit_ref="RG-M24", lock_sha256=H1, dataset_identity_fingerprint=H2, hypothesis_identity_fingerprint=H4), slippage=Decimal("0.10"), funding=Decimal("0.05"))
    kw.update(over)
    return build_sample_from_fills(**kw)


def test_m24a_success_finding():
    from sigforge.application.economic_evaluation_boundary import evaluation_finding_for_sample
    f = evaluation_finding_for_sample(_sample())
    assert f["status"] == "SUCCESS"
    assert f["economic_sample_identity"]


def test_m24b_fail_finding():
    from sigforge.application.economic_evaluation_boundary import evaluation_finding_for_sample
    entry = [_row("m24-f1") for _row in [lambda fid, **kw: {"fill_id": fid, "symbol": "SOLUSDT", "side": "buy", "amount": "2", "price": "100", "filled_at": "2026-01-01T00:00:00Z", "fee_usdt": None}]]
    from sigforge.application.economic_lifecycle import SampleBinding, build_sample_from_fills, parse_execution_fill
    e = [parse_execution_fill({"fill_id": "m24-f1", "symbol": "SOLUSDT", "side": "buy", "amount": "2", "price": "100", "filled_at": "2026-01-01T00:00:00Z", "fee_usdt": None})]
    x = [parse_execution_fill({"fill_id": "m24-f2", "symbol": "SOLUSDT", "side": "sell", "amount": "2", "price": "110", "filled_at": "2026-01-01T00:00:00Z", "fee_usdt": None})]
    s = build_sample_from_fills(entry_fills=e, exit_fills=x, binding=SampleBinding(research_unit_ref="RG-M24", lock_sha256=H1, dataset_identity_fingerprint=H2, hypothesis_identity_fingerprint=H4), slippage=Decimal("0.10"), funding=Decimal("0.05"))
    f = evaluation_finding_for_sample(s)
    assert f["status"] == "FAIL"


def test_m24c_unknown_finding():
    from sigforge.application.economic_evaluation_boundary import evaluation_finding_for_sample
    f = evaluation_finding_for_sample(None)
    assert f["status"] == "UNKNOWN"


def test_m24d_insufficient_finding():
    from sigforge.application.economic_evaluation_boundary import evaluation_finding_for_sample
    from sigforge.contracts.economic_execution_event import EconomicExecutionEvent
    from sigforge.contracts.economic_sample import EconomicSample
    from sigforge.contracts.lifecycle_identity import LifecycleIdentity
    from sigforge.contracts.execution_model_registry import ExecutionModelRef
    entry = EconomicExecutionEvent(event_role="ENTRY", provenance="PAPER_SIMULATION", event_ts="2026-01-01T00:00:00.000000Z", price_vwap=Decimal("100"), qty=Decimal("2"), components=("m24-p1",), source_ref={"fill_id": "m24-p1"})
    exit_e = EconomicExecutionEvent(event_role="EXIT", provenance="PAPER_SIMULATION", event_ts="2026-01-01T00:00:00.000000Z", price_vwap=Decimal("105"), qty=Decimal("2"), components=("m24-p2",), source_ref={"fill_id": "m24-p2"})
    s = EconomicSample(research_unit_ref="RG-M24", lock_sha256=H1, dataset_identity_fingerprint=H2, hypothesis_identity_fingerprint=H4, lifecycle_identity=LifecycleIdentity(lifecycle_grouping_rule_ref="position-lifecycle-v1", symbol="SOLUSDT", side="long", entry_components=("m24-p1",), exit_components=("m24-p2",)), entry_event=entry, exit_event=exit_e, entry_notional=Decimal("200"), gross_pnl=Decimal("10"), fee=Decimal("0.2"), slippage=Decimal("0.1"), funding=Decimal("0.05"), net_pnl=Decimal("9.65"), net_bps=Decimal("482.5"), state="COMPLETE", reason_code="", provenance="PAPER_SIMULATION")
    f = evaluation_finding_for_sample(s)
    assert f["status"] == "INSUFFICIENT"


def _test_research_intent_scope(tmp_path):
    return {
        "hypothesis_id": "M24_TEST_ONLY",
        "symbol": "TEST/USDT",
        "timeframe": "1h",
        "bars": 120,
        "run_root": tmp_path / "not-run",
        "research_unit_ref": "M24_TEST_ONLY",
    }


def test_m24e_finding_to_intent(tmp_path):
    from sigforge.application.economic_evaluation_boundary import evaluation_finding_for_sample, research_intent_for_finding
    from sigforge.application.canonical_research_entry import ResearchIntent
    f = evaluation_finding_for_sample(_sample())
    intent = research_intent_for_finding(f, **_test_research_intent_scope(tmp_path))
    assert isinstance(intent, ResearchIntent)
    assert intent.hypothesis_id == "M24_TEST_ONLY"
    assert intent.research_unit_ref == "M24_TEST_ONLY"


def test_m24f_fail_does_not_touch_qualified(tmp_path):
    from sigforge.application.economic_evaluation_boundary import evaluation_finding_for_sample, research_intent_for_finding

    finding = evaluation_finding_for_sample(_sample(funding=None))
    assert finding["status"] == "FAIL"
    intent = research_intent_for_finding(
        finding, **_test_research_intent_scope(tmp_path)
    )
    assert intent.producer_identity.endswith(":FAIL")
    assert "ResearchQualified" not in type(intent).__name__

def test_m24g_unknown_unbound_finding_rejected(tmp_path):
    import pytest

    from sigforge.application.economic_evaluation_boundary import research_intent_for_finding

    with pytest.raises(ValueError, match="EVALUATION_FINDING_LINEAGE_INVALID"):
        research_intent_for_finding(
            {"status": "UNKNOWN"}, **_test_research_intent_scope(tmp_path)
        )

def test_m24h_intent_is_canonical_entry_input(tmp_path):
    from sigforge.application.canonical_research_entry import ResearchIntent, _validate_intent
    intent = ResearchIntent(hypothesis_id="H03", symbol="BTC/USDT", timeframe="1h", bars=120, run_root=tmp_path / "m24", producer_identity="m24-test")
    _validate_intent(intent)


def test_m24i_history_immutable():
    s = _sample()
    snap = s.economic_sample_id
    assert s.economic_sample_id == snap


def test_m24j_no_production_bypass():
    import pathlib
    src = pathlib.Path("src/sigforge/application/economic_evaluation_boundary.py").read_text(encoding="utf-8")
    for banned in ("form_candidate", "evaluate_evidence_package", "ProductionStrategyAuthority", "StrategyDecision(", "TradeIntent(", "oms.execute", "OrderManagementSystem", "create_entry_order"):
        assert banned not in src, banned


def test_m24k_lineage_mismatch_fail_closed():
    from sigforge.application.economic_evaluation_boundary import evaluation_finding_for_sample
    f = evaluation_finding_for_sample({"net_bps": "482.5"})
    assert f["status"] == "UNKNOWN"


def test_m24l_no_real_order():
    import pathlib
    for name in ("economic_evaluation_boundary.py",):
        text = (pathlib.Path("src/sigforge/application") / name).read_text(encoding="utf-8")
        assert "Binance" not in text and "ccxt" not in text.lower()


def test_research_intent_requires_explicit_target_scope():
    import pytest

    from sigforge.application.economic_evaluation_boundary import research_intent_for_finding

    with pytest.raises(TypeError):
        research_intent_for_finding({"status": "UNKNOWN"})


def test_research_intent_rejects_sample_identity_lineage_mismatch(tmp_path):
    import pytest

    from sigforge.application.economic_evaluation_boundary import (
        evaluation_finding_for_sample,
        research_intent_for_finding,
    )

    finding = evaluation_finding_for_sample(_sample())
    finding["lineage"] = {**finding["lineage"], "sample_id": "0" * 64}
    with pytest.raises(ValueError, match="EVALUATION_FINDING_LINEAGE_INVALID"):
        research_intent_for_finding(
            finding, **_test_research_intent_scope(tmp_path)
        )
