from sigforge.contracts.adapters import build_policy_partial
from sigforge.contracts.execution import RiskCheckResult
from sigforge.contracts.policy import RiskVerdict


def test_policy_partial_rejects_empty_stub_allow():
    verdict = build_policy_partial(
        intent_id="intent-1",
        risk_pre=None,
        approval_status="not_required",
    )

    assert verdict.allowed is False
    assert verdict.risk_pre is None


def test_policy_partial_requires_risk_pass_for_allowed():
    failed = build_policy_partial(
        intent_id="intent-1",
        risk_pre=RiskCheckResult(
            passed=False,
            reasons=["daily_loss_limit"],
            phase="pre",
        ),
        approval_status="confirmed",
    )
    passed = build_policy_partial(
        intent_id="intent-2",
        risk_pre=RiskCheckResult(passed=True, phase="pre"),
        approval_status="confirmed",
    )

    assert failed.allowed is False
    assert failed.risk_pre is not None
    assert failed.risk_pre.reason_codes == ["daily_loss_limit"]
    assert passed.allowed is True


def test_policy_partial_requires_approval_to_allow():
    risk = RiskCheckResult(passed=True, phase="pre")

    assert build_policy_partial("intent-1", risk, "pending").allowed is False
    assert build_policy_partial("intent-1", risk, "rejected").allowed is False
    assert build_policy_partial("intent-1", risk, "expired").allowed is False
    assert build_policy_partial("intent-1", risk, "confirmed").allowed is True
    assert build_policy_partial("intent-1", risk, "not_required").allowed is True


def test_policy_partial_does_not_allow_post_risk_as_pre_evidence():
    verdict = build_policy_partial(
        intent_id="intent-1",
        risk_pre=RiskVerdict(stage="POST", passed=True),
        approval_status="confirmed",
    )

    assert verdict.allowed is False
