# HUMAN GATE B — H-BBO-CD Microstructure Alpha Route

> **Type:** TYPE D/E governance record + collector reliability fix
> **Date (UTC):** 2026-09-17
> **Decision:** APPROVE OPTION B (H-BBO-CD Microstructure Alpha Research)
> **Prior:** DEC-RESEARCH-ALPHA-2026-09-17 = APPROVED (OHLCV research CLOSED, 0/114 certified)

## A. Human Decision

OPTION B approved: H-BBO-CD Microstructure Alpha Research.
Existing 114-cell OHLCV research remains CLOSED. Certification contract unchanged
(22bps/n≥50/net>0). No Mainnet. No Execution Spine change.

## B. Collector Reliability Fix

**Root cause**: `reconnect_attempt` monotonically increased across the
collector's entire lifetime. After 5 cumulative failures, the collector
crashed permanently — even if failures were days apart.

**Fix**: `reconnect_attempt` resets to 0 after the first successful message
in each new WebSocket connection. Watchdog timeouts (connection OK, no data)
still increment normally. Consecutive failures still crash (fail-closed).

**Evidence**: `tests/test_collector_reconnect.py` (2 tests):
- test_collector_survives_intermittent_failures: 3F→S→4F survives ✓
- test_collector_still_crashes_on_consecutive_failures: 7F crashes ✓
- All 25 existing collector tests pass ✓

## C. H-BBO-CD Discovery Status

| Item | Status |
|---|---|
| Clean UTC days | 0 / 30 |
| Collector status | CRASHED (2026-09-16T05:37:13Z, reconnect 5 failures) |
| Fix applied | Yes (reconnect budget reset) |
| Restart required | Yes (needs Human authorization per discovery contract) |
| PARTIAL_DAY_PRESENT | 2026-09-16 (not counted as clean) |

## D. Next Steps

1. Restart collector (Human authorization needed per discovery contract)
2. Wait for 30 clean UTC days
3. After 30 clean days: new microstructure Research Unit preregistration
4. Multiplicity plan (new unit, independent from OHLCV RU)
5. Research Start Human Gate

## E. CHANGE-LEDGER

CHG-2026-09-018 = RG-05 infrastructure
CHG-2026-09-019 = Research Contract Closure proposal
CHG-2026-09-020 = Research Execution (114 cells, 0 certified)
CHG-2026-09-021 = Collector reliability fix (this change)
