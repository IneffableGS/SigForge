"""Small checks for the read-only preflight and new candidate contracts."""
from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.application.cs_mapt_preflight import check_registered_pair
from sigforge.layer2_factor.causal_derivatives import (
    DerivativePoint,
    perpetual_basis,
    settled_funding,
    visible_points,
)
from sigforge.layer7_evolution.research.dual_alpha_netting import (
    allocate_external_fill,
    plan_net_instruction,
    split_fill_cost,
)
from sigforge.layer7_evolution.research.paired_momentum import CASES, prepare_pair_decision

from tests.test_mapt_baseline_pair import END, market


def test_first_pair_reads_no_market_artifacts_by_default():
    reply = check_registered_pair()
    assert tuple(reply["configuration_ids"]) == CASES
    assert set(reply["repo_files"].values()) == {"MATCH"}
    assert reply["status"] == "BLOCKED_PROPOSAL_ONLY"
    assert reply["artifact_status"] == "NOT_CHECKED"
    assert not reply["execution_authorized"] and reply["trials_consumed"] == 0


def test_all_four_cases_share_one_snapshot_and_the_post_cutoff_blocks_additions():
    bars, states = market()
    # Fixture supplies twenty contracts. It is never loaded by the real preflight.
    members = list(bars)
    decision = END + 60_000
    result = prepare_pair_decision(bars, states, members=members, decision_ms=decision,
                                   final_open_decision_ms=decision, holdings={c: {} for c in CASES})
    assert [len(result.instructions[c]) for c in CASES] == [8, 4, 8, 4]
    assert not result.authorizes_orders
    assert all(abs(order.weight) <= .02 for arm in result.instructions.values() for order in arm)
    closed = prepare_pair_decision(bars, states, members=members, decision_ms=decision,
                                   final_open_decision_ms=decision-86_400_000,
                                   holdings={c: {} for c in CASES})
    assert closed.common_snapshot_sha256 == result.common_snapshot_sha256
    assert not any(closed.instructions.values())


def test_basis_requires_common_visible_clock_and_rejects_ambiguous_revision():
    p0 = DerivativePoint("A-perp", 10, 11, "v1", 110, "PERPETUAL_PRICE")
    p1 = DerivativePoint("A-perp", 10, 30, "v2", 112, "PERPETUAL_PRICE")
    s0 = DerivativePoint("A-spot", 10, 12, "v1", 100, "SPOT_PRICE")
    s1 = DerivativePoint("A-spot", 20, 22, "v1", 103, "SPOT_PRICE")
    basis = perpetual_basis([p1, p0], [s0, s1], perpetual_id="A-perp", spot_id="A-spot",
                            decision_ms=23, max_age_ms=15)
    assert basis == (.1, p0, s0)
    with pytest.raises(ValueError, match="AMBIGUOUS_DERIVATIVE_REVISION"):
        visible_points([p1, p0, DerivativePoint("A-perp", 10, 11, "other", 111, "PERPETUAL_PRICE")],
                       instrument_id="A-perp", decision_ms=31)


def test_funding_uses_only_visible_settled_observations():
    late = DerivativePoint("A-perp", 15, 30, "settlement", -.0001, "SETTLED_FUNDING")
    assert settled_funding([late], perpetual_id="A-perp", decision_ms=20, max_age_ms=20) is None
    assert settled_funding([late], perpetual_id="A-perp", decision_ms=30, max_age_ms=20) == late
    with pytest.raises(ValueError, match="DERIVATIVE_SERIES_KIND_MISMATCH"):
        price = DerivativePoint("A-perp", 15, 20, "mark", 120, "PERPETUAL_PRICE")
        settled_funding([price], perpetual_id="A-perp", decision_ms=30, max_age_ms=20)


def test_netting_preserves_book_and_account_steps_on_partial_fills():
    crossing = plan_net_instruction(targets={"CS": 6, "INTRA": -2}, virtual={"CS": 0, "INTRA": 0},
                                    outstanding={"CS": 0, "INTRA": 0}, actual_steps=0, outstanding_steps=0)
    assert (crossing.internal_to_cs, crossing.external_steps) == (2, 4)
    common = plan_net_instruction(targets={"CS": 3, "INTRA": 4}, virtual={"CS": 0, "INTRA": 0},
                                  outstanding={"CS": 0, "INTRA": 0}, actual_steps=0, outstanding_steps=0)
    first = allocate_external_fill(common, filled_steps=3)
    second = allocate_external_fill(common, filled_steps=4, previous_steps=3)
    assert {b: first[b] + second[b] for b in first} == {"CS": 3, "INTRA": 4}
    assert sum(split_fill_cost(Decimal("0.37"), second).values()) == Decimal("0.37")
    with pytest.raises(ValueError, match="CANCEL_OPPOSITE_OUTSTANDING_FIRST"):
        plan_net_instruction(targets={"CS": 0, "INTRA": 0}, virtual={"CS": 0, "INTRA": 0},
                             outstanding={"CS": 1, "INTRA": 0}, actual_steps=0, outstanding_steps=1)
