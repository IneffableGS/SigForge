import json

import pytest

from sigforge.application.campaign_report import DEFAULT_LEDGER_RELPATH, digest, observation


def test_campaign_export_requires_intact_results_and_ledger(tmp_path):
    def save(path, **fields):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(fields))
        return digest(path)

    ledger = tmp_path / "data" / DEFAULT_LEDGER_RELPATH
    protocol = save(tmp_path / "protocol.json", snapshot="s", first_oos_utc="2026-11-01", funding="unknown")
    common = dict(campaign_id="c", grant_sha256="g", authorizes_orders=False)
    phases = dict(**common, ledger_sha256=save(ledger, trial=1), finished_at="t",
                  failed=0, protocol_sha256=protocol, snapshot="s")
    save(tmp_path / "momentum/complete.json", **phases, trials=0)
    save(tmp_path / "models/complete.json", **phases, trials=1)
    run = tmp_path / "data/research/runs/one"
    claim = dict(**common, record_id="one", operation="screen")
    save(run / "claim.json", **claim)
    result = run / "result.json"
    sha = save(result, campaign=claim, authorizes_orders=False, symbol_y="a", symbol_x="b", p_value=.3)
    save(run / "status.json", trials=1, state="DONE", result_sha256=sha)
    assert observation(tmp_path)["rows"][0]["p_value"] == .3
    save(result, p_value=.001)
    with pytest.raises(ValueError, match="RESULT_MISMATCH"):
        observation(tmp_path)
    save(ledger, trial=2)
    with pytest.raises(ValueError, match="CAMPAIGN_LINEAGE"):
        observation(tmp_path)
