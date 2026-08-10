"""Sprint 28: realtime alpha evidence from profile factor store (non-simulated)."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.contracts.evidence_envelope import parse_envelope
from sigforge.layer2_factor.ic import pearson
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer2_forecast.realtime_alpha_evidence import (
    emit_realtime_alpha_evidence,
    realtime_orderbook_evidence,
)

EXCHANGE = "binance_futures"
HORIZON = "1m"
FACTOR = "ob_ofi_1m"


def _build_store(tmp_path: Path, *, n_timestamps: int) -> FactorPanelStore:
    store = FactorPanelStore(tmp_path / "panel.db")
    symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT"]
    factor_values = {"BTC/USDT": 1.0, "ETH/USDT": 2.0, "SOL/USDT": 3.0}
    returns = {"BTC/USDT": 0.1, "ETH/USDT": 0.0, "SOL/USDT": -0.1}
    for i in range(n_timestamps):
        ts = f"2026-08-{i + 1:02d}T00:00:00+00:00"
        for symbol in symbols:
            store.upsert_factors(
                ts=ts,
                exchange=EXCHANGE,
                symbol=symbol,
                factors={FACTOR: factor_values[symbol], "ob_cvd_slope_1m": factor_values[symbol] * 2},
            )
            store.upsert_forward_returns(
                ts=ts, exchange=EXCHANGE, symbol=symbol, returns={HORIZON: returns[symbol]}
            )
    return store


def test_realtime_evidence_exact_ic_and_provenance(tmp_path) -> None:
    store = _build_store(tmp_path, n_timestamps=12)
    evidence = realtime_orderbook_evidence(
        store,
        factor_ids=[FACTOR],
        exchange=EXCHANGE,
        horizon=HORIZON,
        window_days=12,
    )
    assert evidence.no_data is False
    expected = pearson([1.0, 2.0, 3.0], [0.1, 0.0, -0.1])
    assert evidence.ic_mean[FACTOR] == round(expected, 4)
    assert evidence.data_scope == "realtime_research"
    assert evidence.provenance["window_count"] == 12
    assert evidence.simulated is False


def test_insufficient_data_fails_closed(tmp_path) -> None:
    store = _build_store(tmp_path, n_timestamps=3)
    evidence = realtime_orderbook_evidence(
        store,
        factor_ids=[FACTOR],
        exchange=EXCHANGE,
        horizon=HORIZON,
        window_days=12,
        min_windows=10,
    )
    assert evidence.no_data is True
    assert evidence.ic_mean == {}
    assert any("insufficient" in r for r in evidence.reasons)


def test_emit_envelope_non_simulated_with_data_scope(tmp_path) -> None:
    store = _build_store(tmp_path, n_timestamps=12)
    evidence = realtime_orderbook_evidence(
        store,
        factor_ids=[FACTOR],
        exchange=EXCHANGE,
        horizon=HORIZON,
        window_days=12,
    )
    evidence_dir = tmp_path / "evidence"
    fingerprint = emit_realtime_alpha_evidence(
        evidence, evidence_dir=evidence_dir
    )
    envelope = parse_envelope(
        (evidence_dir / "factor_ic.json").read_text(encoding="utf-8")
    )
    assert envelope.envelope_fingerprint == fingerprint
    assert envelope.evidence_name == "factor_ic"
    assert envelope.scope == "system"
    assert envelope.research_only is False
    assert envelope.data["data_scope"] == "realtime_research"


def test_cli_realtime_evidence(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    store = _build_store(tmp_path, n_timestamps=12)
    data_dir = tmp_path / "data"
    evidence_dir = tmp_path / "evidence"
    rc = cli_main(
        [
            "admin",
            "orderbook-evidence",
            "realtime",
            "--store-path",
            str(store.path),
            "--exchange",
            EXCHANGE,
            "--horizon",
            HORIZON,
            "--window-days",
            "12",
            "--factor-ids",
            FACTOR,
            "--evidence-dir",
            str(evidence_dir),
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["no_data"] is False
    assert FACTOR in payload["ic_mean"]
    assert (evidence_dir / "factor_ic.json").exists()
    assert not (Path("data") / "model_governance").exists()
