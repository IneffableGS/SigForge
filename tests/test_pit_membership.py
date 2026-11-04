"""Research point-in-time universe membership (HG-EVOLVE-1103 D4)."""

from __future__ import annotations

from sigforge.layer0_universe.pit_membership import eligible_symbol, monthly_membership


def test_eligibility_excludes_stablecoins_and_leveraged_tokens() -> None:
    assert eligible_symbol("BTCUSDT") and eligible_symbol("LUNAUSDT")
    assert not eligible_symbol("USDCUSDT") and not eligible_symbol("FDUSDUSDT")
    assert not eligible_symbol("BTCUPUSDT") and not eligible_symbol("ETHDOWNUSDT")
    assert not eligible_symbol("BTCBUSD") and not eligible_symbol("EURUSDT")


def test_membership_uses_only_the_previous_month() -> None:
    volumes = {
        "AAAUSDT": {"2023-01": 100.0, "2023-02": 1.0},
        "BBBUSDT": {"2023-01": 50.0, "2023-02": 500.0},
        "CCCUSDT": {"2023-02": 80.0},                    # listed in February
        "USDCUSDT": {"2023-01": 1e9, "2023-02": 1e9},    # stablecoin, never a member
    }
    members = monthly_membership(volumes, months=["2023-02", "2023-03"], top_n=2)
    assert members["2023-02"] == ["AAAUSDT", "BBBUSDT"]  # ranked on January
    assert members["2023-03"] == ["BBBUSDT", "CCCUSDT"]  # ranked on February: a delisted-later coin can drop out
