"""Draft consistency only. Never load market data, dispatch or approve a trial."""
import hashlib
import json
from datetime import date
from pathlib import Path

from scripts.research import assess_mapt_readiness as q
from sigforge.layer2_factor.multiscale import VERSION
from sigforge.layer2_factor.multiscale_research import MIN_ASSETS
from sigforge.layer7_evolution.research.holding_contract import HORIZONS
from sigforge.layer7_evolution.research.planned_risk import RiskBudget

ROOT = Path(__file__).resolve().parents[1]
PROPOSAL = ROOT / "config/research/cs_mapt_first_pair.json"


def document(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def test_archived_candidate_has_no_implicit_run_or_approval():
    from sigforge.application.research_authoring import spec_sha256

    p = document(PROPOSAL)
    assert digest(PROPOSAL) == "0227d2113e338b0e0eda051eaedb33883e7b596d49be05dfc188b5a769a5c434"
    assert spec_sha256(p) == "7b9e15f95e2d3f2e0aad2866c5738f64f32f07bd1fb97fbfd8e35ecf89c30f40"
    assert p["experiment_id"] == "CS-MAPT-PAIR-20261220-01"
    assert p["stage"] == "BLOCKED_PROPOSAL_ONLY" and p["approval"] == "NOT_SUBMITTED"
    assert not any(p[k] for k in ("execution_authorized", "authorizes_orders", "holdout", "search"))
    assert p["record_id"] is p["run_id"] is p["approved_spec_sha256"] is None
    assert p["governance"]["gate"] == "HG-RESEARCH-AUTHORING-1111"
    assert p["budget"]["max_paired_attempts_after_approval"] == 1
    assert p["budget"]["retries"] == p["budget"]["consumed"] == 0
    assert p["budget"]["alpha_configurations"] == 4 and p["budget"]["risk_configurations"] == 1
    assert all(not v for v in p["missing_bindings"].values())
    assert {"pit", "calendar", "rules", "fees", "execution", "adapter"} <= p["missing_bindings"].keys()
    assert p["bindings"]["summary_sha256"] == digest(q.AUDIT) == q.AUDIT_SHA
    assert p["bindings"]["parent_sha256"] == digest(ROOT / p["bindings"]["parent_file"])
    matrix = ROOT / p["bindings"]["matrix_file"]
    assert digest(matrix) == p["bindings"]["matrix_sha256"]
    assert document(matrix)["input_sha256"] == p["bindings"]["summary_sha256"]
    assert document(matrix)["approved_trials"] == 0 and not document(matrix)["execution_authorized"]
    for path, expected in p["bindings"]["components_lf_sha256"].items():
        assert digest(ROOT / path) == expected
    assert {k: v["sha256"] for k, v in document(q.AUDIT)["artifacts"].items()} == p["bindings"]["artifacts"]


def test_proposal_uses_same_dates_risk_and_math_and_cannot_relax_legacy_limits():
    p = document(PROPOSAL)
    parent = document(ROOT / p["bindings"]["parent_file"])
    assert p["periods"]["window"] == parent["data"]["window_utc"]
    assert p["periods"]["warmup_price_only"] == parent["data"]["feature_warmup_price_only_utc"]
    assert p["periods"]["folds"] == parent["validation"]["cs"]["folds"]
    prev = None
    for f in p["periods"]["folds"]:
        a, b, c, d, e, g = [date.fromisoformat(day) for k in ("train", "validation", "evaluation") for day in f[k]]
        assert (b-a).days >= 180 and (d-c).days == (g-e).days == 30
        assert (c-b).days >= 7 and (e-d).days >= 7 and (prev is None or prev == e)
        prev = g
    assert len(p["periods"]["folds"]) == 3
    assert p["model"]["version"] == VERSION
    assert p["model"]["lookback_hours"] == 120 and p["model"]["rebalance_hours"] == 24
    assert p["model"]["activation"] == ["A00", "A02", "R00"]
    assert p["model"]["entry"] == parent["factors"]["entry"] == 0.20
    assert p["model"]["retain"] == parent["factors"]["retain"] == 0.35
    assert p["model"]["holding_hours"] == max(HORIZONS["CS"]) == 168
    assert p["model"]["weighting"] == "equal" and not any(p["model"]["extensions"].values())
    risk = RiskBudget(**p["risk"]["budget"])
    assert p["pool"]["slots"] == risk.max_positions == 8 < MIN_ASSETS
    assert risk.trade_loss == parent["risk"]["plan_per_order"] and risk.max_loss == parent["risk"]["plan_portfolio"]
    assert p["inference"]["min_ic_assets"] == MIN_ASSETS
    assert p["inference"]["seed"] == 20261218 and p["inference"]["draws"] == 2000
    assert p["inference"]["block_days"] == [8, 12, 15]
    assert p["execution"]["delay_minutes"] == [1, 2]
    assert p["execution"]["funding_substitutions"] is False
    assert p["execution"]["fee_schedule"] == "VERIFIED_HISTORIC_TAKER_ONLY"
    assert p["execution"]["cost_scales"] == parent["execution"]["cost_scales"]
    assert p["stopping"]["next_requires"] == "OWNER_REVIEW_AFTER_FORMAL_RESULT"
    first, end = map(date.fromisoformat, p["periods"]["assessment_utc"])
    assert first.isoformat() == p["periods"]["folds"][0]["evaluation"][0] and end == prev
    assert (end-first).days == p["periods"]["evaluation_days"] == 90
    last = date.fromisoformat(p["periods"]["last_open_decision_utc"][:10])
    assert (end-last).days == 8
    assert p["periods"]["last_receipt_utc"] == f"{end}T00:00:00Z"
    assert p["budget"]["plan"] == [f"{m}-D{d}" for d in p["execution"]["delay_minutes"]
                                   for m in ("A00-LO", "A02-LS")]
    assert p["model"]["gross_scalar"] == .08 and p["execution"]["participation"] == .01
    assert p["execution"]["slippage_proxy_bps_per_side"] == 3.5 and len(p["inference"]["primary"]) == 3
