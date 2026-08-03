from sigforge.application.factory import build_app
from sigforge.layer7_evolution.alpha.sample_progress import (
    build_live_sample_progress,
    sample_progress_to_dict,
)


def _append_live(ledger, symbol: str, alpha_bps: float) -> None:
    ledger.append(
        trace_id=f"t-{alpha_bps}",
        symbol=symbol,
        kind="live_alpha",
        regime="trend",
        payload={
            "alpha_bps": alpha_bps,
            "fill_id": f"fill-{alpha_bps}",
            "oms_fill": True,
            "fee_usdt": 0.0,
            "mode": "testnet",
        },
    )


def test_sample_progress_remaining(tmp_path):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    ledger = sf.evaluation_ledger
    assert ledger is not None
    settings = sf.settings.alpha.model_copy(update={"min_live_samples": 50, "soak_days_target": 14})
    for i in range(10):
        _append_live(ledger, "BTC/USDT", float(i))
    progress = build_live_sample_progress(ledger, settings)
    assert progress.live_count == 10
    assert progress.remaining == 40
    assert progress.gate_ready is False
    payload = sample_progress_to_dict(progress)
    assert payload["progress_pct"] == 20.0
