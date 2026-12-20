"""No market data needed. The audit matrix is neither a selector nor an authorization."""
from pathlib import Path

import pytest

from scripts.research import assess_mapt_readiness as q


def test_all_uses_distinguish_inputs_from_approval():
    z = q.assess()
    assert len(z["models"]) == 11
    assert z["verification"] == "ARCHIVED_SUMMARY_ONLY"
    assert not z["authorizes_orders"] and not z["returns_computed"] and not z["execution_authorized"]
    for row in z["models"].values():
        assert set(row) == {"factor_statistics", "gross_prediction", "economic_replay",
                            "risk_validation", "strategy_research", "production_certification"}
        for cell in row.values():
            assert cell["data"] in {"CONDITIONAL_INPUTS_ONLY", "BLOCKED", "NOT_APPLICABLE"}
            assert cell["authorization"] in {"NOT_APPROVED", "NOT_APPLICABLE", "NO_PRODUCTION_AUTHORITY"}
            assert cell["research"] == "NOT_RUN"
            assert not (set(cell["missing"]) & set(z["verified_inputs"]))
        assert row["strategy_research"]["data"] == "BLOCKED"
        assert row["production_certification"]["authorization"] == "NO_PRODUCTION_AUTHORITY"


def test_costs_and_advanced_data_block_only_their_consumers():
    rows = q.assess()["models"]
    for key in ("A00", "A01", "A02", "A03"):
        r = rows[key]
        assert r["factor_statistics"]["data"] == "CONDITIONAL_INPUTS_ONLY"
        for field in ("taker_base", "sectors", "daily_seals", "net_labels", "tail_power"):
            assert all(field not in v["requires"] for v in r.values())
        assert "historical_fees" not in r["gross_prediction"]["requires"]
        assert {"membership", "bar_vintage", "tradability", "gross_labels"} <= set(r["gross_prediction"]["missing"])
        assert {"historical_fees", "historical_rules", "calendar", "margin", "execution_costs"} <= set(
            r["economic_replay"]["missing"])
        assert "historical_fees" in r["production_certification"]["missing"]
    assert "daily_seals" in rows["A04"]["factor_statistics"]["missing"]
    assert "sectors" in rows["A06"]["factor_statistics"]["missing"]
    assert "taker_base" in rows["A06"]["factor_statistics"]["requires"]
    assert "taker_base" not in rows["A06"]["factor_statistics"]["missing"]
    assert "tail_power" in rows["R03"]["risk_validation"]["missing"]
    assert "historical_fees" not in rows["R03"]["risk_validation"]["requires"]
    assert "net_labels" in rows["A11"]["economic_replay"]["missing"]
    assert "net_labels" not in rows["A11"]["gross_prediction"]["requires"]
    assert "paired_sleeves" in rows["A13"]["strategy_research"]["missing"]


def test_missing_or_untrusted_inputs_cannot_generate_live_qualification(tmp_path):
    with pytest.raises((OSError, ValueError)):
        q.assess(tmp_path)
    body = q.AUDIT.read_bytes()
    assert q.summary(body.replace(b"\n", b"\r\n"))["scope"] == q.src.REVIEW_SHA
    for bad in (body.replace(b"BLOCKED", b"PASS"), body.replace(b"10656000", b"10656001"), b"{}"):
        with pytest.raises(ValueError):
            q.summary(bad)
    path = tmp_path / "test"
    path.write_bytes(b"abc")
    sha = q.src.sha(b"abc")
    assert q.checked(tmp_path, "test", sha) == b"abc"
    for key in ("test", "../test", str(Path.cwd() / "AGENTS.md")):
        with pytest.raises(ValueError):
            q.checked(tmp_path, key, "0" * 64)
