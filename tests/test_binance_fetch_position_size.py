"""BinanceExchange.fetch_position_size — futures-only, no wallet fallback."""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.cli.admin_native_recovery import run_native_recovery
from sigforge.layer5_execution.exchange.binance import (
    BinanceExchange,
    VenuePositionFetchError,
)
from sigforge.layer5_execution.recovery.position_sync import RecoveryState


class _MockCcxtClient:
    def __init__(
        self,
        *,
        positions: list[dict] | None = None,
        balance: dict | None = None,
        fetch_error: Exception | None = None,
        has_fetch_positions: bool = True,
    ) -> None:
        self._positions = positions if positions is not None else []
        self._balance = balance or {"total": {}}
        self._fetch_error = fetch_error
        self._has_fetch_positions = has_fetch_positions

    def fetch_positions(self, symbols=None):
        if self._fetch_error is not None:
            raise self._fetch_error
        # ccxt may return BTC/USDT:USDT when queried with BTC/USDT; adapter matches.
        return list(self._positions)

    def fetch_balance(self):
        return self._balance


def _exchange(client: _MockCcxtClient) -> BinanceExchange:
    return BinanceExchange(client=client, market_type="future")


def test_wallet_balance_nonzero_futures_flat_returns_zero() -> None:
    """A: wallet BTC>0 but futures position flat → size 0 (no wallet fallback)."""
    client = _MockCcxtClient(
        positions=[
            {
                "symbol": "BTC/USDT:USDT",
                "contracts": 0,
                "side": None,
                "info": {"positionAmt": "0.000"},
            }
        ],
        balance={"total": {"BTC": "0.01"}},
    )
    ex = _exchange(client)
    assert ex.fetch_position_size("BTC/USDT") == Decimal("0")


def test_futures_isolated_long_wallet_zero_returns_signed_size() -> None:
    """B: isolated futures long with zero wallet balance → correct signed size."""
    client = _MockCcxtClient(
        positions=[
            {
                "symbol": "ETH/USDT:USDT",
                "contracts": 1.027,
                "side": "long",
                "info": {"positionAmt": "1.027"},
            }
        ],
        balance={"total": {"ETH": "0"}},
    )
    ex = _exchange(client)
    assert ex.fetch_position_size("ETH/USDT") == Decimal("1.027")


def test_futures_short_returns_negative_size() -> None:
    client = _MockCcxtClient(
        positions=[
            {
                "symbol": "BTC/USDT:USDT",
                "contracts": 0.0242,
                "side": "short",
                "info": {"positionAmt": "-0.0242"},
            }
        ],
    )
    ex = _exchange(client)
    assert ex.fetch_position_size("BTC/USDT") == Decimal("-0.0242")


def test_position_api_failure_raises_venue_position_fetch_error() -> None:
    """C: futures position API failure → explicit error (fail-closed upstream)."""
    client = _MockCcxtClient(fetch_error=RuntimeError("network timeout"))
    ex = _exchange(client)
    with pytest.raises(VenuePositionFetchError, match="futures position fetch failed"):
        ex.fetch_position_size("BTC/USDT")


def test_missing_fetch_positions_raises() -> None:
    class _NoPosClient:
        def fetch_balance(self):
            return {}

    ex = BinanceExchange(client=_NoPosClient(), market_type="future")
    with pytest.raises(VenuePositionFetchError, match="no fetch_positions"):
        ex.fetch_position_size("BTC/USDT")


def test_native_recovery_exit_one_on_position_fetch_error(tmp_path, monkeypatch) -> None:
    """C (integration): Recovery CLI keeps opens_blocked and exits 1 on fetch error."""

    class _Ex:
        def fetch_position_size(self, symbol: str) -> Decimal:
            raise VenuePositionFetchError(
                f"futures position fetch failed for {symbol}: network timeout"
            )

    class _Sync:
        def __init__(self) -> None:
            self.opens_blocked = True
            self.recovery_state = RecoveryState.INIT_REQUIRED
            self.last_alert = None

        def mark_failed(self, reason: str) -> None:
            self.last_alert = reason
            self.recovery_state = RecoveryState.FAILED
            self.opens_blocked = True

        def mark_empty_exposure_synced(self) -> None:
            pass

        def sync(self, *args, **kwargs):
            raise AssertionError("sync must not run after venue fetch failure")

    class _Recover:
        def recover_open_orders(self) -> int:
            return 0

    class _Repo:
        def list_open_positions(self):
            return []

        def list_orders(self, *, statuses=None):
            return []

        def save_execution_truth_state(self, result) -> None:
            self.last = result

    class _Oms:
        def __init__(self) -> None:
            self.exchange = _Ex()
            self.repository = _Repo()

        def recompute_position(self, symbol: str):
            return None

    class _Pipe:
        signal_bridge = None
        recovery_v0 = True
        oms = _Oms()
        position_sync = _Sync()
        fill_recovery = _Recover()
        repo = oms.repository

    class _FakeApp:
        mode = "testnet"
        settings = type(
            "S",
            (),
            {
                "execution": type(
                    "E",
                    (),
                    {
                        "backend": "native",
                        "recovery_v0": True,
                        "oms_lifecycle_v0": True,
                        "fill_immutable_v0": True,
                        "native_alpha_projection_v0": True,
                    },
                )(),
                "symbols": ["BTC/USDT"],
            },
        )()
        pipeline = _Pipe()

    monkeypatch.setattr(
        "sigforge.application.factory.build_testnet_app",
        lambda **kwargs: _FakeApp(),
    )
    code, report = run_native_recovery(
        config_dir=tmp_path,
        data_dir=tmp_path,
        mode="testnet",
        all_symbols=True,
    )
    assert code == 1
    assert report["verdict"] == "ERROR"
    assert report["opens_blocked"] is True
    assert report["recovery_state"] == "failed"
    assert "futures position fetch failed" in str(report.get("venue_error", ""))
