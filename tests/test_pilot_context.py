"""P0: PilotConfig validation and phase-specific caps (unit)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.pilot.context import (
    PilotConfig,
    PilotConfigError,
    PilotPhase,
)


def test_default_config_uses_sol_usdt_and_leverage_one():
    cfg = PilotConfig.for_phase(PilotPhase.P3_MAINNET_50)
    assert cfg.symbol == "SOL/USDT"
    assert cfg.leverage == 1
    assert cfg.side == "long"
    assert cfg.force_open is False
    assert cfg.auto_confirm_modes == ()
    assert cfg.evidence_namespace == "pilot"


def test_phase_caps_p2_p3_60_p4_200():
    p3 = PilotConfig.for_phase(PilotPhase.P3_MAINNET_50)
    p4 = PilotConfig.for_phase(PilotPhase.P4_MAINNET_200)
    p2 = PilotConfig.for_phase(PilotPhase.P2_DEMO)
    assert p3.notional_cap_usdt == Decimal("60")
    assert p4.notional_cap_usdt == Decimal("200")
    assert p2.notional_cap_usdt == Decimal("60")


@pytest.mark.parametrize(
    "phase,cap",
    [
        (PilotPhase.P3_MAINNET_50, Decimal("61")),
        (PilotPhase.P2_DEMO, Decimal("61")),
        (PilotPhase.P4_MAINNET_200, Decimal("201")),
    ],
)
def test_phase_caps_never_allow_above_ceiling(phase, cap):
    with pytest.raises(PilotConfigError):
        PilotConfig.for_phase(phase, notional_cap_usdt=cap)


def test_leverage_must_be_one():
    with pytest.raises(PilotConfigError):
        PilotConfig.for_phase(PilotPhase.P3_MAINNET_50, leverage=2)


def test_force_open_must_be_false():
    with pytest.raises(PilotConfigError):
        PilotConfig.for_phase(PilotPhase.P3_MAINNET_50, force_open=True)


def test_auto_confirm_modes_must_be_empty():
    with pytest.raises(PilotConfigError):
        PilotConfig.for_phase(
            PilotPhase.P3_MAINNET_50,
            auto_confirm_modes=("live",),
        )


def test_symbol_must_be_allowed():
    with pytest.raises(PilotConfigError):
        PilotConfig.for_phase(PilotPhase.P3_MAINNET_50, symbol="DOGE/USDT")


def test_side_must_be_long_or_short():
    with pytest.raises(PilotConfigError):
        PilotConfig.for_phase(PilotPhase.P3_MAINNET_50, side="flat")


def test_capital_band_must_be_valid():
    with pytest.raises(PilotConfigError):
        PilotConfig.for_phase(
            PilotPhase.P3_MAINNET_50,
            capital_min_usdt=Decimal("50"),
            capital_max_usdt=Decimal("80"),
        )


def test_stop_and_take_positive():
    with pytest.raises(PilotConfigError):
        PilotConfig.for_phase(PilotPhase.P3_MAINNET_50, stop_loss_pct=Decimal("0"))
