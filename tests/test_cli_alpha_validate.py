"""EP1 Phase 3 - `sf alpha validate` CLI (I1 / I2 / I3) production wiring tests.

Covers the frozen acceptance criteria:
- parser smoke: `validate` subcommand exists, --hypothesis required;
- factor path: seeded panel -> passed (funding long) / killed (noise);
- signal path: seeded SignalStore -> per-bucket IC -> non-backlog judgment
  (sample_n = bucket count, window_returns_source = signal_bucket_mean_v0.1);
- guardrails: terminal skip / regime!=all skip are explicit, zero writes;
- signal symbol required; unknown hypothesis / bad --source -> exit 1;
- --json output matches ValidationRun.to_dict;
- --dry-run: full chain on throwaway copies, production dbs byte-identical.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.cli import alpha as cli_alpha
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.alpha.hypothesis_registry import (
    AlphaHypothesis,
    HypothesisRegistry,
)
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.persistence.signal_store import SignalStore

SEED = 42
N_TS = 220
N_SYMS = 10
HORIZON = "4h"
EXCHANGE = "binance"
SYMBOL = "BTC/USDT"
RETURN_CYCLE = [0.010, 0.012, -0.003, 0.015, 0.010]


def _make_ts(t: int) -> str:
    base = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=t)
    return base.isoformat()


def _seed_panel(store: FactorPanelStore) -> None:
    """Stationary deterministic panel: funding long -> passed with DERIVED
    window_returns (the factor long-short portfolio, OI-26). Forward returns
    rise with the factor, so the long-short return is positive, except every
    7th ts, where the cross-section reverses (returns fall with the factor):
    those periods give the long-short series real drawdowns, so sharpe /
    max_dd / calmar are computable. (A common dip shifting all symbols cancels
    in a long-short portfolio and no longer creates drawdowns.)"""
    rng = random.Random(SEED)
    symbols = [f"SYM{i}/USDT" for i in range(N_SYMS)]
    for t in range(N_TS):
        ts = _make_ts(t)
        osc = 0.05 * math.sin(t * 0.5)
        fwd: dict[str, float] = {}
        for i, sym in enumerate(symbols):
            factor_val = float(i) + osc
            store.upsert_factors(
                ts=ts, exchange=EXCHANGE, symbol=sym,
                factors={
                    "return_7d": factor_val,
                    "funding_rate": factor_val * 0.5,
                    "volatility_20d": float(i),
                    "noise_factor": rng.gauss(0.0, 1.0),
                },
                tier="fast",
            )
            noise = rng.uniform(-0.3, 0.3) * 0.05
            dip = -0.06 if t % 5 == 2 else 0.0
            slope = -0.005 if t % 7 == 3 else 0.01
            fwd[sym] = factor_val * slope + noise + dip
        for sym, ret in fwd.items():
            store.upsert_forward_returns(
                ts=ts, exchange=EXCHANGE, symbol=sym, returns={HORIZON: ret}
            )


def _seed_signal_store(db_path: Path) -> None:
    """200 daily buckets x (2 or 3) signals = 500 evaluated signals.

    Bucket-mean return_pct follows the ep1 reference 5-day cycle
    ([0.010, 0.012, -0.003, 0.015, 0.010]) so sharpe / max_dd / calmar match
    the known-passing parity profile; per-signal returns are signed so each
    bucket's directional IC is strongly positive and (with jitter) varied,
    keeping ic_ir finite. Deterministic: seed fixed.
    """
    rng = random.Random(SEED)
    base = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
    conn = sqlite3.connect(str(db_path))
    idx = 0
    for d in range(200):
        target = RETURN_CYCLE[d % 5]
        n = 2 if d % 2 == 0 else 3
        for k in range(n):
            jitter = rng.uniform(-0.003, 0.003)
            if n == 2:
                ret = target + (0.02 + jitter) if k == 0 else target - (0.02 + jitter)
                bias = "bullish" if k == 0 else "bearish"
            else:
                if k == 0:
                    bias, ret = "bullish", target + 0.02 + jitter
                elif k == 1:
                    bias, ret = "bearish", target - 0.05 + jitter
                else:
                    bias, ret = "bullish", target + 0.03 + jitter
            created = (base - timedelta(days=199 - d, hours=rng.randint(0, 8))).isoformat()
            conn.execute(
                "INSERT INTO analysis_signals "
                "(trace_id, symbol, regime, bias, confidence, price_at_signal, "
                " created_at, outcome_checked, return_pct) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)",
                (f"sig-{idx:04d}", SYMBOL, "all", bias, 0.7, 100.0, created, float(ret)),
            )
            idx += 1
    conn.commit()
    conn.close()


def _contract_evidence(h: AlphaHypothesis) -> str:
    return json.dumps({
        "contract": {
            "name": h.name,
            "source": h.source,
            "expected_direction": h.expected_direction,
            "effective_regime": h.effective_regime,
            "falsifiable_ic_range": list(h.falsifiable_ic_range),
            "invalidation_condition": h.invalidation_condition,
            "description": h.description,
        }
    })


def _make_hypothesis(
    hypothesis_id: str, *, source: str, direction: str = "long",
    regime: str = "all", status: str = "backlog",
) -> AlphaHypothesis:
    return AlphaHypothesis(
        hypothesis_id=hypothesis_id,
        name=source,
        source=source,
        expected_direction=direction,  # type: ignore[arg-type]
        effective_regime=regime,  # type: ignore[arg-type]
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC inside range for 200+ samples OOS",
        status=status,  # type: ignore[arg-type]
    )


def _seed_ledger(ledger_path: Path) -> None:
    """Register CLI-visible hypotheses with full V1 contract evidence."""
    ledger = LifecycleLedger(ledger_path)
    registry = HypothesisRegistry(hypotheses=[], ledger=ledger)
    for h in (
        _make_hypothesis("F01", source="funding_rate"),
        _make_hypothesis("F02", source="noise_factor"),
        _make_hypothesis("SIG1", source="ob_imbalance"),
        _make_hypothesis("SIGEMPTY", source="ob_imbalance"),
        _make_hypothesis("REG1", source="funding_rate", regime="trending"),
        _make_hypothesis("TERM1", source="funding_rate", status="passed"),
    ):
        registry.register(h, creation_evidence=_contract_evidence(h))
    ledger.close()


@pytest.fixture(scope="module")
def seeded_stores(tmp_path_factory):
    """Shared seeded panel + signal store + ledger (copied into per-test dirs)."""
    tmp = tmp_path_factory.mktemp("p3_stores")
    panel = FactorPanelStore(str(tmp / "factor_panel.db"))
    _seed_panel(panel)
    signal_db = tmp / "sigforge_signals.db"
    SignalStore(signal_db)
    _seed_signal_store(signal_db)
    ledger_path = tmp / "alpha_lifecycle.db"
    _seed_ledger(ledger_path)
    return tmp


def _data_dir(tmp_path: Path, seeded: Path, *, signals: bool = True) -> Path:
    import shutil

    from sigforge.layer7_evolution.ledger import EvaluationLedger

    out = tmp_path / "dd"
    out.mkdir()
    for name in ("factor_panel.db", "alpha_lifecycle.db"):
        shutil.copy2(seeded / name, out / name)
    # pre-create the evaluation ledger so byte-identity covers "no evidence writes"
    EvaluationLedger(out / "sigforge_evaluation.db")
    if signals:
        shutil.copy2(seeded / "sigforge_signals.db", out / "sigforge_signals.db")
    else:
        SignalStore(out / "sigforge_signals.db")
    return out


def _ns(data_dir, **kwargs) -> argparse.Namespace:
    base = {
        "hypothesis": "F01", "source": "", "symbol": "",
        "data_dir": str(data_dir), "factor_db": None, "signal_db": None,
        "dry_run": False, "json": False,
    }
    base.update(kwargs)
    return argparse.Namespace(**base)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _db_files(data_dir: Path) -> list[Path]:
    return [data_dir / n for n in (
        "alpha_lifecycle.db", "sigforge_evaluation.db",
        "factor_panel.db", "sigforge_signals.db",
    ) if (data_dir / n).exists()]


# ---------------------------------------------------------------------------
# parser smoke
# ---------------------------------------------------------------------------

def test_validate_subcommand_registered():
    import argparse as ap
    parser = ap.ArgumentParser(prog="sf")
    cli_alpha.register_parsers(parser.add_subparsers())
    ns = parser.parse_args(["alpha", "validate", "--hypothesis", "H01"])
    assert ns.alpha_command == "validate"
    assert ns.hypothesis == "H01"
    assert ns.dry_run is False


# ---------------------------------------------------------------------------
# factor path
# ---------------------------------------------------------------------------

def test_factor_funding_passed(tmp_path, seeded_stores, capsys):
    data_dir = _data_dir(tmp_path, seeded_stores)
    rc = cli_alpha.cmd_alpha_validate(_ns(data_dir, hypothesis="F01"))
    assert rc == 0
    out = capsys.readouterr().out
    assert "gate=passed" in out
    assert "judgment=validated" in out


def test_factor_noise_killed(tmp_path, seeded_stores, capsys):
    data_dir = _data_dir(tmp_path, seeded_stores)
    rc = cli_alpha.cmd_alpha_validate(_ns(data_dir, hypothesis="F02"))
    assert rc == 0
    out = capsys.readouterr().out
    assert "gate=killed" in out
    assert "judgment=falsified" in out


def test_factor_unknown_hypothesis(tmp_path, seeded_stores, capsys):
    data_dir = _data_dir(tmp_path, seeded_stores)
    rc = cli_alpha.cmd_alpha_validate(_ns(data_dir, hypothesis="NOPE"))
    assert rc == 1
    assert "not registered" in capsys.readouterr().out


def test_invalid_source_raises_exit1(tmp_path, seeded_stores, capsys):
    data_dir = _data_dir(tmp_path, seeded_stores)
    rc = cli_alpha.cmd_alpha_validate(_ns(data_dir, source="bogus"))
    assert rc == 1
    assert "--source must be" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# signal path
# ---------------------------------------------------------------------------

def test_signal_passed(tmp_path, seeded_stores, capsys):
    data_dir = _data_dir(tmp_path, seeded_stores)
    rc = cli_alpha.cmd_alpha_validate(
        _ns(data_dir, hypothesis="SIG1", source="signal:ob_imbalance", symbol=SYMBOL)
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "gate=passed" in out
    assert "sample_n=200" in out
    assert "wr_source=signal_bucket_mean_v0.1" in out
    assert "status_after=passed" in out


def test_signal_symbol_required(tmp_path, seeded_stores, capsys):
    data_dir = _data_dir(tmp_path, seeded_stores)
    rc = cli_alpha.cmd_alpha_validate(
        _ns(data_dir, hypothesis="SIG1", source="signal:ob_imbalance")
    )
    assert rc == 1
    assert "--symbol is required" in capsys.readouterr().out


def test_signal_empty_store_skipped_zero_write(tmp_path, seeded_stores, capsys):
    data_dir = _data_dir(tmp_path, seeded_stores, signals=False)
    before = {p: _sha256(p) for p in _db_files(data_dir)}
    rc = cli_alpha.cmd_alpha_validate(
        _ns(data_dir, hypothesis="SIGEMPTY", source="signal:ob_imbalance", symbol=SYMBOL)
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "skipped" in out and "no_ic_points" in out
    after = {p: _sha256(p) for p in _db_files(data_dir)}
    assert before == after


# ---------------------------------------------------------------------------
# guardrails
# ---------------------------------------------------------------------------

def test_terminal_skipped_zero_write(tmp_path, seeded_stores, capsys):
    data_dir = _data_dir(tmp_path, seeded_stores)
    before = {p: _sha256(p) for p in _db_files(data_dir)}
    rc = cli_alpha.cmd_alpha_validate(_ns(data_dir, hypothesis="TERM1"))
    assert rc == 0
    assert "already_terminal" in capsys.readouterr().out
    after = {p: _sha256(p) for p in _db_files(data_dir)}
    assert before == after


def test_regime_enters_auto_validation(tmp_path, seeded_stores, capsys):
    data_dir = _data_dir(tmp_path, seeded_stores)
    rc = cli_alpha.cmd_alpha_validate(_ns(data_dir, hypothesis="REG1"))
    assert rc == 0
    out = capsys.readouterr().out
    # ADR-0509 AD-8: regime-specific hypotheses are validated (not skipped)
    assert "regime_slicing_not_supported_phase1" not in out
    assert "gate=" in out


# ---------------------------------------------------------------------------
# json output
# ---------------------------------------------------------------------------

def test_json_output_matches_run(tmp_path, seeded_stores, capsys):
    data_dir = _data_dir(tmp_path, seeded_stores)
    rc = cli_alpha.cmd_alpha_validate(
        _ns(data_dir, hypothesis="F01", json=True)
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["hypothesis_id"] == "F01"
    assert payload["gate_status"] == "passed"
    assert payload["judgment"] == "validated"
    assert payload["window_returns_source"] == "factor_long_short_q30_v1"
    for key in ("measured", "ic_mean", "normalized_ic_mean", "sample_n", "status_after",
                "reason_primary", "skipped_reason"):
        assert key in payload


# ---------------------------------------------------------------------------
# dry-run zero writes vs real run writes
# ---------------------------------------------------------------------------

def test_dry_run_zero_production_writes(tmp_path, seeded_stores):
    data_dir = _data_dir(tmp_path, seeded_stores)
    before = {p: _sha256(p) for p in _db_files(data_dir)}
    rc = cli_alpha.cmd_alpha_validate(
        _ns(data_dir, hypothesis="F01", dry_run=True)
    )
    assert rc == 0
    after = {p: _sha256(p) for p in _db_files(data_dir)}
    assert before == after


def test_real_run_writes_evidence_and_state(tmp_path, seeded_stores):
    data_dir = _data_dir(tmp_path, seeded_stores)
    before = {p: _sha256(p) for p in _db_files(data_dir)}
    rc = cli_alpha.cmd_alpha_validate(_ns(data_dir, hypothesis="F01"))
    assert rc == 0
    after = {p: _sha256(p) for p in _db_files(data_dir)}
    assert after != before
    # evidence recorded in the evaluation ledger
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    assert ledger.count(kind="alpha_validation") >= 1
