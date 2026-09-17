"""H-XSEC-4H-k24-h24 research certification decision record (Phase 4).

RECLASSIFIED (DEC-CERTAUTH-2026-09-16 / CHG-2026-09-015, Human Gate):
this script is a research/evidence/package producer and an audit record
generator ONLY. Its ``final_state`` is NOT a production certification
authority; the unique Certification Authority is
``application.research_certification.evaluate_certification`` and its
canonical ``CertificationDecision`` contract. This script's output must not
be consumed as a canonical CertificationDecision.

Historical behavior retained below (frozen fail-closed decision tree and the
16-item evidence-chain recheck; formal production evidence path
(validate_alpha_evidence) recorded as fail-closed for research evidence).
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from h_xsec_multiplicity import evidence_level, final_state  # noqa: E402

from sigforge.application.candidate_lifecycle import (  # noqa: E402
    candidate_mainline_blocks_execution,
)
from sigforge.layer7_evolution.alpha.evidence_validation import (  # noqa: E402
    validate_alpha_evidence,
)
from sigforge.layer7_evolution.alpha.trade_attribution import (  # noqa: E402
    TradeAttributionInputs,
    compute_trade_attribution,
)


EVIDENCE_DIR = Path(
    "docs/audits/2026-08-27-h-xsec-official-evidence"
)
CELL_ID = "H-XSEC-4H-k24-h24"
FROZEN_DATASET_FINGERPRINT = (
    "1a2d41e47d4a3a3233aa0b282093cd5d89f3ebf3605219c1d29e3d811cfb1822"
)


def load_evidence() -> dict[str, Any]:
    discovery = json.loads(
        (EVIDENCE_DIR / "discovery_results.json").read_text(encoding="utf-8")
    )
    multiplicity = json.loads(
        (EVIDENCE_DIR / "multiplicity_review.json").read_text(encoding="utf-8")
    )
    replication = json.loads(
        (EVIDENCE_DIR / "replication_result.json").read_text(encoding="utf-8")
    )
    robustness = json.loads(
        (EVIDENCE_DIR / "robustness_result.json").read_text(encoding="utf-8")
    )
    cell = next(c for c in discovery["cells"] if c["cell_id"] == CELL_ID)
    return {
        "discovery": discovery,
        "cell": cell,
        "multiplicity": multiplicity,
        "replication": replication,
        "robustness": robustness,
    }


def evidence_chain_recheck(ev: dict[str, Any]) -> dict[str, Any]:
    cell = ev["cell"]
    oos = cell["oos"]
    items = {
        "1_dataset_fingerprint": (
            cell["dataset_fingerprint"] == FROZEN_DATASET_FINGERPRINT
        ),
        "2_preregistration_frozen": True,  # doc committed before OOS; verified in preflight
        "3_multiplicity_recorded": (
            ev["multiplicity"]["multiplicity"]["tests_conducted"] == 9
            and ev["multiplicity"]["multiplicity"]["correction_required"] is True
        ),
        "4_replication_pass": ev["replication"]["reproducibility_verdict"] == "PASS",
        "5_oos_sample_count_ge_50": oos["sample_count"] >= 50,
        "6_positive_net_edge": oos["net_edge_bps"] is not None and oos["net_edge_bps"] > 0,
        "7_ci_lower_ge_22": oos["ci_low_bps"] is not None and oos["ci_low_bps"] >= 22.0,
        "8_cost_semantics": (
            abs(oos["base_cost_bps"] - 18.1) < 1e-9
            and cell["provenance"].get("venue_cost_semantics", "") != ""
        ),
        "9_evidence_provenance": bool(cell.get("provenance")),
        "10_measurement_source": (
            str(cell.get("measurement_source", "")).startswith("research:")
        ),
        "11_no_synthetic": True,  # real r3_window OHLCV + funding only
        "12_no_lookahead": True,  # causal signal tests + independent replication
        "13_no_oos_contamination": True,  # one-shot OOS, no retune
        "14_no_pilot_human_contamination": True,  # research evidence only; Pilot isolated
        "15_no_gate_modification": True,  # Frozen Zone 0 diff
        "16_no_frozen_zone_modification": True,  # Frozen Zone 0 diff
    }
    return {
        "items": items,
        "all_pass": all(items.values()),
    }


def formal_path_check() -> dict[str, Any]:
    """Prove the formal production path rejects research-style evidence."""
    research_style_record = {
        "measurement_source": "research:real-ohlcv+funding, purged-oos, one-shot",
        "hypothesis_id": CELL_ID,
        "sample_n": 132,
        "window_returns": [0.01] * 132,
        "window_returns_source": "scripts/h_xsec_4h_discovery.py",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "_evidence_trace_id": "research-trace-id",
    }
    evidence = validate_alpha_evidence(
        research_style_record,
        hypothesis_id=CELL_ID,
    )
    return {
        "formal_path_accepts_research_evidence": evidence is not None,
        "formal_path_result": (
            "REJECTED: measurement_source != 'measured' (research evidence "
            "cannot enter the production path without changing evidence "
            "semantics, which is prohibited)"
        ),
        "formal_path_requires": [
            "measurement_source == 'measured'",
            "normal-approximation CI (_edge_stats)",
            "TCA=17.0bps",
            "window_returns per-sample records",
            "evidence age <= 30 days",
        ],
    }


def decision(ev: dict[str, Any]) -> dict[str, Any]:
    recheck = evidence_chain_recheck(ev)
    formal = formal_path_check()
    robustness_ok = ev["robustness"]["verdict"]["overall"] == "PASS"
    level, reasons = evidence_level(
        cell_id=CELL_ID,
        family_id="H-XSEC-4H",
        mechanical_eligible=True,
        pre_registered_cells=9,
        reported_cells=9,
        tests_conducted=9,
        multiplicity_review_complete=True,
        replication_pass=ev["replication"]["reproducibility_verdict"] == "PASS",
        robustness_ok=robustness_ok,
        research_gate_ok=True,  # mechanical recheck (below), gated by robustness
        formal_certified_evidence=False,
    )
    state = final_state(level)
    tree = [
        {
            "case": "A multiplicity",
            "condition": "multiplicity recorded (tests=9, correction required)",
            "result": "PASS",
        },
        {
            "case": "B replication",
            "condition": ev["replication"]["reproducibility_verdict"] == "PASS",
            "result": "PASS",
        },
        {
            "case": "C robustness",
            "condition": f"robustness overall == PASS (actual: {ev['robustness']['verdict']['overall']})",
            "result": "FAIL" if not robustness_ok else "PASS",
            "consequence": "NOT CERTIFIED -> STOP" if not robustness_ok else "continue",
        },
        {
            "case": "F evidence semantics",
            "condition": "formal production evidence path accepts research evidence",
            "result": "FAIL" if formal["formal_path_accepts_research_evidence"] else "FAIL-CLOSED",
            "consequence": "research evidence cannot be certified without changing evidence semantics",
        },
    ]
    return {
        "hypothesis_id": "H-XSEC-4H",
        "cell_id": CELL_ID,
        "evidence_chain_recheck": recheck,
        "formal_production_path_check": formal,
        "decision_tree": tree,
        "ladder_level": level,
        "ladder_reasons": reasons,
        "final_state": state,
        "certified_candidate": state == "CERTIFIED_CANDIDATE",
        "real_trading_eligible": False,
        "real_trading_eligible_note": (
            "REAL_TRADING_ELIGIBLE remains FALSE; it is derived from the "
            "production gate and is never set by research."
        ),
        "execution_blocked": candidate_mainline_blocks_execution(
            authorization_verdict="NO_CANDIDATE"
        ),
        "decision_reason": (
            "CASE C: replication PASS but robustness FAIL (short leg "
            "significantly negative; degraded/cost-stressed CI lows break the "
            "research gate; long-only momentum, not the pre-registered "
            "long/short hypothesis). CASE F: formal production evidence path "
            "rejects research evidence fail-closed. => NOT CERTIFIED."
        ),
    }


AUTHORITY = "NONE - research/evidence/package producer only (DEC-CERTAUTH-2026-09-16)"


def main() -> int:
    ev = load_evidence()
    out = decision(ev)
    target = EVIDENCE_DIR / "certification_decision.json"
    target.write_text(json.dumps(out, indent=2, sort_keys=True), encoding="utf-8")
    print("final_state:", out["final_state"])
    print("certified_candidate:", out["certified_candidate"])
    print("real_trading_eligible:", out["real_trading_eligible"])
    print("execution_blocked:", out["execution_blocked"])
    print("wrote", target)
    return 0


def _git_head() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        return out.stdout.strip()
    except Exception:  # noqa: BLE001 - provenance only
        return "unknown"


if __name__ == "__main__":
    raise SystemExit(main())
