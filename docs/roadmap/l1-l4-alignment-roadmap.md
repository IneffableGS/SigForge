# SigForge L1-L4 Alignment Roadmap

> Status: DRAFT | Date: 2026-10-19 | HEAD: 1295d20
> Minimal implementation slices ordered by dependency and risk.

## Slice 1: Delete Python Dead Code (P0, no risk)

Scope:
- Remove src/sigforge/layer0_universe/ through layer7_evolution/
- Remove src/sigforge/application/ (17 orphan .py files)
- Remove tests/test_*.py (all ImportError)
- Remove tests/governance/

Tests: npx tsx --test tests/*.test.ts must remain 74 pass 0 fail.
Acceptance: No Python files remain under src/sigforge/.
Rollback: git revert commit.

## Slice 2: Unify TradeIntent Contract (P1, medium risk)

Scope:
- src/types/index.ts: replace custom TradeIntent with re-export from src/server/contracts/simulation.ts
- src/context/SigForgeContext.tsx: update field access (direction to side, coinQuantity to requestedQty, etc.)
- All TS compiler errors resolved.

Tests: Existing 74 TS tests pass. TypeScript compilation (tsc --noEmit) passes.
Acceptance: Single TradeIntent definition, no duplicates.
Rollback: git revert commit.

## Slice 3: Unify AgentSeat and RegimeType (P1, medium risk)

Scope:
- src/types/index.ts: re-export AgentSeatResult and MarketRegimeType from DecisionPipelineService
- src/components/CognitionPipelineModal.tsx and DecisionCouncil.tsx updated accordingly.

Tests: Existing 74 TS tests pass. tsc --noEmit passes.
Acceptance: Single AgentSeat definition, single RegimeType enum.
Rollback: git revert commit.

## Slice 4: Clean Goal Comments (P2, low risk)

Scope:
- src/server/routes/api.ts: rename GOAL 1/2/3 comments to business descriptions.
- src/context/SigForgeContext.tsx: rename Goal 1/2/3 comments.
- CognitionPipelineModal.tsx: rename L5 OMS to Execution Plane.

Tests: Existing 74 TS tests pass. No functional change.
Acceptance: No "Goal" or "GOAL" text in code comments or UI labels.
Rollback: git revert commit.

## Slice 5: Unify Symbol Format (P2, medium risk)

Scope:
- All symbol values use BTCUSDT format (no slash).
- Frontend MarketSymbol type simplified.
- SigForgeContext.tsx DEFAULT_SNAPSHOTS keys updated.

Tests: Existing 74 TS tests pass. tsc --noEmit passes.
Acceptance: No BTC/USDT format in code or API calls.
Rollback: git revert commit.

## Slice 6: Review DEFAULT_SNAPSHOTS (P3, observe)

Scope:
- Confirm hardcoded snapshot data is replaced by BinanceService data on real connect.
- No code change unless confirmed broken.

Acceptance: Documented as observed behavior.

## Dependency Order

Slice 1 (independent) -> Slice 2 (depends on canonical contracts being stable) -> Slice 3 -> Slice 4 -> Slice 5 -> Slice 6.
