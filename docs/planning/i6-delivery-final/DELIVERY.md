# I6 Delivery (DRAFT — NOT APPROVED)

Baseline: work/i6-market-coordinator-seam @ 293a5fc92bc84aedd3768fa7794091b63cf25dd9 (remote master, verified). Carrier: .worktrees/i6-market-coordinator-seam.

## Changes
1. src/sigforge/layer1_data/sources/ohlcv.py (+2): CcxtOHLCVSource records constructor market identity (self.market_type = default_type). Reason: R1 tests assumed the attribute; canonical sibling CcxtExchangeOHLCVSource already resolves market_type via _resolve_ccxt_market_type — identity must be observable for explicit-vs-source conflict detection. No behavior change: attribute only, exchange construction untouched.
2. src/sigforge/application/strategy_decision_seam.py (new, 67 lines): thin orchestration delegating to produce_canonical_strategy_decision (sole authority). Keeps R1 REJECT short-circuit + read-back check; drops old-symbol call, 18-param passthrough, confidence/economics wiring, release(proof), Intent fields.
3. tests/test_i6_market_source_identity.py (new): 3 offline tests.
4. tests/test_i6_strategy_decision_seam.py (new): 3 offline tests (REJECT passthrough, delegate+readback, mismatch fail-closed; producer mocked).

## Canonical basis
- CcxtOHLCVSource ctor: default_type param (ohlcv.py). Sibling: CcxtExchangeOHLCVSource.market_type + funding._resolve_ccxt_market_type.
- Producer: produce_canonical_strategy_decision(content, *, authority, candidate, certification_decision, strategy_definition, store, foundation_resolver, canonical_adapter, symbol, clock). Sole persistence authority; REJECT/provenance/authority checks inside.

## Tests
- pytest tests/test_i6_market_source_identity.py tests/test_i6_strategy_decision_seam.py -q -p no:cacheprovider => 6 passed, exit 0 (executed in carrier).
- Regression tests/test_production_strategy_decision.py: 5 failed both in carrier AND in pristine integ-sl @293a5fc (pre-existing, unrelated: provenance-before-symbol ordering). No regression introduced.

## Acceptance
- Market identity observable without exchange inspection: YES. Conflict detection possible: YES (attribute present; R1 resolve_market semantics NOT imported — needs owner).
- Canonical producer remains sole authority: YES (seam delegates, grants nothing, touches no OMS/venue).

## Not done
- R1 resolve_market/make_ohlcv_source conflict semantics not imported (needs market-owner decision — that is the test_7 gap).
- decide_with_canonical_authority not reintroduced (absent in remote; correctly left dead).
- No merge/sync/push performed.

## Diff vs R1
- R1 research_market.py (full helper suite) NOT copied; only the 2-line identity premise it assumed.
- R1 coordinator (18-param + old symbol + confidence wiring) NOT copied; 67-line seam keeps REJECT+delegate+readback only.

## Next
Single suggestion: code review of this slice, then integration decision on (a) market-owner conflict semantics, (b) seam acceptance. No auto-merge.

