"""Release Evidence Proof — I13 TDD suite (R2-A).

Mechanical proof: in_flight -> authorized only with a fresh, bound,
VERIFIED_NO_FILL_NO_ORDER ReleaseProof. reason is audit-only.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.application.first_live_bootstrap import (
    BootstrapDenied,
    FirstLiveBootstrap,
)
from sigforge.layer5_execution.recovery.release_proof import (
    PROOF_MAX_AGE_SEC,
    ReleaseProofError,
    ReleaseProofService,
    VERDICT_VERIFIED,
    verify_release_proof,
)
from sigforge.persistence.repository import Repository
from tests.conftest import seed_safety_normal


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 8, 6, 6, 0, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)


class VenueStub:
    def __init__(
        self,
        *,
        open_orders: list | None = None,
        position: int = 0,
        fail_open: bool = False,
        fail_position: bool = False,
    ) -> None:
        self.open_orders = open_orders or []
        self.position = position
        self.fail_open = fail_open
        self.fail_position = fail_position

    def fetch_open_orders(self, symbol: str) -> list:
        if self.fail_open:
            raise RuntimeError("venue API timeout/unavailable")
        return list(self.open_orders)

    def fetch_position_size(self, symbol: str):
        if self.fail_position:
            raise RuntimeError("venue position unavailable")
        return self.position


@pytest.fixture
def repo(tmp_path: Path) -> Repository:
    return Repository(tmp_path / "proof.db")


@pytest.fixture
def audit_dir(tmp_path: Path) -> Path:
    return tmp_path / "audit"


@pytest.fixture
def clock() -> Clock:
    return Clock()


def seed_truth(
    repo: Repository,
    symbol: str,
    *,
    truth: bool = True,
    reconciliation: bool = True,
    opens_blocked: bool = False,
    sev1: int = 0,
    recover: int = 0,
    synced: list[str] | None = None,
) -> None:
    repo.set_state(
        "execution_truth_state",
        json.dumps(
            {
                "truth_verified": truth,
                "opens_blocked": opens_blocked,
                "reconciliation_pass": reconciliation,
                "sev1_count": sev1,
                "recover_count": recover,
                "symbols_synced": synced if synced is not None else [symbol],
                "recovery_state": "synced",
                "error": None,
                "updated_at": clock_now_iso(),
            }
        ),
    )


def clock_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_bs(repo: Repository, audit_dir: Path, clock: Clock) -> FirstLiveBootstrap:
    return FirstLiveBootstrap(repo, audit_dir=audit_dir, operator="tester", clock=clock)


def claim_one(repo: Repository, audit_dir: Path, clock: Clock, symbol: str = "SOL/USDT") -> str:
    seed_safety_normal(repo)
    seed_truth(repo, symbol)
    bs = make_bs(repo, audit_dir, clock)
    rec = bs.request(symbol)
    bs.authorize(rec["auth_id"], rec["nonce"], operator="tester")
    assert bs.claim(symbol, correlation_id="corr-1") is not None
    return rec["auth_id"]


def build_proof(
    auth_id: str,
    symbol: str,
    clock: Clock,
    *,
    correlation_id: str | None = "corr-1",
    generated_ago: int = 60,
    valid_sec: int = 120,
    verdict: str = VERDICT_VERIFIED,
    evidence_overrides: dict | None = None,
    **overrides,
) -> dict:
    now = clock()
    evidence = {
        "truth_verified": True,
        "reconciliation_pass": True,
        "opens_blocked": False,
        "local_order_absent": True,
        "local_fill_absent": True,
        "venue_order_absent": True,
        "venue_position_verified": True,
    }
    if evidence_overrides:
        evidence.update(evidence_overrides)
    proof = {
        "verdict": verdict,
        "auth_id": auth_id,
        "symbol": symbol,
        "correlation_id": correlation_id,
        "generated_at": (now - timedelta(seconds=generated_ago)).isoformat(),
        "expires_at": (
            now + timedelta(seconds=valid_sec - generated_ago)
        ).isoformat(),
        "evidence": evidence,
        "error": None,
    }
    proof.update(overrides)
    return proof


def insert_local_order(repo: Repository, symbol: str) -> None:
    with sqlite3.connect(str(repo.db_path)) as conn:
        conn.execute(
            "INSERT INTO oms_orders (order_id, symbol, status, updated_at) "
            "VALUES ('o-1', ?, 'open', 'now')",
            (symbol,),
        )


def insert_local_fill(repo: Repository, symbol: str) -> None:
    with sqlite3.connect(str(repo.db_path)) as conn:
        conn.execute(
            "INSERT INTO execution_fills "
            "(fill_id, symbol, side, amount, price, intent_type, filled_at) "
            "VALUES ('f-1', ?, 'buy', '0.1', '74', 'open_long', 'now')",
            (symbol,),
        )


# ---------------------------------------------------------------------------
# A. ReleaseProofService.build
# ---------------------------------------------------------------------------


def test_build_verified_when_all_clean(repo, audit_dir, clock) -> None:
    seed_truth(repo, "SOL/USDT")
    service = ReleaseProofService(
        repo, VenueStub(), clock=clock, audit_dir=audit_dir
    )
    proof = service.build("auth-1", "SOL/USDT", correlation_id="corr-1")
    assert proof["verdict"] == VERDICT_VERIFIED
    for field in (
        "truth_verified",
        "reconciliation_pass",
        "local_order_absent",
        "local_fill_absent",
        "venue_order_absent",
        "venue_position_verified",
    ):
        assert proof["evidence"][field] is True
    assert proof["evidence"]["opens_blocked"] is False


def test_build_unknown_when_venue_order_exists(repo, audit_dir, clock) -> None:
    seed_truth(repo, "SOL/USDT")
    service = ReleaseProofService(
        repo, VenueStub(open_orders=[{"id": "v1"}]), clock=clock, audit_dir=audit_dir
    )
    proof = service.build("auth-1", "SOL/USDT")
    assert proof["verdict"] == "UNKNOWN"
    assert proof["evidence"]["venue_order_absent"] is False


def test_build_unknown_when_position_nonzero(repo, audit_dir, clock) -> None:
    seed_truth(repo, "SOL/USDT")
    service = ReleaseProofService(
        repo, VenueStub(position=1), clock=clock, audit_dir=audit_dir
    )
    proof = service.build("auth-1", "SOL/USDT")
    assert proof["verdict"] == "UNKNOWN"
    assert proof["evidence"]["venue_position_verified"] is False


def test_build_unknown_when_venue_api_timeout(repo, audit_dir, clock) -> None:
    seed_truth(repo, "SOL/USDT")
    service = ReleaseProofService(
        repo, VenueStub(fail_open=True), clock=clock, audit_dir=audit_dir
    )
    proof = service.build("auth-1", "SOL/USDT")
    assert proof["verdict"] == "UNKNOWN"
    assert "venue open orders unavailable" in (proof["error"] or "")


def test_build_unknown_when_venue_api_unavailable(repo, audit_dir, clock) -> None:
    seed_truth(repo, "SOL/USDT")
    service = ReleaseProofService(
        repo, VenueStub(fail_position=True), clock=clock, audit_dir=audit_dir
    )
    proof = service.build("auth-1", "SOL/USDT")
    assert proof["verdict"] == "UNKNOWN"
    assert "venue position unavailable" in (proof["error"] or "")


def test_build_unknown_when_truth_false(repo, audit_dir, clock) -> None:
    seed_truth(repo, "SOL/USDT", truth=False, opens_blocked=True)
    service = ReleaseProofService(repo, VenueStub(), clock=clock, audit_dir=audit_dir)
    proof = service.build("auth-1", "SOL/USDT")
    assert proof["verdict"] == "UNKNOWN"


def test_build_unknown_when_reconciliation_false(repo, audit_dir, clock) -> None:
    seed_truth(repo, "SOL/USDT", reconciliation=False)
    service = ReleaseProofService(repo, VenueStub(), clock=clock, audit_dir=audit_dir)
    proof = service.build("auth-1", "SOL/USDT")
    assert proof["verdict"] == "UNKNOWN"


def test_build_unknown_when_symbol_not_synced(repo, audit_dir, clock) -> None:
    seed_truth(repo, "SOL/USDT", synced=["XRP/USDT"])
    service = ReleaseProofService(repo, VenueStub(), clock=clock, audit_dir=audit_dir)
    proof = service.build("auth-1", "SOL/USDT")
    assert proof["verdict"] == "UNKNOWN"


def test_build_unknown_when_local_order_exists(repo, audit_dir, clock) -> None:
    seed_truth(repo, "SOL/USDT")
    insert_local_order(repo, "SOL/USDT")
    service = ReleaseProofService(repo, VenueStub(), clock=clock, audit_dir=audit_dir)
    proof = service.build("auth-1", "SOL/USDT")
    assert proof["verdict"] == "UNKNOWN"
    assert proof["evidence"]["local_order_absent"] is False


def test_build_unknown_when_local_fill_exists(repo, audit_dir, clock) -> None:
    seed_truth(repo, "SOL/USDT")
    insert_local_fill(repo, "SOL/USDT")
    service = ReleaseProofService(repo, VenueStub(), clock=clock, audit_dir=audit_dir)
    proof = service.build("auth-1", "SOL/USDT")
    assert proof["verdict"] == "UNKNOWN"
    assert proof["evidence"]["local_fill_absent"] is False


def test_build_unknown_when_no_truth_state(repo, audit_dir, clock) -> None:
    service = ReleaseProofService(repo, VenueStub(), clock=clock, audit_dir=audit_dir)
    proof = service.build("auth-1", "SOL/USDT")
    assert proof["verdict"] == "UNKNOWN"


# ---------------------------------------------------------------------------
# B. verify_release_proof unit checks
# ---------------------------------------------------------------------------


def test_verify_valid_proof(repo, audit_dir, clock) -> None:
    proof = build_proof("auth-1", "SOL/USDT", clock)
    verify_release_proof(
        proof, auth_id="auth-1", symbol="SOL/USDT", correlation_id="corr-1", now=clock()
    )


def test_verify_invalid_verdict(repo, audit_dir, clock) -> None:
    proof = build_proof("auth-1", "SOL/USDT", clock, verdict="UNKNOWN")
    with pytest.raises(ReleaseProofError):
        verify_release_proof(
            proof, auth_id="auth-1", symbol="SOL/USDT", now=clock()
        )


def test_verify_expired(repo, audit_dir, clock) -> None:
    proof = build_proof("auth-1", "SOL/USDT", clock)
    clock.advance(200)
    with pytest.raises(ReleaseProofError):
        verify_release_proof(
            proof, auth_id="auth-1", symbol="SOL/USDT", now=clock()
        )


def test_verify_freshness_over_five_minutes(repo, audit_dir, clock) -> None:
    proof = build_proof("auth-1", "SOL/USDT", clock, valid_sec=PROOF_MAX_AGE_SEC + 60)
    with pytest.raises(ReleaseProofError):
        verify_release_proof(
            proof, auth_id="auth-1", symbol="SOL/USDT", now=clock()
        )


def test_verify_future_generated_at_rejected(repo, audit_dir, clock) -> None:
    """generated_at must not be in the future (clock-skew bounded)."""
    now = clock()
    proof = {
        "verdict": VERDICT_VERIFIED,
        "auth_id": "auth-1",
        "symbol": "SOL/USDT",
        "correlation_id": None,
        "generated_at": (now + timedelta(hours=1)).isoformat(),
        "expires_at": (now + timedelta(hours=1, seconds=120)).isoformat(),
        "evidence": {
            "truth_verified": True,
            "reconciliation_pass": True,
            "opens_blocked": False,
            "local_order_absent": True,
            "local_fill_absent": True,
            "venue_order_absent": True,
            "venue_position_verified": True,
        },
        "error": None,
    }
    with pytest.raises(ReleaseProofError):
        verify_release_proof(
            proof, auth_id="auth-1", symbol="SOL/USDT", now=now
        )


def test_verify_wrong_auth_id(repo, audit_dir, clock) -> None:
    proof = build_proof("auth-1", "SOL/USDT", clock)
    with pytest.raises(ReleaseProofError):
        verify_release_proof(
            proof, auth_id="auth-other", symbol="SOL/USDT", now=clock()
        )


def test_verify_wrong_symbol(repo, audit_dir, clock) -> None:
    proof = build_proof("auth-1", "SOL/USDT", clock)
    with pytest.raises(ReleaseProofError):
        verify_release_proof(
            proof, auth_id="auth-1", symbol="XRP/USDT", now=clock()
        )


def test_verify_wrong_correlation(repo, audit_dir, clock) -> None:
    proof = build_proof("auth-1", "SOL/USDT", clock, correlation_id="corr-1")
    with pytest.raises(ReleaseProofError):
        verify_release_proof(
            proof, auth_id="auth-1", symbol="SOL/USDT", correlation_id="other", now=clock()
        )


def test_verify_missing_evidence_field(repo, audit_dir, clock) -> None:
    proof = build_proof("auth-1", "SOL/USDT", clock)
    del proof["evidence"]["venue_order_absent"]
    with pytest.raises(ReleaseProofError):
        verify_release_proof(
            proof, auth_id="auth-1", symbol="SOL/USDT", now=clock()
        )


def test_verify_false_evidence_denies(repo, audit_dir, clock) -> None:
    for field, value in (
        ("truth_verified", False),
        ("reconciliation_pass", False),
        ("opens_blocked", True),
        ("local_order_absent", False),
        ("local_fill_absent", False),
        ("venue_order_absent", False),
        ("venue_position_verified", False),
    ):
        proof = build_proof(
            "auth-1", "SOL/USDT", clock, evidence_overrides={field: value}
        )
        with pytest.raises(ReleaseProofError):
            verify_release_proof(
                proof, auth_id="auth-1", symbol="SOL/USDT", now=clock()
            )


# ---------------------------------------------------------------------------
# C. first_live_bootstrap.release requires mechanical proof (I13)
# ---------------------------------------------------------------------------


def test_release_valid_proof_allows(repo, audit_dir, clock) -> None:
    auth_id = claim_one(repo, audit_dir, clock)
    bs = make_bs(repo, audit_dir, clock)
    proof = build_proof(auth_id, "SOL/USDT", clock)
    rel = bs.release(auth_id, proof, operator="tester", reason="recovery ok")
    assert rel["status"] == "authorized"
    assert rel["release_reason"] == "recovery ok"


def test_release_reason_only_denied(repo, audit_dir, clock) -> None:
    auth_id = claim_one(repo, audit_dir, clock)
    bs = make_bs(repo, audit_dir, clock)
    with pytest.raises(BootstrapDenied):
        bs.release(auth_id, None, operator="tester", reason="no proof")
    assert bs.status()["status"] == "in_flight"


def test_release_expired_proof_denied(repo, audit_dir, clock) -> None:
    auth_id = claim_one(repo, audit_dir, clock)
    bs = make_bs(repo, audit_dir, clock)
    proof = build_proof(auth_id, "SOL/USDT", clock)
    clock.advance(200)
    with pytest.raises(BootstrapDenied):
        bs.release(auth_id, proof, operator="tester")
    assert bs.status()["status"] == "in_flight"


def test_release_freshness_over_five_minutes_denied(repo, audit_dir, clock) -> None:
    auth_id = claim_one(repo, audit_dir, clock)
    bs = make_bs(repo, audit_dir, clock)
    proof = build_proof(auth_id, "SOL/USDT", clock, valid_sec=PROOF_MAX_AGE_SEC + 60)
    with pytest.raises(BootstrapDenied):
        bs.release(auth_id, proof, operator="tester")
    assert bs.status()["status"] == "in_flight"


def test_release_wrong_auth_id_denied(repo, audit_dir, clock) -> None:
    auth_id = claim_one(repo, audit_dir, clock)
    bs = make_bs(repo, audit_dir, clock)
    proof = build_proof("auth-other", "SOL/USDT", clock)
    with pytest.raises(BootstrapDenied):
        bs.release(auth_id, proof, operator="tester")
    assert bs.status()["status"] == "in_flight"


def test_release_wrong_symbol_denied(repo, audit_dir, clock) -> None:
    auth_id = claim_one(repo, audit_dir, clock)
    bs = make_bs(repo, audit_dir, clock)
    proof = build_proof(auth_id, "XRP/USDT", clock)
    with pytest.raises(BootstrapDenied):
        bs.release(auth_id, proof, operator="tester")
    assert bs.status()["status"] == "in_flight"


def test_release_wrong_correlation_denied(repo, audit_dir, clock) -> None:
    auth_id = claim_one(repo, audit_dir, clock)
    bs = make_bs(repo, audit_dir, clock)
    proof = build_proof(auth_id, "SOL/USDT", clock, correlation_id="other-corr")
    with pytest.raises(BootstrapDenied):
        bs.release(auth_id, proof, operator="tester")
    assert bs.status()["status"] == "in_flight"


def test_release_unknown_verdict_denied(repo, audit_dir, clock) -> None:
    auth_id = claim_one(repo, audit_dir, clock)
    bs = make_bs(repo, audit_dir, clock)
    proof = build_proof(auth_id, "SOL/USDT", clock, verdict="UNKNOWN")
    with pytest.raises(BootstrapDenied):
        bs.release(auth_id, proof, operator="tester")
    assert bs.status()["status"] == "in_flight"


def test_release_missing_evidence_denied(repo, audit_dir, clock) -> None:
    auth_id = claim_one(repo, audit_dir, clock)
    bs = make_bs(repo, audit_dir, clock)
    proof = build_proof(auth_id, "SOL/USDT", clock)
    del proof["evidence"]["local_order_absent"]
    with pytest.raises(BootstrapDenied):
        bs.release(auth_id, proof, operator="tester")
    assert bs.status()["status"] == "in_flight"


def test_release_false_evidence_denied(repo, audit_dir, clock) -> None:
    auth_id = claim_one(repo, audit_dir, clock)
    bs = make_bs(repo, audit_dir, clock)
    proof = build_proof(
        auth_id, "SOL/USDT", clock, evidence_overrides={"truth_verified": False}
    )
    with pytest.raises(BootstrapDenied):
        bs.release(auth_id, proof, operator="tester")
    assert bs.status()["status"] == "in_flight"


def test_release_denied_keeps_in_flight_through_all_denials(
    repo, audit_dir, clock
) -> None:
    auth_id = claim_one(repo, audit_dir, clock)
    bs = make_bs(repo, audit_dir, clock)
    bad_proofs = [
        None,
        build_proof(auth_id, "SOL/USDT", clock, verdict="UNKNOWN"),
        build_proof("auth-x", "SOL/USDT", clock),
        build_proof(auth_id, "XRP/USDT", clock),
        build_proof(auth_id, "SOL/USDT", clock, correlation_id="nope"),
    ]
    for proof in bad_proofs:
        with pytest.raises(BootstrapDenied):
            bs.release(auth_id, proof, operator="tester")
        assert bs.status()["status"] == "in_flight"
