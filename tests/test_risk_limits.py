from sigforge.core.config.center import ConfigCenter
from sigforge.layer5_execution.risk.limits import RiskLimits, load_risk_limits


def test_risk_limits_model_has_contract_fields():
    limits = RiskLimits(
        max_position_pct=0.08,
        max_risk_per_trade_pct=0.015,
        max_daily_loss_pct=0.03,
        max_open_positions=3,
        approval_timeout_sec=90,
        price_drift_pct=0.005,
        max_leverage=3,
        liquidation_buffer_pct=0.2,
    )
    assert limits.max_leverage == 3
    assert limits.liquidation_buffer_pct == 0.2


def test_load_risk_limits_from_config(tmp_path):
    (tmp_path / "sigforge_risk.yaml").write_text(
        "max_position_pct: 0.08\n"
        "max_risk_per_trade_pct: 0.015\n"
        "max_daily_loss_pct: 0.03\n"
        "max_open_positions: 3\n"
        "approval_timeout_sec: 90\n"
        "price_drift_pct: 0.005\n"
        "max_leverage: 3\n"
        "liquidation_buffer_pct: 0.2\n",
        encoding="utf-8",
    )
    center = ConfigCenter(tmp_path)
    limits = load_risk_limits(center)
    assert limits.max_open_positions == 3
    assert limits.max_leverage == 3
