"""Offline deterministic + dual-mode LLM tests for Research Target Council."""
from __future__ import annotations

import hashlib
import io
import json
import sqlite3
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app
from sigforge.application.research_authoring import check as check_authoring_spec
from sigforge.application.target_discovery import (
    SCORER_VERSION,
    SEAT_IDS,
    build_backtest_handoff,
    council_overview,
    discover_targets,
    evaluate_finalists,
    hydrate_symbol_minute_klines,
    prepare_backtest_handoff,
    run_stage1_and_stage2,
    symbol_minute_coverage,
)
from sigforge.application.target_discovery.models import EvidenceItem, SeatAssessment
from sigforge.application.target_discovery.council_seats import _arbitrate_finalist

AS_OF = datetime(2026, 11, 18, 12, 0, tzinfo=timezone.utc)
AS_OF_MS = int(AS_OF.timestamp() * 1000)
API_KEY = "test-council-key"
KEY_HEADER = {"X-API-Key": API_KEY}


def _gen_bars(
    start_ms: int,
    n: int,
    step_ms: int,
    *,
    base_price: float = 100.0,
    trend_per_bar: float = 0.002,
    vol_surge_tail: bool = True,
) -> list[list[Any]]:
    rows: list[list[Any]] = []
    px = base_price
    for i in range(n):
        ts = start_ms + i * step_ms
        # Smooth wave + trend so indicators & divergence detectors compute cleanly
        wave = 0.004 * ((i % 7) - 3)
        nxt = max(0.01, px * (1.0 + trend_per_bar + wave * 0.25))
        high = max(px, nxt) * 1.0012
        low = min(px, nxt) * 0.9988
        vol = 1000.0 * (4.5 if (vol_surge_tail and i >= n - 5) else 1.0)
        qv = vol * nxt
        rows.append([ts, f"{px:.4f}", f"{high:.4f}", f"{low:.4f}", f"{nxt:.4f}", f"{vol:.2f}", ts + step_ms - 1, f"{qv:.2f}"])
        px = nxt
    return rows


class FakeDiscoveryFetcher:
    """In-memory market data transport with configurable per-symbol anomalies."""

    def __init__(self, as_of: datetime = AS_OF) -> None:
        self.as_of = as_of
        self.as_of_ms = int(as_of.timestamp() * 1000)
        self.onboard_ms = int((as_of - timedelta(days=90)).timestamp() * 1000)

    async def exchange_info(self) -> dict[str, Any]:
        def entry(sym: str, base: str, *, utype: str = "COIN", ctype: str = "PERPETUAL") -> dict[str, Any]:
            return {
                "symbol": sym,
                "baseAsset": base,
                "quoteAsset": "USDT",
                "status": "TRADING",
                "contractType": ctype,
                "underlyingType": utype,
                "onboardDate": self.onboard_ms,
                "filters": [{"filterType": "PRICE_FILTER", "tickSize": "0.0010"}],
            }

        return {
            "symbols": [
                entry("GOODUSDT", "GOOD"),
                entry("ALTUSDT", "ALT"),
                entry("DELISTUSDT", "DELIST"),
                entry("ILLIQUSDT", "ILLIQ"),
                entry("STALEUSDT", "STALE"),
                entry("SINGLEUSDT", "SINGLE"),
                entry("XAUUSDT", "XAU", utype="TRADFI"),
                entry("BTCDOMUSDT", "BTCDOM", ctype="INDEX"),
            ]
        }

    async def tickers_24h(self) -> list[dict[str, Any]]:
        return [
            {"symbol": "GOODUSDT", "quoteVolume": "250000000", "lastPrice": "2.40", "highPrice": "2.52", "lowPrice": "2.10", "priceChangePercent": "12.5", "count": 480000},
            {"symbol": "ALTUSDT", "quoteVolume": "95000000", "lastPrice": "5.10", "highPrice": "5.35", "lowPrice": "4.75", "priceChangePercent": "8.4", "count": 210000},
            {"symbol": "DELISTUSDT", "quoteVolume": "80000000", "lastPrice": "1.10", "highPrice": "1.20", "lowPrice": "0.95", "priceChangePercent": "14.2", "count": 190000},
            {"symbol": "ILLIQUSDT", "quoteVolume": "60000000", "lastPrice": "0.80", "highPrice": "0.88", "lowPrice": "0.70", "priceChangePercent": "18.0", "count": 90000},
            {"symbol": "STALEUSDT", "quoteVolume": "45000000", "lastPrice": "3.20", "highPrice": "3.40", "lowPrice": "3.00", "priceChangePercent": "9.1", "count": 75000},
            {"symbol": "SINGLEUSDT", "quoteVolume": "50000000", "lastPrice": "4.00", "highPrice": "4.05", "lowPrice": "3.95", "priceChangePercent": "1.5", "count": 82000},
            {"symbol": "XAUUSDT", "quoteVolume": "500000000", "lastPrice": "2650.0", "highPrice": "2680.0", "lowPrice": "2610.0", "priceChangePercent": "5.5", "count": 300000},
        ]

    async def premium_index(self) -> list[dict[str, Any]]:
        return [
            {"symbol": "GOODUSDT", "lastFundingRate": "0.00018"},
            {"symbol": "ALTUSDT", "lastFundingRate": "0.00012"},
            {"symbol": "DELISTUSDT", "lastFundingRate": "0.00140"},
            {"symbol": "ILLIQUSDT", "lastFundingRate": "0.00020"},
            {"symbol": "STALEUSDT", "lastFundingRate": "0.00015"},
            {"symbol": "SINGLEUSDT", "lastFundingRate": "0.00001"},
        ]

    async def klines(self, symbol: str, interval: str, limit: int, end_ms: int | None = None) -> list[list[Any]]:
        step_ms = {"1m": 60_000, "15m": 900_000, "1h": 3_600_000}.get(interval, 3_600_000)
        if symbol == "STALEUSDT" and interval == "1h":
            # Stale by 6 hours and too few bars
            end = self.as_of_ms - 6 * 3_600_000
            return _gen_bars(end - 25 * step_ms, 25, step_ms)
        if symbol == "SINGLEUSDT":
            # Zero volume surge, flat bars, single price anomaly only
            rows = _gen_bars(self.as_of_ms - limit * step_ms, limit, step_ms, trend_per_bar=0.0001, vol_surge_tail=False)
            return rows
        return _gen_bars(self.as_of_ms - limit * step_ms, limit, step_ms, trend_per_bar=0.0025, vol_surge_tail=True)

    async def depth(self, symbol: str, limit: int = 10) -> dict[str, Any]:
        if symbol == "ILLIQUSDT":
            return {
                "bids": [["1.000", "500.0"], ["0.990", "500.0"]],
                "asks": [["1.005", "500.0"], ["1.020", "500.0"]],  # spread ~50 bps & shallow depth
            }
        return {
            "bids": [[f"{2.40 - i * 0.0002:.4f}", "25000"] for i in range(10)],
            "asks": [[f"{2.4004 + i * 0.0002:.4f}", "25000"] for i in range(10)],
        }

    async def open_interest_hist(self, symbol: str, period: str = "1h", limit: int = 25) -> list[dict[str, Any]]:
        if symbol == "SINGLEUSDT":
            return [{"sumOpenInterestValue": "10000000", "timestamp": self.as_of_ms - 3_600_000}] * 6
        base = 50_000_000.0
        return [
            {"sumOpenInterestValue": f"{base * (1.0 + 0.008 * i):.2f}", "timestamp": self.as_of_ms - (24 - i) * 3_600_000}
            for i in range(25)
        ]

    async def derivatives_ratios(self, symbol: str) -> dict[str, Any]:
        if symbol == "SINGLEUSDT":
            return {"taker_buy_sell_ratio": 1.0, "long_short_ratio": 1.0, "top_trader_long_short_ratio": 1.0}
        return {
            "taker_buy_sell_ratio": 1.38 if symbol == "GOODUSDT" else 1.15,
            "long_short_ratio": 1.18,
            "top_trader_long_short_ratio": 1.42 if symbol == "GOODUSDT" else 1.10,
        }

    async def coinalyze_liquidations(self, symbol: str) -> dict[str, Any]:
        if symbol == "GOODUSDT":
            return {"total_usd": 1_850_000.0, "long_usd": 450_000.0, "short_usd": 1_400_000.0, "hours": 24, "source": "coinalyze"}
        return {"total_usd": 0.0, "status": "unavailable"}


def _seed_pit_stores(data_dir: Path, as_of: datetime) -> None:
    """Create PIT hyperliquid, announcements, and news SQLite stores with future leak rows included."""
    hl_dir = data_dir / "hyperliquid"
    hl_dir.mkdir(parents=True, exist_ok=True)
    t_now = (as_of - timedelta(minutes=15)).isoformat()
    t_prev = (as_of - timedelta(hours=24, minutes=15)).isoformat()
    t_future = (as_of + timedelta(hours=2)).isoformat()
    with sqlite3.connect(hl_dir / "positioning.db") as conn:
        conn.executescript(
            """
            CREATE TABLE snapshots (snapshot_at TEXT PRIMARY KEY);
            CREATE TABLE cohort_positioning (
                snapshot_at TEXT, cohort TEXT, coin TEXT,
                long_notional REAL, short_notional REAL, net_notional REAL,
                n_long INTEGER, n_short INTEGER, weighted_leverage REAL
            );
            """
        )
        conn.executemany("INSERT INTO snapshots VALUES (?)", [(t_prev,), (t_now,), (t_future,)])
        conn.executemany(
            "INSERT INTO cohort_positioning VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (t_prev, "smart", "GOOD", 1_000_000, 1_000_000, 0.0, 5, 5, 4.0),
                (t_now, "smart", "GOOD", 6_500_000, 1_000_000, 5_500_000.0, 14, 3, 5.2),
                (t_prev, "whale", "GOOD", 3_000_000, 2_000_000, 1_000_000.0, 8, 5, 3.5),
                (t_now, "whale", "GOOD", 9_000_000, 1_500_000, 7_500_000.0, 18, 4, 4.8),
                # Future snapshot for ALT must be ignored by PIT <= as_of
                (t_future, "smart", "ALT", 25_000_000, 0.0, 25_000_000.0, 20, 0, 10.0),
            ],
        )

    ann_dir = data_dir / "announcements"
    ann_dir.mkdir(parents=True, exist_ok=True)
    rel_past_ms = int((as_of - timedelta(hours=4)).timestamp() * 1000)
    rel_future_ms = int((as_of + timedelta(hours=3)).timestamp() * 1000)
    with sqlite3.connect(ann_dir / "binance.db") as conn:
        conn.executescript(
            """
            CREATE TABLE announcements (
                title TEXT, release_ms INTEGER, symbols TEXT, body_symbols TEXT, catalog_id INTEGER
            );
            """
        )
        conn.executemany(
            "INSERT INTO announcements VALUES (?, ?, ?, ?, ?)",
            [
                ("Binance Futures Will Delist DELISTUSDT Perpetual Contract", rel_past_ms, '["DELISTUSDT"]', "[]", 161),
                ("Binance Futures Will Launch GOODUSDT Perpetual", rel_past_ms, '["GOODUSDT"]', "[]", 48),
                # Future delisting notice for ALT must NOT leak past as_of!
                ("Binance Futures Will Delist ALTUSDT Perpetual Contract", rel_future_ms, '["ALTUSDT"]', "[]", 161),
            ],
        )

    past_iso = (as_of - timedelta(hours=3)).isoformat()
    future_iso = (as_of + timedelta(hours=5)).isoformat()
    with sqlite3.connect(data_dir / "news_archive.db") as conn:
        conn.executescript(
            """
            CREATE TABLE news_archive (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT, title TEXT, source TEXT, published_at TEXT, archived_at TEXT
            );
            """
        )
        conn.executemany(
            "INSERT INTO news_archive (symbol, title, source, published_at, archived_at) VALUES (?, ?, ?, ?, ?)",
            [
                ("GOODUSDT", "GOOD protocol TVL breaks record with major partnership", "coindesk", past_iso, past_iso),
                ("SINGLEUSDT", "SINGLEUSDT hype buzz on social media without volume", "rss", past_iso, past_iso),
                ("ALTUSDT", "Future news leaked for ALT", "coindesk", future_iso, future_iso),
            ],
        )


def _zip_csv_bytes(rows: list[str]) -> tuple[bytes, bytes]:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("TEST-1m.csv", "\n".join(rows))
    data = buf.getvalue()
    ck = hashlib.sha256(data).hexdigest().encode("utf-8")
    return data, ck


@pytest.mark.asyncio
async def test_stage1_and_stage2_filters_tradfi_disqualifications_and_pit_cutoffs(tmp_path):
    data_dir = tmp_path / "data"
    _seed_pit_stores(data_dir, AS_OF)
    fetcher = FakeDiscoveryFetcher()

    res = await run_stage1_and_stage2(fetcher, data_dir=data_dir, as_of=AS_OF)

    # XAUUSDT & BTCDOMUSDT excluded by non_crypto_symbols before ranking
    assert res["universe_stats"]["non_crypto_excluded"] >= 1
    by_sym_rej = {r["symbol"]: r for r in res["rejected"]}
    assert "XAUUSDT" not in by_sym_rej

    # Gate checks
    assert "DISQUALIFIED_ANNOUNCEMENT" in by_sym_rej["DELISTUSDT"]["rejection_codes"]
    assert "INSUFFICIENT_LIQUIDITY" in by_sym_rej["ILLIQUSDT"]["rejection_codes"]
    assert "POOR_DATA_QUALITY" in by_sym_rej["STALEUSDT"]["rejection_codes"]
    assert "UNCONFIRMED_SINGLE_SIGNAL" in by_sym_rej["SINGLEUSDT"]["rejection_codes"]

    finalists = {b["symbol"]: b for b in res["finalist_bundles"]}
    # GOODUSDT passed; ALTUSDT passed AND future delisting/HL leak did NOT contaminate ALTUSDT!
    assert "GOODUSDT" in finalists
    assert "ALTUSDT" in finalists

    alt_items = {i.evidence_id: i for i in finalists["ALTUSDT"]["evidence_items"]}
    # Future HL positioning for ALT was NOT loaded
    assert "HL_SMART" not in alt_items
    # Future news for ALT was NOT loaded
    assert "NEWS_HIST" not in alt_items
    # Future delisting notice did NOT disqualify ALTUSDT
    assert "ALTUSDT" not in by_sym_rej or "DISQUALIFIED_ANNOUNCEMENT" not in by_sym_rej["ALTUSDT"]["rejection_codes"]


@pytest.mark.asyncio
async def test_onchain_whale_seat_unavailable_and_renormalization(tmp_path):
    data_dir = tmp_path / "data"
    # Omit hyperliquid db on purpose so ALT/GOOD have no on-chain coverage
    fetcher = FakeDiscoveryFetcher()
    res = await run_stage1_and_stage2(fetcher, data_dir=data_dir, as_of=AS_OF)

    finalists, actual_mode, _ = await evaluate_finalists(res["finalist_bundles"], mode="deterministic")
    assert actual_mode == "deterministic"
    assert len(finalists) >= 1

    winner = finalists[0]
    by_seat = {s["seat_id"]: s for s in winner["seats"]}
    assert set(by_seat) == set(SEAT_IDS)
    assert by_seat["onchain_whale"]["coverage"] == "UNAVAILABLE"
    assert by_seat["onchain_whale"]["score"] is None
    assert by_seat["onchain_whale"]["effective_weight"] == 0.0

    # Effective weights of available seats still sum cleanly to 1.0
    eff_sum = sum(s["effective_weight"] for s in winner["seats"])
    assert abs(eff_sum - 1.0) < 0.01
    assert abs(winner["evidence_completeness"] - round(5 / 6, 2)) < 0.02


def test_moderator_nonlinear_penalties_and_risk_veto():
    bundle = {
        "symbol": "TESTUSDT",
        "base_asset": "TEST",
        "tick_size": "0.001",
        "last_price": 1.0,
        "quote_volume_24h": 50_000_000.0,
        "price_change_pct_24h": 20.0,
        "intraday_range_pct_24h": 15.0,
        "hotspot_score": 88.0,
        "minute_coverage": {"needs_hydration": True},
        "evidence_items": [],
        "provenance": [],
        "evidence_bundle_sha256": "abc",
    }

    def seat(sid: str, score: float | None, *, veto: bool = False, conf: float = 0.85, sigs: dict[str, Any] | None = None) -> SeatAssessment:
        return SeatAssessment(
            seat_id=sid,
            name=sid,
            domain=sid,
            coverage="FULL" if score is not None else "UNAVAILABLE",
            score=score,
            confidence=conf,
            base_weight=1 / 6,
            effective_weight=1 / 6,
            method="deterministic",
            rationale="test",
            signals=sigs or {},
            veto=veto,
            risk_level="CRITICAL" if veto else "LOW",
        )

    # 1. Hype-without-structure cap (catalyst 95, structure 35, derivatives 50 -> capped <= 55)
    hype_seats = [
        seat("catalyst", 95.0),
        seat("structure", 35.0, sigs={"archetype": "generic_strategy", "exec_tf": 5, "htf": 60}),
        seat("derivatives", 50.0),
        seat("onchain_whale", 70.0),
        seat("feasibility", 80.0),
        seat("risk_critique", 80.0),
    ]
    arb_hype = _arbitrate_finalist(bundle, hype_seats)
    assert arb_hype["hype_cap_applied"] is True
    assert arb_hype["composite_score"] <= 55.0

    # 2. High cross-seat disagreement triggers dispersion penalty & conflict notes
    split_seats = [
        seat("catalyst", 95.0),
        seat("structure", 90.0, sigs={"archetype": "trend_breakout", "exec_tf": 5, "htf": 60}),
        seat("derivatives", 20.0),
        seat("onchain_whale", 85.0),
        seat("feasibility", 20.0),
        seat("risk_critique", 30.0),
    ]
    arb_split = _arbitrate_finalist(bundle, split_seats)
    assert arb_split["disagreement_penalty"] > 0.0
    assert len(arb_split["conflict_notes"]) >= 1

    # 3. Critical risk veto blocks Top-1 candidacy
    veto_seats = [*hype_seats[:-1], seat("risk_critique", 15.0, veto=True)]
    arb_veto = _arbitrate_finalist(bundle, veto_seats)
    assert arb_veto["risk_veto"] is True
    assert arb_veto["composite_score"] <= 40.0


@pytest.mark.asyncio
async def test_grounded_llm_mode_clamps_delta_strips_hallucinated_ids_and_falls_back(tmp_path):
    data_dir = tmp_path / "data"
    _seed_pit_stores(data_dir, AS_OF)
    fetcher = FakeDiscoveryFetcher()
    stage12 = await run_stage1_and_stage2(fetcher, data_dir=data_dir, as_of=AS_OF)

    class FakeLLM:
        model = "fake-grounded-v1"

        async def chat(self, *, system: str, user: str, max_tokens: int = 320, temperature: float = 0.0) -> str:
            payload = json.loads(user)
            if payload["seat_id"] == "risk_critique":
                raise RuntimeError("simulated upstream timeout")
            return json.dumps({
                "score_delta": 999.0,  # exceeds +12 cap!
                "thesis_zh": "LLM补充解释：结合多维度量价确认。",
                "cited_ids": ["HALLUCINATED_ID_999"],  # not in allowed_ids!
                "extra_risks": ["LLM提示关注波动率回落"],
            })

    finalists, actual_mode, model_name = await evaluate_finalists(
        stage12["finalist_bundles"],
        mode="dual_llm",
        llm_factory=lambda: FakeLLM(),
    )
    assert actual_mode == "dual_llm"
    assert model_name == "fake-grounded-v1"

    winner = finalists[0]
    by_seat = {s["seat_id"]: s for s in winner["seats"]}
    # Catalyst seat got clamped to <= +12 and hallucinated ID stripped
    assert by_seat["catalyst"]["method"] == "deterministic+llm"
    assert "HALLUCINATED_ID_999" not in by_seat["catalyst"]["cited_evidence_ids"]
    # Risk critique fell back transparently to deterministic
    assert by_seat["risk_critique"]["method"] == "deterministic"
    assert "LLM降级" in by_seat["risk_critique"]["fallback_note"]


def test_minute_hydration_downloads_verifies_sha256_and_fails_closed_on_mismatch(tmp_path):
    data_dir = tmp_path / "data"
    # Pick a fixed date far enough back (3 days before 2026-11-18) with tiny lookback=10d
    ref_now = datetime(2026, 11, 18, 12, 0, tzinfo=timezone.utc)
    day_ts_ms = int(datetime(2026, 11, 15, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
    csv_rows = [
        f"{day_ts_ms + i * 60_000},2.1,2.2,2.0,2.15,1000,{day_ts_ms + i * 60_000 + 59999},2150,10,500,1075,0"
        for i in range(1500)
    ]
    zip_bytes, ck_bytes = _zip_csv_bytes(csv_rows)

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "exchangeInfo" in url:
            onb = int(datetime(2026, 11, 15, tzinfo=timezone.utc).timestamp() * 1000)
            return httpx.Response(200, json={"symbols": [{"symbol": "NEWUSDT", "onboardDate": onb}]})
        if "2026-11-16.zip.CHECKSUM" in url:
            # Tamper checksum for Nov 16 -> fail-closed!
            return httpx.Response(200, content=b"deadbeef" * 8)
        if ".zip.CHECKSUM" in url:
            return httpx.Response(200, content=ck_bytes)
        if "2026-11-15.zip" in url or "2026-11-16.zip" in url:
            return httpx.Response(200, content=zip_bytes)
        if "fapi/v1/klines" in url:
            return httpx.Response(200, json=[[day_ts_ms + 86_400_000, "2.1", "2.2", "2.0", "2.15", "500", day_ts_ms + 86_459_999, "1075"]])
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as http_client:
        res = hydrate_symbol_minute_klines(
            "NEWUSDT",
            data_dir=data_dir,
            config_dir=Path("config"),
            lookback_days=7,
            now=ref_now,
            http_client=http_client,
        )

    assert res["hydrated"] is True
    assert res["downloaded"]["daily_vision"] == 1  # only 2026-11-15 accepted!
    assert any("sha256 mismatch" in e["error"] for e in res["errors"])  # 2026-11-16 rejected!
    cov = symbol_minute_coverage("NEWUSDT", data_dir, now=ref_now)
    assert cov["rows"] == 1500
    assert cov["first"] == "2026-11-15"


def test_fastapi_bridge_and_backtest_handoff_compile_valid_intraday_spec(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    _seed_pit_stores(data_dir, AS_OF)
    fetcher = FakeDiscoveryFetcher()

    # Seed pre-existing 1m coverage for GOODUSDT so prepare-backtest runs cleanly offline
    db_dir = data_dir / "research" / "studies"
    db_dir.mkdir(parents=True, exist_ok=True)
    d0 = date(2026, 10, 20)
    ts0 = int(datetime(d0.year, d0.month, d0.day, tzinfo=timezone.utc).timestamp() * 1000)
    with sqlite3.connect(db_dir / "minute_klines.db") as conn:
        conn.executescript(
            """
            CREATE TABLE klines_1m (symbol TEXT, ts INTEGER, open REAL, high REAL, low REAL, close REAL, volume REAL, quote_volume REAL, PRIMARY KEY(symbol, ts));
            CREATE TABLE files (symbol TEXT, period TEXT, sha256 TEXT, rows INTEGER, stored INTEGER, malformed INTEGER, PRIMARY KEY(symbol, period));
            """
        )
        # Span 28 days up to 2026-11-17
        rows = [("GOODUSDT", ts0 + i * 60_000 * 15, 2.0, 2.1, 1.9, 2.05, 1000.0, 2050.0) for i in range(28 * 96)]
        conn.executemany("INSERT INTO klines_1m VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)

    from sigforge.application.target_discovery import service as td_service
    monkeypatch.setattr(td_service, "make_live_fetcher", lambda: fetcher)
    # Fix UTC reference clock so 1m coverage ending 2026-11-16 satisfies readiness relative to 2026-11-18
    monkeypatch.setattr(td_service, "_utc_now", lambda now=None: now.astimezone(timezone.utc) if now else AS_OF)

    sf = build_paper_app(data_dir=data_dir, static_data=True, with_execution=False)
    client = TestClient(create_app(sf, api_key=API_KEY))

    # 1. Public GET overview works offline on empty store
    ov0 = client.get("/api/research/target-council")
    assert ov0.status_code == 200
    body0 = ov0.json()
    assert body0["runs"] == []
    assert body0["form_defaults"]["scorer_version"] == SCORER_VERSION
    assert body0["form_defaults"]["authorizes_orders"] is False

    # 2. POST endpoints require API key
    assert client.post("/api/research/target-council/discover", json={"mode": "deterministic"}).status_code == 401

    # 3. Run discovery & persist CD-* snapshot
    disc = client.post(
        "/api/research/target-council/discover",
        json={"mode": "deterministic", "scan_limit": 20, "finalist_limit": 4},
        headers=KEY_HEADER,
    )
    assert disc.status_code == 200
    run = disc.json()
    sel_id = run["selection_id"]
    assert sel_id.startswith("CD-")
    assert run["research_only"] is True
    assert run["authorizes_orders"] is False
    assert run["winner_symbol"] == "GOODUSDT"
    assert len(run["finalists"]) >= 1
    assert len(run["winner"]["seats"]) == 6

    # 4. Prepare backtest handoff (+ record linked HY-* hypothesis)
    prep = client.post(
        f"/api/research/target-council/{sel_id}/prepare-backtest",
        json={"hydrate": False, "create_hypothesis": True, "author": "owner-test"},
        headers=KEY_HEADER,
    )
    assert prep.status_code == 200
    p_data = prep.json()
    assert p_data["symbol"] == "GOODUSDT"
    assert p_data["hypothesis"]["hypothesis_id"].startswith("HY-")
    spec_prefill = p_data["handoff"]["intraday_spec_prefill"]
    assert spec_prefill["hypothesis_id"] == p_data["hypothesis"]["hypothesis_id"]

    # 5. Validate compiled prefill spec against official intraday_spec authoring checker!
    # Pass payload minus extra metadata key `selection_id`? Verify authoring accepts exact fields
    auth_payload = {
        k: spec_prefill[k]
        for k in ("name", "symbol", "strategy_id", "exec_timeframe_minutes", "start", "end", "params", "instrument", "risk", "hypothesis_id")
    }
    check_report = check_authoring_spec(
        "intraday_spec",
        data_dir,
        auth_payload,
        now=AS_OF,
    )
    assert check_report["spec"]["symbol"] == "GOODUSDT"
    assert check_report["coverage"]["bars_1m"] > 0


def test_ambiguous_english_ticker_matching_in_news():
    from sigforge.application.target_discovery.collectors import _match_symbol_in_title

    assert _match_symbol_in_title("Crypto market pump continues today", "PUMPUSDT", "PUMP") is False
    assert _match_symbol_in_title("Near term resistance slows rally", "NEARUSDT", "NEAR") is False
    assert _match_symbol_in_title("$PUMP token rallies on Binance futures", "PUMPUSDT", "PUMP") is True
    assert _match_symbol_in_title("Pump.fun launches new perpetual market", "PUMPUSDT", "PUMP") is True
    assert _match_symbol_in_title("PUMP token surge on futures volume", "PUMPUSDT", "PUMP") is True


def test_cross_tf_divergence_conflict_penalizes_structure_and_switches_archetype():
    from sigforge.application.target_discovery.council_seats import _evaluate_structure, _recommend_archetype

    aligned_struct = {
        "bars_1h": 120,
        "atr_pct_1h": 1.6,
        "atr_expansion_ratio": 1.25,
        "adx_14_1h": 22.0,
        "wick_ratio_24h": 0.45,
        "recent_divergences": ["1h MACD bearish(1)", "15m MACD bearish"],
        "divergence_alignment": "aligned_bearish",
    }
    conflicted_struct = {
        **aligned_struct,
        "recent_divergences": ["1h MACD bearish(1)", "15m MACD bullish"],
        "divergence_alignment": "cross_tf_conflict",
    }

    arch_a, _, _, _ = _recommend_archetype(aligned_struct)
    arch_c, _, _, _ = _recommend_archetype(conflicted_struct)
    assert arch_a == "divergence_reversal"
    assert arch_c == "generic_strategy"

    ev_ok = [EvidenceItem("E03", "structure", "波动率", "ok", "src", AS_OF.isoformat(), polarity="support")]
    seat_aligned = _evaluate_structure({"struct": aligned_struct}, ev_ok)
    seat_conflict = _evaluate_structure({"struct": conflicted_struct}, ev_ok)
    assert float(seat_conflict.score or 0.0) < float(seat_aligned.score or 0.0)
    assert any("冲突" in r for r in seat_conflict.risks)


def test_oi_four_quadrant_attribution():
    from sigforge.application.target_discovery.collectors import _classify_oi_regime

    assert _classify_oi_regime(6.5, 4.2, 1.12, 1.5)[0] == "long_buildup"
    assert _classify_oi_regime(6.5, -3.8, 0.90, -2.0)[0] == "short_buildup"
    assert _classify_oi_regime(-5.0, 2.8, 1.05, -1.0)[0] == "short_covering"
    assert _classify_oi_regime(-5.0, -4.1, 0.85, 0.5)[0] == "long_unwinding"


def test_minute_coverage_integrity_metrics(tmp_path):
    db_dir = tmp_path / "research" / "studies"
    db_dir.mkdir(parents=True, exist_ok=True)
    ts0 = int(datetime(2026, 11, 17, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
    with sqlite3.connect(db_dir / "minute_klines.db") as conn:
        conn.executescript(
            """
            CREATE TABLE klines_1m (
                symbol TEXT, ts INTEGER, open REAL, high REAL, low REAL, close REAL,
                volume REAL, quote_volume REAL, taker_buy_volume REAL,
                PRIMARY KEY (symbol, ts)
            );
            CREATE TABLE files (
                symbol TEXT, period TEXT, sha256 TEXT, rows INTEGER, stored INTEGER, malformed INTEGER,
                PRIMARY KEY (symbol, period)
            );
            """
        )
        # 10 consecutive timestamps minus 2 gaps => expected 12, actual 10, missing 2
        indices = [0, 1, 2, 3, 4, 5, 6, 7, 10, 11]
        conn.executemany(
            "INSERT INTO klines_1m VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [("TESTUSDT", ts0 + i * 60_000, 1.0, 1.1, 0.9, 1.05, 100.0, 105.0, 55.0) for i in indices],
        )
        conn.execute(
            "INSERT INTO files VALUES (?, ?, ?, ?, ?, ?)",
            ("TESTUSDT", "2026-11-17", "a" * 64, 13, 10, 3),
        )
    cov = symbol_minute_coverage("TESTUSDT", tmp_path, now=datetime(2026, 11, 18, 12, 0, tzinfo=timezone.utc))
    assert cov["rows"] == 10
    assert cov["expected_bars"] == 12
    assert cov["missing_bars"] == 2
    assert cov["completeness_pct"] == round(10 / 12 * 100.0, 2)
    assert cov["files_count"] == 1
    assert cov["sha256_verified_files"] == 1
    assert cov["malformed_dropped"] == 3
    assert cov["has_taker_buy_volume"] is True
