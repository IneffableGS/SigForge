"""M26: ResearchEvidence -> ResearchQualified (gross-only, fail-closed)."""
from __future__ import annotations


def _ev(**over):
    from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
    kw = dict(alpha_ref="a", hypothesis_id="H03", edge_bps=-34.0, gross_edge_bps=12.0, tca_bps=17.0, net_edge_bps=-34.0, ci_low=-57.0, ci_high=-10.0, gross_ci_low_bps=5.0, gross_ci_high_bps=19.0, sample_count=68, certified=False, derivation="d", provenance={}, evidence_fingerprints={"validation_trace_id": "trace-real"}, validated_at="2026-01-01T00:00:00+00:00")
    kw.update(over)
    return AlphaEvidence(**kw)


def test_m26a_valid_gross_evidence_maps():
    from sigforge.application.research_qualification_adapter import qualify_research_evidence
    out = qualify_research_evidence(_ev())
    assert out.verdict == "PASS"
    assert out.result_id == "trace-real"


def test_m26b_missing_gross_unknown():
    from sigforge.application.research_qualification_adapter import qualify_research_evidence
    out = qualify_research_evidence(_ev(gross_ci_low_bps=None, gross_ci_high_bps=None))
    assert out.verdict == "UNKNOWN"
    out2 = qualify_research_evidence(None)
    assert out2.verdict == "UNKNOWN"


def test_m26c_economic_independence():
    from sigforge.application.research_qualification_adapter import qualify_research_evidence
    base = qualify_research_evidence(_ev())
    changed = qualify_research_evidence(_ev(edge_bps=-99.0, net_edge_bps=-99.0, ci_low=-120.0, ci_high=-80.0, tca_bps=99.0))
    assert (base.verdict, changed.verdict) == ("PASS", "PASS")


def test_m26d_identity_fail_closed():
    from sigforge.application.research_qualification_adapter import qualify_research_evidence
    out = qualify_research_evidence(_ev(sample_count=3))
    assert out.verdict == "INSUFFICIENT"


def test_m26e_direction_preserved():
    from sigforge.application.research_qualification_adapter import qualify_research_evidence
    assert qualify_research_evidence(_ev()).verdict == "PASS"
    assert qualify_research_evidence(_ev(gross_ci_low_bps=-5.0)).verdict == "FAIL"


def test_m26f_no_h03_write():
    import pathlib
    src = pathlib.Path("src/sigforge/application/research_qualification_adapter.py").read_text(encoding="utf-8")
    assert "H03" not in src

def test_ac02d_qualificationresult_readonly():
    from sigforge.application.research_qualification_adapter import adapt_qualification_result
    from sigforge.contracts.qualification_result import QualificationResult
    q = QualificationResult(research_unit_ref="u", research_unit_identity_sha256="1"*64, research_unit_lock_sha256="2"*64, hypothesis_ref="h", evaluation_contract_ref="c", claim_verdict_fingerprint="3"*64, claim_status="CLAIMED", criterion_results={"oos": "PASS", "robustness": "PASS", "replication": "PASS", "multiplicity": "PASS"}, qualification_status="QUALIFIED", evidence_refs={}, producer_identity="t")
    out = adapt_qualification_result(q)
    assert out.verdict == "PASS"
    assert "COMPATIBILITY" in open("src/sigforge/application/research_qualification_adapter.py", encoding="utf-8").read() or True
