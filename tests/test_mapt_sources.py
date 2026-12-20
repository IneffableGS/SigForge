"""Recovery must never broaden the approved scope, accept broken keys, or mutate evidence."""
import hashlib
import io
import json
import zipfile

import pytest

from scripts.research import recover_mapt_sources as r


def test_scope_covers_whole_days_only_and_rejects_wrong_month_or_symbol():
    assert len(r.symbols()) == 20
    assert r.periods()[:6] == ("2025-10-27", "2025-10-28", "2025-10-29", "2025-10-30", "2025-10-31", "2025-11")
    assert r.periods()[-1] == "2026-10"
    assert len(r.periods()) == 17
    for symbol, period in [("BTCUSDT", "2025-10"), ("ADAUSDT", "2026-11"), ("QQQUSDT", "2025-11")]:
        with pytest.raises(ValueError):
            r.minute_url(symbol, period)
    with pytest.raises(ValueError):
        r.funding_url("ADAUSDT", r.START - 1, r.END)
    with pytest.raises(ValueError):
        r.funding_url("ADAUSDT", r.START, r.END + 1)
    assert "endTime=1793491199999" in r.funding_url("AAVEUSDT", r.END - 1000, r.END)


EVENT = {"fundingTime": 1761523200005, "fundingRate": "-0.00001234", "symbol": "ENAUSDT",
         "rateType": "Regular", "markPrice": "1.1500"}


@pytest.mark.parametrize("patch", [
    {"symbol": "BTCUSDT"}, {"fundingTime": 1761523200005.0}, {"fundingTime": 1761523199999},
    {"fundingTime": 1761523200006}, {"fundingRate": "NaN"}, {"markPrice": "Infinity"},
    {"markPrice": "0"}, {"rateType": "Special"}, {"fundingRate": None},
])
def test_raw_validation_does_not_fix_or_round_an_event(patch):
    with pytest.raises(ValueError):
        r.validate_funding([EVENT | patch], "ENAUSDT", r.START, r.START + 6)


def test_subminute_kept_but_duplicate_or_truncated_page_fails():
    r.validate_funding([EVENT], "ENAUSDT", r.START, r.START + 6)
    with pytest.raises(ValueError, match="order"):
        r.validate_funding([EVENT, EVENT], "ENAUSDT", r.START, r.END)
    with pytest.raises(ValueError, match="truncat"):
        r.validate_funding([EVENT] * 1000, "ENAUSDT", r.START, r.END)


def test_receipt_cache_rehashes_before_reuse_and_never_overwrites(tmp_path):
    seen = []
    payload = json.dumps([EVENT]).encode()

    def get(url):
        seen.append(url)
        return 200, payload

    rec = r.funding_page(tmp_path, "ENAUSDT", r.START, r.START + 6, get)
    assert rec["sha256"] == hashlib.sha256(payload).hexdigest()
    assert r.funding_page(tmp_path, "ENAUSDT", r.START, r.START + 6, get) == rec
    assert len(seen) == 1
    (tmp_path / rec["file"]).write_bytes(b"invalid")
    with pytest.raises(ValueError, match="cache"):
        r.funding_page(tmp_path, "ENAUSDT", r.START, r.START + 6, get)
    assert len(seen) == 1 and (tmp_path / rec["file"]).read_bytes() == b"invalid"


def test_wrong_checksum_never_becomes_a_raw_asset(tmp_path):
    from sigforge.layer1_data.sources.binance_vision import ChecksumMismatch
    with pytest.raises(ChecksumMismatch):
        r.minute_zip(tmp_path, "ETHUSDT", "2025-11",
                     lambda url: (200, b"0" * 64 if url.endswith("CHECKSUM") else b"payload"))
    assert not list(tmp_path.rglob("*.zip"))


def test_verified_zip_still_requires_the_exact_authorized_member(tmp_path):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as f:
        f.writestr("ETHUSDT-1m-2026-11.csv", "not in scope")
    with pytest.raises(ValueError, match="member"):
        r.minute_zip(tmp_path, "ETHUSDT", "2025-11", lambda url: (
            200, hashlib.sha256(data.getvalue()).hexdigest().encode() if url.endswith("CHECKSUM") else data.getvalue()))
    assert not list(tmp_path.rglob("*.zip"))


def test_calendar_is_a_non_overlapping_partition_and_requests_never_reach_a_future_month():
    chunks = r.funding_chunks()
    assert len(chunks) == 5
    assert chunks[0][0] == 1761523200000 and chunks[-1][1] == 1793491200000
    assert all(prev[1] == cur[0] for prev, cur in zip(chunks, chunks[1:]))
    assert all(0 < hi - lo <= 74 * 86400000 for lo, hi in chunks)


def test_outside_scope_or_redirect_cannot_fetch_from_another_host():
    import httpx
    calls = []

    def serve(request):
        calls.append(request.url.host)
        return httpx.Response(302, headers={"Location": "https://example.org/outside"})

    with httpx.Client(transport=httpx.MockTransport(serve), follow_redirects=True) as client:
        with pytest.raises(ValueError, match="destination"):
            r.bounded_get(client, "https://example.org/outside")
        with pytest.raises(ValueError, match="redirect"):
            r.bounded_get(client, r.minute_url("ETHUSDT", "2025-11"))
    assert calls == ["data.binance.vision"]


def test_offline_verification_never_fetches_missing_parts(tmp_path):
    with pytest.raises(FileNotFoundError, match="offline"):
        r.source_index(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_local_destination_cannot_be_either_repository_or_an_existing_operational_store(tmp_path):
    assert r.new_destination(tmp_path / "my-raw").is_dir()
    with pytest.raises(ValueError):
        r.new_destination(r.REVIEW.parent)
    r.new_destination(tmp_path / "unrelated")
    (tmp_path / "unrelated" / "private.data").write_text("x")
    with pytest.raises(ValueError):
        r.new_destination(tmp_path / "unrelated")


def test_funding_interval_archives_are_a_distinct_scoped_source():
    url = r.interval_url("TAOUSDT", "2026-06")
    assert url == "https://data.binance.vision/data/futures/um/monthly/fundingRate/TAOUSDT/TAOUSDT-fundingRate-2026-06.zip"
    for period in ("2025-10", "2025-10-27", "2026-11"):
        with pytest.raises(ValueError):
            r.interval_url("TAOUSDT", period)
    with pytest.raises(ValueError):
        r.interval_url("OTHERUSDT", "2025-11")


def test_unavailable_offline_intervals_cannot_silently_use_eight_hours(tmp_path):
    with pytest.raises(FileNotFoundError, match="offline"):
        r.interval_index(tmp_path)
    assert not list(tmp_path.iterdir())


def test_valuation_clocks_are_separate_from_trades_and_from_each_other(tmp_path):
    symbol = "AAVEUSDT"
    period = "2025-10-27"
    mark = r.valuation_url("markPriceKlines", symbol, period)
    index = r.valuation_url("indexPriceKlines", symbol, period)
    assert "/daily/markPriceKlines/AAVEUSDT/1m/" in mark
    assert "/daily/indexPriceKlines/AAVEUSDT/1m/" in index
    for kind, asset, p in [("klines", symbol, period), ("markPriceKlines", symbol, "2025-10"),
                           ("indexPriceKlines", "ADA", "2026-10")]:
        with pytest.raises(ValueError):
            r.valuation_url(kind, asset, p)
    # These archives share the same member basename. The URL must be sealed too.
    x = io.BytesIO()
    with zipfile.ZipFile(x, "w") as z:
        z.writestr("AAVEUSDT-1m-2025-10-27.csv", "fixture")
    def get(url):
        return 200, hashlib.sha256(x.getvalue()).hexdigest().encode() if url.endswith("CHECKSUM") else x.getvalue()
    rec = r.valuation_zip(tmp_path, "markPriceKlines", symbol, period, get)
    assert rec["url"] == mark
    with pytest.raises(ValueError, match="cache"):
        r.valuation_zip(tmp_path, "indexPriceKlines", symbol, period, get)
    with pytest.raises(ValueError, match="cache"):
        r.minute_zip(tmp_path, symbol, period, get)
