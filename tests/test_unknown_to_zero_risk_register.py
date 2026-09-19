"""UNKNOWN -> ZERO known-risk register (HG-11 sprint record).

The Decision Pack found existing ``... or 0`` paths inside the FROZEN ZONE that
can turn an UNKNOWN cost/fill value into zero. This sprint is not authorized to
change those files, so the risk is *registered* here instead of fixed:

* each entry names the file, a distinctive code pattern and the risk;
* the test fails if a registered pattern disappears (the registry is stale and
  must be re-audited) or if the file disappears;
* the same test proves the NEW HG-11 cost modules never turn UNKNOWN into zero.

This file is a test-only record. It is not a product capability and it claims no
fix: every entry still requires its own Human Gate (Frozen Zone).
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from sigforge.application.benchmark_truth import (
    STATUS_UNKNOWN as SLIPPAGE_UNKNOWN,
    execution_slippage_bps,
)
from sigforge.application.cost_provenance import (
    REASON_COMPONENT_UNKNOWN,
    CostComponentProvenance,
    evaluate_certification_cost_provenance,
)
from sigforge.application.cost_semantics import SOURCE_EXECUTION_TRUTH
from sigforge.application.funding_truth import (
    STATUS_UNKNOWN as FUNDING_UNKNOWN,
    attribute_lifecycle_funding,
)
from sigforge.application.sample_cost_eligibility import (
    STATUS_UNKNOWN as ELIGIBILITY_UNKNOWN,
    evaluate_sample_cost_eligibility,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

#: (relative path, distinctive pattern, risk description)
KNOWN_UNKNOWN_TO_ZERO_PATHS: tuple[tuple[str, str, str], ...] = (
    (
        "src/sigforge/layer5_execution/bridge/fill_ingest.py",
        'Decimal(str(fill.get("fee_usdt") or 0))',
        "NULL fee is treated as zero when projecting paper/ledger PnL",
    ),
    (
        "src/sigforge/layer5_execution/bridge/fill_ingest.py",
        'float(fill.get("slippage_bps") or 0) + fee_bps',
        "NULL fee + NULL slippage are treated as zero cost in the alpha_bps projection",
    ),
    (
        "src/sigforge/layer5_execution/pipeline.py",
        "fee_usdt=0.0,",
        "paper bridge writes a fabricated zero fee into the bridge fill store",
    ),
    (
        "src/sigforge/layer5_execution/pipeline.py",
        "slippage_bps=0.0,",
        "paper bridge writes a fabricated zero slippage into the bridge fill store",
    ),
    (
        "src/sigforge/layer5_execution/exchange/binance.py",
        'pos.get("positionAmt") or pos.get("amount") or 0',
        "a missing venue position field becomes size 0 and feeds reconciliation",
    ),
    (
        "src/sigforge/layer5_execution/truth/startup.py",
        'str(fill.get("amount") or 0)',
        "reconciliation input zero-fills an unknown venue fill amount",
    ),
    (
        "src/sigforge/layer5_execution/recovery/fill_recovery.py",
        'Decimal(str(fill.get("amount") or 0))',
        "recovery may persist a zero-filled fill amount/price",
    ),
)


def test_register_entries_are_complete_and_still_present() -> None:
    assert KNOWN_UNKNOWN_TO_ZERO_PATHS, "the register must not be empty"
    for relative, pattern, risk in KNOWN_UNKNOWN_TO_ZERO_PATHS:
        path = REPO_ROOT / relative
        assert path.is_file(), f"registered file disappeared: {relative}"
        text = path.read_text(encoding="utf-8")
        assert pattern in text, (
            f"registered risk pattern disappeared from {relative}: {pattern!r} -"
            " re-audit the register (the line changed or was fixed)"
        )
        assert risk.strip()
        assert relative.startswith("src/sigforge/layer5_execution/"), (
            "this register only documents FROZEN ZONE paths"
        )


def test_register_targets_are_frozen_zone_and_need_a_human_gate() -> None:
    frozen = (
        "src/sigforge/layer5_execution/",
        "src/sigforge/core/config/binance_env.py",
        "src/sigforge/core/secrets/",
        "src/sigforge/application/live_preflight.py",
        "config/small_live/",
        "config/soak_demo/",
    )
    for relative, _pattern, _risk in KNOWN_UNKNOWN_TO_ZERO_PATHS:
        assert relative.startswith(frozen), relative


def test_new_hg11_modules_never_turn_unknown_into_zero() -> None:
    funding = attribute_lifecycle_funding(
        symbol="BTC/USDT",
        venue="binance_usdm",
        entry_ts_utc="2026-09-19T00:00:00.000000Z",
        exit_ts_utc="2026-09-19T06:00:00.000000Z",
        source=None,
    )
    assert funding.status == FUNDING_UNKNOWN
    assert funding.amount_usdt is None

    slippage = execution_slippage_bps(
        side="long",
        leg_role="ENTRY",
        fill_price=Decimal("100"),
        binding=None,
        observation=None,
    )
    assert slippage.status == SLIPPAGE_UNKNOWN
    assert slippage.slippage_bps is None

    provenance = evaluate_certification_cost_provenance(
        [
            CostComponentProvenance(
                name="execution_fee",
                source_class=SOURCE_EXECUTION_TRUTH,
                value_usdt_or_bps=None,
                unit="USDT",
                lifecycle_ref="sample",
            )
        ]
    )
    assert provenance.ok is False
    assert REASON_COMPONENT_UNKNOWN in provenance.blockers


def test_unknown_costs_never_become_a_zero_cost_sample() -> None:
    """A sample with unknown costs is UNKNOWN, never 'free'."""
    from sigforge.application.economic_lifecycle import (
        FillLegSpec,
        SampleBinding,
        build_sample_from_fills,
        parse_execution_fill,
    )
    from sigforge.contracts.dataset_identity import DatasetFileEntry, DatasetIdentity
    from sigforge.contracts.hypothesis_identity import (
        HypothesisIdentity,
        HypothesisMappingRecord,
    )

    lock = "a" * 64
    dataset = DatasetIdentity(
        dataset_ref="fixture",
        lock_sha256=lock,
        files=(DatasetFileEntry(path="f.csv", sha256="b" * 64, bytes=1),),
    )
    mapping = HypothesisIdentity.from_record(
        HypothesisMappingRecord(
            research_unit_ref="RG-UNKNOWN-ZERO",
            lock_sha256=lock,
            research_hypothesis_ref="H",
            production_hypothesis_id="H01",
            effective_version="v1",
        )
    )
    binding = SampleBinding(
        research_unit_ref="RG-UNKNOWN-ZERO",
        lock_sha256=lock,
        dataset_identity_fingerprint=dataset.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=mapping.mapping_fingerprint,
    )

    def fill(fill_id: str, *, side: str, ts: str, price: str, fee: str | None):
        return parse_execution_fill(
            {
                "fill_id": fill_id,
                "symbol": "BTC/USDT",
                "side": side,
                "amount": "2",
                "price": price,
                "filled_at": ts,
                "fee_usdt": fee,
            }
        )

    sample = build_sample_from_fills(
        entry_fills=(fill("e1", side="buy", ts="2026-09-19T00:00:00Z", price="100", fee=None),),
        exit_fills=(fill("x1", side="sell", ts="2026-09-19T06:00:00Z", price="105", fee=None),),
        binding=binding,
        slippage=Decimal("0"),
        funding=Decimal("0"),
    )
    assert sample.state == "FAIL"
    assert sample.net_bps is None
    verdict = evaluate_sample_cost_eligibility(
        sample=sample,
        fee_usdt=None,
        funding=None,
        slippage_entry=None,
        slippage_exit=None,
    )
    assert verdict.status == ELIGIBILITY_UNKNOWN
    assert verdict.net_bps_from_costs is None
