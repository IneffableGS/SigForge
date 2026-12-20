"""Synthetic valuation series stay distinct from trade and settlement fields."""
import io
import zipfile

import pytest

from scripts.research import normalize_mapt_data as n
from scripts.research import normalize_mapt_valuations as v
from scripts.research import recover_mapt_sources as r

S, P, T = "AAVEUSDT", "2025-10-27", r.START
MARK, INDEX = r.VALUATIONS


def sample(kind=MARK, change=None):
    rows = [",".join(n.COLUMNS)]
    for i in range(1440):
        t = T + i * 60000
        row = [t, 10, 13, 8, 11, 0, t + 59999, 0, 60, 0, 0, 0]
        if i == 2:
            for j, value in (change or {}).items():
                row[j] = value
        rows.append(",".join(map(str, row)))
    stream = io.BytesIO()
    url = r.valuation_url(kind, S, P)
    name = url.split("/")[-1]
    with zipfile.ZipFile(stream, "w") as z:
        z.writestr(name[:-4] + ".csv", "\n".join(rows))
    body = stream.getvalue()
    return body, dict(file=name, url=url, source_scope=r.REVIEW_SHA, period=P, symbol=S,
                      sha256=r.sha(body), verified_sha256=r.sha(body), bytes=len(body))


@pytest.mark.parametrize("kind", r.VALUATIONS)
def test_valuation_has_no_executable_liquidity_or_settlement_fields(kind, tmp_path):
    body, item = sample(kind)
    t = v.read_valuation_zip(body, S, P, kind, item)
    assert t.column_names == ["ts", "open", "high", "low", "close", "exchange_close_ms", "symbol"]
    assert len(t) == 1440 and t["exchange_close_ms"][-1].as_py() == T + 86400000 - 1
    assert t.schema.metadata[b"price_kind"] == kind.encode()
    assert t.schema.metadata[b"available_at"] == b"NOT_OBSERVED"
    assert t.schema.metadata[b"source_sha256"] == r.sha(body).encode()
    with pytest.raises(ValueError):
        n.read_minute_zip(body, S, P)
    path = tmp_path / "v.parquet"
    record = n.persist(path, t)
    assert n.load_checked(path, record).equals(t, check_metadata=True)


@pytest.mark.parametrize("change", [{0: T}, {6: T}, {2: 9}, {3: 0}, {4: "inf"}, {4: ""}])
def test_valuation_rejects_invalid_clock_price_and_ohlc(change):
    with pytest.raises(ValueError):
        v.read_valuation_zip(*args(change))


def args(change):
    body, item = sample(change=change)
    return body, S, P, MARK, item


def test_identical_basenames_cannot_swap_sources():
    body, item = sample()
    with pytest.raises(ValueError):
        v.read_valuation_zip(body, S, P, INDEX, item)
    for key in ["source_scope", "url", "symbol", "period", "sha256", "bytes", "verified_sha256", "file"]:
        with pytest.raises(ValueError):
            v.read_valuation_zip(body, S, P, MARK, {**item, key: "other"})


def test_mark_envelope_is_only_a_diagnostic_no_substitution():
    mark = v.read_valuation_zip(*args(None))
    assert v.mark_diagnostics(mark, [(T, "10"), (T + 60001, "13"), (T + 120001, "7.99999999")]) == {
        "observed": 3, "equal_open": 1, "equal_close": 0, "outside_ohlc_ms": [T + 120001]}
    assert mark["low"][2].as_py() == 8
    with pytest.raises(ValueError):
        v.mark_diagnostics(mark, [(T - 1, "11")])
    with pytest.raises(ValueError):
        v.mark_diagnostics(mark, [(T, "11"), (T, "11")])
    with pytest.raises(ValueError):
        v.mark_diagnostics(mark, [(T, "nan")])
    index, item = sample(INDEX)
    with pytest.raises(ValueError):
        v.mark_diagnostics(v.read_valuation_zip(index, S, P, INDEX, item), [(T, "10")])


def test_valuation_rejects_altered_source_before_writing(tmp_path):
    target = tmp_path / "v"
    with pytest.raises(ValueError):
        v.build_valuation(tmp_path, target, MARK, {}, "0" * 64)
    assert not target.exists()


def june_archive(kind, *, extra=False, bad=None):
    period = "2026-06-29" if extra else "2026-06"
    lo = 1780272000000
    ticks = list(range(28*1440, 29*1440)) if extra else [*range(28*1440), *range(29*1440, 30*1440)]
    lines = [",".join(n.COLUMNS)]
    if bad is not None:
        ticks[0] = bad
    for i in ticks:
        t = lo + i*60000
        lines.append(f"{t},10,13,8,11,0,{t+59999},0,60,0,0,0")
    stream = io.BytesIO()
    url = r.valuation_url(kind, S, period)
    name = url.split("/")[-1]
    with zipfile.ZipFile(stream, "w") as z:
        z.writestr(name[:-4] + ".csv", "\n".join(lines))
    body = stream.getvalue()
    return body, dict(file=name, url=url, source_scope=r.REVIEW_SHA, period=period, symbol=S,
                      sha256=r.sha(body), verified_sha256=r.sha(body), bytes=len(body))


def test_only_specific_recovered_day_from_same_feed_can_complete_june():
    assert "2026-06-29" not in r.periods()
    for day in ("2026-06-28", "2025-10-26", "2026-11-01"):
        with pytest.raises(ValueError):
            r.valuation_url(MARK, S, day)
    with pytest.raises(ValueError):
        r.minute_url(S, "2026-06-29")
    for kind in r.VALUATIONS:
        url = r.valuation_url(kind, S, "2026-06-29")
        assert f"/daily/{kind}/" in url
        assert {url, url+".CHECKSUM"} <= r._allowed_urls()
        body, receipt = june_archive(kind)
        with pytest.raises(ValueError):
            v.read_valuation_zip(body, S, "2026-06", kind, receipt)
        addon = june_archive(kind, extra=True)
        table = v.read_valuation_zip(body, S, "2026-06", kind, receipt, supplement=addon)
        assert len(table) == 30 * 1440
        assert table["ts"][28*1440].as_py() == 1782691200000
        assert table.schema.metadata[b"supplement_sha256"] == r.sha(addon[0]).encode()
        for bad in (28*1440-1, 28*1440+1, 29*1440):
            with pytest.raises(ValueError):
                v.read_valuation_zip(body, S, "2026-06", kind, receipt,
                                     supplement=june_archive(kind, extra=True, bad=bad))
        with pytest.raises(ValueError):
            v.read_valuation_zip(body, S, "2026-06", kind, receipt,
                                 supplement=june_archive(INDEX if kind == MARK else MARK, extra=True))
        with pytest.raises(ValueError):
            v.read_valuation_zip(*args(None), supplement=addon)
