"""OI-11 step 4 panels and the hypothesis-family evaluator."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.layer2_factor.derivative_panels import derivative_factors_at, flow_factor
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.research.h_newinfo import FREEZE_AT, UNITS, build_periods, evaluate, post_freeze
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade

TS = datetime(2026, 11, 1, 8, 0, tzinfo=timezone.utc)
T = int(TS.timestamp() * 1000)


def test_derivative_factors_use_only_data_before_ts() -> None:
    taker = [(T - k * 300_000, {"buyVol": "2", "sellVol": "1"}) for k in range(48, 0, -1)]
    taker.append((T, {"buyVol": "1000", "sellVol": "1"}))  # at ts: must be ignored
    oi = [(T - 4 * 3_600_000 - 300_000, {"sumOpenInterest": "100"}), (T - 300_000, {"sumOpenInterest": "110"}),
          (T + 300_000, {"sumOpenInterest": "999"})]
    funding = [(T - 8 * 3_600_000, 0.0001), (T + 1, 0.05)]
    f = derivative_factors_at(TS.isoformat(), taker=taker, oi=oi, funding=funding, ret_4h=-0.01)
    assert math.isclose(f["taker_4h"], math.log(2.0))
    assert math.isclose(f["oiconf_4h"], -0.1)  # OI +10% on a falling 4h -> negative confirmation
    assert f["funding"] == 0.0001
    # too few taker points, stale OI, old funding -> no values
    assert derivative_factors_at(TS.isoformat(), taker=taker[:10], oi=oi[:1], funding=[(T - 20 * 3_600_000, 0.1)],
                                 ret_4h=0.01) == {}


def test_flow_factor_requires_coverage() -> None:
    full = [(2.0, 1.0, s) for s in range(3600)]
    assert math.isclose(flow_factor(full), 1 / 3)
    assert flow_factor(full[:2000]) is None


def test_family_evaluator_counts_post_freeze_only(tmp_path: Path) -> None:
    store = FactorPanelStore(tmp_path / "p.db")
    stamps = [(FREEZE_AT + timedelta(hours=4 * i - 8)).isoformat() for i in range(5)]
    for ts in stamps:
        for k in range(10):
            store.upsert_factors(ts=ts, exchange="binance", symbol=f"S{k}", factors={"funding": k / 1e4}, tier="t")
            store.upsert_forward_returns(ts=ts, exchange="binance", symbol=f"S{k}", returns={"4h": -k / 1e3})
    unit = UNITS["H-FUND-4H"]
    after = post_freeze(stamps)
    assert len(after) == 3
    periods = build_periods(unit, store, exchange="binance", timestamps=after)
    # contrarian: long the lowest funding (best forward returns) -> positive gross
    assert len(periods) == 3 and all(p.gross_bps > 0 for p in periods)
    assert evaluate(unit, periods)["verdict"] == "EVIDENCE MISSING"

    def p(i: int, net: float) -> PanelTrade:
        return PanelTrade(symbol="portfolio", timestamp=i * 14400, direction=1, regime="all",
                          gross_bps=net + 34, net_bps=net, mae_bps=None)

    assert evaluate(unit, [p(i, 40.0 + i % 3) for i in range(360)])["verdict"] == "PASS"
    assert evaluate(unit, [p(i, (-1) ** i * 30.0) for i in range(360)])["verdict"] == "FAIL"


def test_frozen_files_match_the_preregistration_lock() -> None:
    import hashlib
    import json

    root = Path(__file__).resolve().parents[1]
    lock = json.loads((root / "docs/audits/2026-10-26-h-newinfo-family-preregistration-lock.json").read_text(
        encoding="utf-8"))
    for rel, digest in lock["files"].items():
        data = (root / rel).read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha256(data).hexdigest() == digest, f"{rel} changed after the H-NEWINFO freeze"
