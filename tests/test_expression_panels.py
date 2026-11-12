"""Expression factors on the research panels (HG-FACTOR-PROPOSAL-1111): the value at a timestamp reads the days
before it only, is kept for that month's members, never reads a data family before its window, and the 11
factors the panel modules compute come out the same when written as expressions."""
from __future__ import annotations

import importlib.util
import json
import math
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from sigforge.layer2_factor import expression_panels as xp
from sigforge.layer2_factor.expression import derive_family, parse
from sigforge.layer7_evolution.research import weekly_discovery as wd
from tests.conftest import REPO_ROOT, requires_local_data
from tests.test_factor_expression import PANEL_FACTORS

START = date(2026, 1, 1)
DAYS = 80
SYMBOLS = ("AUSDT", "BUSDT", "CUSDT", "DUSDT")
MEMBERS = {"2026-01": ["AUSDT", "BUSDT", "CUSDT"], "2026-02": ["AUSDT", "BUSDT", "DUSDT"],
           "2026-03": ["AUSDT", "BUSDT", "DUSDT"]}


def _ts(day: date) -> str:
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc).isoformat()


def _close(sym: str, i: int) -> float:
    return 100.0 + 7 * SYMBOLS.index(sym) + i + (i % 5) * (SYMBOLS.index(sym) + 1)


def _data_dir(tmp_path: Path, *, skip: tuple[str, int] | None = ("BUSDT", 30)) -> Path:
    """Daily tables for four symbols over 80 days; ``skip``: one (symbol, day index) without a bar."""
    root = tmp_path / "research" / "universe100"
    root.mkdir(parents=True)
    with closing(sqlite3.connect(root / "perp_daily.db")) as conn, conn:  # closed: Windows keeps an open file locked
        conn.execute("CREATE TABLE daily_bars (symbol TEXT, day TEXT, close REAL, quote_volume REAL)")
        for sym in (*SYMBOLS, "ZUSDT"):  # ZUSDT is never a member
            for i in range(DAYS):
                if (sym, i) == skip:
                    continue
                volume = 0.0 if (sym, i) == ("CUSDT", 3) else 1e6 * (1 + SYMBOLS.index(sym) if sym in SYMBOLS else 9)
                conn.execute("INSERT INTO daily_bars VALUES (?, ?, ?, ?)",
                             (sym, (START + timedelta(days=i)).isoformat(), _close(sym, i) if sym in SYMBOLS else 5.0,
                              volume))
    with closing(sqlite3.connect(root / "derivatives.db")) as conn, conn:
        conn.execute("CREATE TABLE funding_rates (symbol TEXT, funding_time INTEGER, rate REAL)")
        conn.execute("CREATE TABLE metrics_1d (symbol TEXT, day TEXT, oi_value_close REAL, oi_value_mean REAL, "
                     "toptrader_ls_mean REAL, long_short_mean REAL, taker_ratio_mean REAL, rows INTEGER)")
        for sym in SYMBOLS:
            for i in range(DAYS):
                day = START + timedelta(days=i)
                midnight = int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp() * 1000)
                for hour in (0, 8, 16):
                    if (sym, i, hour) != ("AUSDT", 50, 8):  # one settlement missing: the day still has two
                        conn.execute("INSERT INTO funding_rates VALUES (?, ?, ?)",
                                     (sym, midnight + hour * 3_600_000, 0.0001 * (1 + SYMBOLS.index(sym))))
                conn.execute("INSERT INTO metrics_1d VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                             (sym, day.isoformat(), 1e7 + i, 1e7, 1.5, None if (sym, i) == ("DUSDT", 60) else 2.0,
                              1.0 + 0.01 * i, 288))
    return tmp_path


def _inputs(tmp_path: Path, **kwargs) -> xp.Inputs:
    return xp.load_inputs(_data_dir(tmp_path), MEMBERS, end=START + timedelta(days=DAYS - 1), **kwargs)


def test_inputs_cover_every_member_on_one_calendar(tmp_path):
    inputs = _inputs(tmp_path)
    assert inputs.symbols == SYMBOLS and inputs.days[0] == xp.CALENDAR_START
    assert inputs.days[-1] == START + timedelta(days=DAYS - 1)
    row = {d: i for i, d in enumerate(inputs.days)}
    close = inputs.data["close"]
    assert close[row[START], 0] == _close("AUSDT", 0) and np.isnan(close[row[START] - 1]).all()
    assert np.isnan(close[row[START + timedelta(days=30)], 1])  # the missing bar stays missing
    assert np.isnan(inputs.data["quote_volume"][row[START + timedelta(days=3)], 2])  # zero volume is missing
    funding = inputs.data["funding"]
    assert funding[row[START + timedelta(days=50)], 0] == pytest.approx(0.0002)  # the day's two settlements
    assert funding[row[START + timedelta(days=51)], 0] == pytest.approx(0.0003)
    assert np.isnan(inputs.data["long_short"][row[START + timedelta(days=60)], 3])  # NULL is missing
    assert inputs.data["oi_value"][row[START + timedelta(days=5)], 0] == 1e7 + 5


def test_only_the_named_fields_are_loaded(tmp_path):
    data_dir = _data_dir(tmp_path)
    (data_dir / "research" / "universe100" / "derivatives.db").unlink()  # a price expression never opens it
    inputs = xp.load_inputs(data_dir, MEMBERS, end=START + timedelta(days=10), names=("close",))
    assert set(inputs.data) == {"close"}
    with pytest.raises(KeyError):
        xp.load_inputs(data_dir, MEMBERS, end=START + timedelta(days=10), names=("open",))


def test_the_value_at_a_timestamp_reads_the_days_before_it_and_keeps_that_months_members(tmp_path):
    inputs = _inputs(tmp_path)
    day = START + timedelta(days=20)  # January: A, B, C
    panel = xp.factor_panel(parse("close / delay(close, 5) - 1"), inputs, [_ts(day), _ts(START + timedelta(days=40))])
    assert set(panel[_ts(day)]) == {"AUSDT", "BUSDT", "CUSDT"}
    assert panel[_ts(day)]["AUSDT"] == pytest.approx(_close("AUSDT", 19) / _close("AUSDT", 14) - 1)
    february = panel[_ts(START + timedelta(days=40))]  # February: A, B, D
    assert set(february) == {"AUSDT", "BUSDT", "DUSDT"}
    assert february["DUSDT"] == pytest.approx(_close("DUSDT", 39) / _close("DUSDT", 34) - 1)


def test_a_missing_day_in_the_window_leaves_the_symbol_out(tmp_path):
    inputs = _inputs(tmp_path)
    parsed = parse("ts_mean(close, 5)")
    days = [START + timedelta(days=i) for i in (30, 31, 35, 36)]
    panel = xp.factor_panel(parsed, inputs, [_ts(d) for d in days])
    assert "BUSDT" in panel[_ts(days[0])]  # reads days 25..29
    assert "BUSDT" not in panel[_ts(days[1])] and "BUSDT" not in panel[_ts(days[2])]  # day 30 is in the window
    assert panel[_ts(days[3])]["BUSDT"] == pytest.approx(sum(_close("BUSDT", i) for i in range(31, 36)) / 5)


def test_the_first_day_of_a_month_uses_that_months_members(tmp_path):
    inputs = _inputs(tmp_path)
    panel = xp.factor_panel(parse("close"), inputs, [_ts(date(2026, 1, 31)), _ts(date(2026, 2, 1))])
    assert set(panel[_ts(date(2026, 1, 31))]) == {"AUSDT", "BUSDT", "CUSDT"}  # row Jan 30, January's members
    assert set(panel[_ts(date(2026, 2, 1))]) == {"AUSDT", "DUSDT"}  # row Jan 31 (BUSDT has no bar), February's


def test_cross_section_functions_rank_that_days_members_only(tmp_path):
    inputs = _inputs(tmp_path)
    day = START + timedelta(days=20)
    ranks = xp.factor_panel(parse("cs_rank(close)"), inputs, [_ts(day)])[_ts(day)]
    assert ranks == {"AUSDT": pytest.approx(1 / 3), "BUSDT": pytest.approx(2 / 3), "CUSDT": pytest.approx(1.0)}
    late = START + timedelta(days=40)
    february = xp.factor_panel(parse("cs_rank(close)"), inputs, [_ts(late)])[_ts(late)]  # D replaces C
    assert february == {"AUSDT": pytest.approx(1 / 3), "BUSDT": pytest.approx(2 / 3), "DUSDT": pytest.approx(1.0)}


def test_a_family_is_missing_before_its_window_starts(tmp_path):
    start = START + timedelta(days=40)
    inputs = _inputs(tmp_path, mask_before={"funding": start, "derivative_metrics": start})
    stamps = [_ts(START + timedelta(days=i)) for i in range(35, 60)]
    funding = xp.factor_panel(parse("ts_sum(funding, 7)"), inputs, stamps)
    assert min(funding) == _ts(start + timedelta(days=7))  # the first timestamp with seven readable days
    oi = xp.factor_panel(parse("log(oi_value / delay(oi_value, 7))"), inputs, stamps)
    assert min(oi) == _ts(start + timedelta(days=8))
    price = xp.factor_panel(parse("close"), inputs, stamps)
    assert min(price) == stamps[0]  # price is not masked
    mixed = xp.factor_panel(parse("close * funding"), inputs, stamps)
    assert min(mixed) == _ts(start + timedelta(days=1))


def test_timestamps_outside_the_calendar_are_skipped_and_sets_must_match(tmp_path):
    inputs = _inputs(tmp_path)
    assert xp.factor_panel(parse("close"), inputs, ["2031-01-01T00:00:00+00:00", "2019-01-01T00:00:00+00:00"]) == {}
    other = xp.Inputs("v2", inputs.symbols, inputs.days, inputs.data, inputs.universe)
    with pytest.raises(ValueError, match="set"):
        xp.factor_panel(parse("close"), other, [_ts(START)])


def _entry(entry_id: str, factor: str, text: str, **over) -> dict:
    parsed = parse(text)
    base = {"id": entry_id, "factor": factor, "family": derive_family(parsed.families), "panel": "1w",
            "direction": "long", "expression": parsed.canonical, "expression_set": "v1",
            "expression_sha256": parsed.sha256, "families": list(parsed.families),
            "lookback_days": parsed.lookback_days, "rationale": "test entry",
            "reference": {"literature": "liu-tsyvinski-wu-2022"}}
    base.update(over)
    return base


def test_entry_panels_start_at_each_familys_window_and_share_a_factor_id(tmp_path):
    inputs = {"v1": _inputs(tmp_path)}
    entries = [{"id": "MOM-28D-1W", "factor": "ret_28d", "family": "price"},
               _entry("X-REV-5D-1W", "x_rev_5d", "close / delay(close, 5) - 1"),
               _entry("X-REV-5D-SHORT-1W", "x_rev_5d", "close / delay(close, 5) - 1", direction="short"),
               _entry("X-FUND-OI-1W", "x_fund_oi", "ts_sum(funding, 3) * log(oi_value)")]
    assert xp.entry_fields(entries) == {"v1": ("close", "funding", "oi_value")}
    stamps = [_ts(START + timedelta(days=i)) for i in range(10, 70)]
    first = {"price": stamps[0], "funding": stamps[20], "derivative_metrics": stamps[30]}
    panels = xp.entry_panels(entries, inputs, stamps, first_ts=first)
    assert sorted(panels) == ["x_fund_oi", "x_rev_5d"]
    assert min(panels["x_rev_5d"]) == stamps[0] and min(panels["x_fund_oi"]) == stamps[30]
    assert xp.entry_fields([entries[0]]) == {} and xp.entry_panels([entries[0]], {}, stamps, first_ts=first) == {}


# --- the panel build --------------------------------------------------------------------------------------------

def _build_script():
    spec = importlib.util.spec_from_file_location("build_research_panels_for_expressions",
                                                  REPO_ROOT / "scripts" / "research" / "build_research_panels.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _build(tmp_path: Path, monkeypatch, entries: list[dict]) -> dict[str, list[tuple]]:
    script = _build_script()
    data_dir = _data_dir(tmp_path, skip=None)

    class Contract:
        fingerprint = "test-contract"

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 3, 22, 1, 10, tzinfo=timezone.utc)  # the tables end on 2026-03-21

    monkeypatch.setattr(script, "load_index_contract", lambda path: Contract)
    monkeypatch.setattr(script, "research_members", lambda contract: MEMBERS)
    monkeypatch.setattr(script, "load_factor_library", lambda: {"entries": entries, "library_sha256": "c" * 64})
    monkeypatch.setattr(script, "datetime", Clock)
    monkeypatch.setattr(script, "PRICE_START", date(2026, 1, 5))
    monkeypatch.setattr(script, "FAMILY_START", {"funding": date(2026, 2, 2), "derivative_metrics": date(2026, 2, 2)})
    monkeypatch.setattr(script, "window_start",
                        lambda family: date(2026, 1, 5) if family == "price" else date(2026, 2, 10))
    assert script.main(["--data-dir", str(data_dir)]) == 0
    out = {}
    for name in ("1w", "1d"):
        with sqlite3.connect(data_dir / "research" / "universe100" / f"factor_panel_u100_{name}.db") as conn:
            out[name] = conn.execute("SELECT ts, symbol, factor_id, value FROM factor_values ORDER BY 1, 2, 3").fetchall()
    out["status"] = json.loads((data_dir / "research" / "universe100" / "panels_status.json").read_text("utf-8"))
    return out


PLAIN = [{"id": "MOM-28D-1W", "factor": "ret_28d", "family": "price", "panel": "1w", "direction": "long"}]


def test_the_build_writes_expression_factors_into_both_panels_and_leaves_the_others_as_they_were(tmp_path, monkeypatch):
    plain = _build(tmp_path / "plain", monkeypatch, PLAIN)
    entries = [*PLAIN, _entry("X-REV-5D-1W", "x_rev_5d", "close / delay(close, 5) - 1"),
               _entry("X-FUND-3D-1W", "x_fund_3d", "ts_sum(funding, 3)")]
    built = _build(tmp_path / "expr", monkeypatch, entries)
    for name in ("1w", "1d"):
        assert not [r for r in plain[name] if r[2].startswith("x_")]
        assert [r for r in built[name] if not r[2].startswith("x_")] == plain[name]  # nothing else moved
        rev = {(ts, sym): v for ts, sym, fid, v in built[name] if fid == "x_rev_5d"}
        ret_7d = {(ts, sym) for ts, sym, fid, _ in built[name] if fid == "ret_7d"}
        assert rev and set(rev) >= ret_7d  # wherever ret_7d (8 days of bars before ts) exists, so does this one
        fund = [ts for ts, _, fid, _ in built[name] if fid == "x_fund_3d"]
        assert fund and min(fund) >= "2026-02-10T00:00:00+00:00"  # the family's window start
    ts, sym = "2026-02-16T00:00:00+00:00", "AUSDT"  # a Monday; day index 46
    weekly = {(t, s): v for t, s, fid, v in built["1w"] if fid == "x_rev_5d"}
    assert weekly[(ts, sym)] == pytest.approx(_close(sym, 45) / _close(sym, 40) - 1)
    assert set(built["status"]["panels"]["1w"]["factors"]) >= {"x_rev_5d", "x_fund_3d", "ret_28d"}
    assert "x_rev_5d" not in plain["status"]["panels"]["1w"]["factors"]


# --- the 11 panel factors as expressions, on the research machine's data ------------------------------------------

_LOCAL = ("data/universe/binance_perp_index100_v1.json", "data/research/universe100/perp_daily.db",
          "data/research/universe100/derivatives.db", "data/research/universe100/factor_panel_u100_1w.db")


@pytest.fixture(scope="module")
def local_panel():
    from sigforge.layer0_universe.crypto_index import load_index_contract
    from sigforge.layer0_universe.research_universe import RESEARCH_CONTRACT_RELPATH, research_members

    data = REPO_ROOT / "data"
    stored: dict[str, dict[tuple[str, str], float]] = {}
    forwards: dict[str, set[str]] = {}
    db = data / "research" / "universe100" / "factor_panel_u100_1w.db"
    with sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True) as conn:
        for ts, sym, fid, value in conn.execute("SELECT ts, symbol, factor_id, value FROM factor_values"):
            stored.setdefault(fid, {})[(ts, sym)] = value
        for ts, sym in conn.execute("SELECT ts, symbol FROM forward_returns"):
            forwards.setdefault(ts, set()).add(sym)
    members = research_members(load_index_contract(data / RESEARCH_CONTRACT_RELPATH))
    last = max(datetime.fromisoformat(ts).date() for ts in forwards)
    inputs = xp.load_inputs(data, members, end=last, mask_before={
        f: wd.FAMILY_START[f] for f in ("funding", "derivative_metrics")})
    return stored, forwards, inputs


@requires_local_data(*_LOCAL)
@pytest.mark.parametrize("factor_id", sorted(PANEL_FACTORS))
def test_an_expression_reproduces_the_panel_factor_point_by_point(local_panel, factor_id):
    stored, forwards, inputs = local_panel
    start = _ts(wd.window_start(wd.FACTOR_FAMILY[factor_id]))
    panel = xp.factor_panel(parse(PANEL_FACTORS[factor_id][0]), inputs, [ts for ts in sorted(forwards) if ts >= start])
    mine = {(ts, sym): v for ts, by_sym in panel.items() for sym, v in by_sym.items() if sym in forwards[ts]}
    have = stored[factor_id]
    assert len(have) > 1000 and set(mine) == set(have)  # the same timestamps and symbols, no more, no fewer
    worst = max(abs(mine[k] - have[k]) / max(abs(have[k]), 1e-12) for k in have)
    assert worst < 1e-9 and all(math.isfinite(v) for v in mine.values())
