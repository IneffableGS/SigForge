# R2 Certification Window Redefinition — Decision Record

- Date: 2026-08-22/23 (UTC); status: **HUMAN-APPROVED** (user instruction,
  Autonomous R2->C Completion Mode).
- Previous window: `2025-01-01 -> 2026-08-21` (unreachable with real,
  venue-native historical BBO without paid data).
- **New certification window: `2023-06-01 -> 2024-03-29`** (303 complete UTC
  days, 19 symbols, Binance official Futures bookTicker archive).
- Route: **A -> C** = Binance official historical BBO + forward
  self-collection. No Tardis purchase; no paid historical data.

## 1. Rationale (evidence, not preference)

- Full archive audit (2026-08-22/23): all 19 panel symbols have 320 daily
  files each, `2023-05-16 -> 2024-03-30`, zero missing dates within span;
  plus a monthly-only partial `2024-04-01 00:00 -> 06:46:50Z`.
  (`data/binance_official_bookticker_audit.json`,
  `docs/audits/2026-08-22-binance-official-bookticker-archive-audit.md`).
- Clean full-day common intersection: `2023-05-17 -> 2024-03-30` (319 days).
- The approved window `2023-06-01 -> 2024-03-29` uses clean month boundaries
  inside the fully-covered region and is completely within the archive.
- The certification gate is probe-based (`venue_cost_verified` per
  deterministic probe); full-window tick-level L1 is not a literal contract
  requirement (per `docs/audits/2026-08-21-r2-data-source-decision-gate.md`
  section 1.2). Probe-day acquisition satisfies the gate; full-window file
  coverage remains a documented storage limitation (~259 GB vs ~73 GB free).

## 2. Provenance / authority

- Decision: user-approved redefinition; repository record here.
- Single source of truth: `src/sigforge/layer7_evolution/research/r2_window.py`
  (`R2_WINDOW_START_MS`, `R2_WINDOW_END_MS`, `R2_OOS_START_MS`,
  `R2_WINDOW_LABEL`).
- Operative label updated: `preflight.py` certification_state.
- OOS split for the probe protocol: `2024-01-01` (last ~25% of the window).

## 3. What changes / what does not

- Changes: certification L1 window used by probe manifest, acquisition,
  coverage accounting, and R3 evaluation window for venue-cost evidence.
- Does NOT change: any Gate/contract thresholds (22 bps min edge, 17 bps
  conservative TCA, 50-sample OOS gate, HITL, cap/leverage), promotion stage
  machine, certification/promotion authority, `REAL_TRADING_ELIGIBLE`
  (stays FALSE), `CERTIFIED_CANDIDATE` (stays NONE until real R3 evidence).
- Historical decision docs (2026-08-21 R2 audits) are left unchanged as
  provenance of the prior state.

## 4. Evidence artifacts (this wave)

- Probe manifest: `data/r2_l1_official/evidence/probe_manifest.json`
- Acquisition manifest (sha256 per file): `.../acquisition_manifest.json`
- Venue verification + probe alignment: `.../venue_verification.json`,
  `.../probe_alignment.json`
- Coverage audit (probe-day): `.../coverage_audit.json`
- R2 L1 store: `data/r2_l1_official/r2_l1.db`

## 5. R2 certification completion (2026-08-23)

- 57 deterministic probes (19 symbols x 3) answered by real Binance official
  BBO: `venue_verified_for_protocol = TRUE`.
- Probe alignment: **57/57 aligned, 0 misaligned** (matched quote <= 60 s
  staleness; store on `S:/sigforge/r2_l1/r2_l1.db`, 137,328,866 rows).
- 57 daily zips downloaded from data.binance.vision and sha256
  checksum-verified (2.8 GB); per-file hashes + quality stats recorded in
  `evidence/acquisition_manifest.json`.
- Immutable L1 snapshot: `data/r2_l1_official/snapshot/`, fingerprint
  `2228d3245a469e293b5859d715121e76930bff54c2be70925e58c1d062827d60`
  (verified `load_snapshot_manifest` round-trip).
- Coverage audit: per-acquired-day quality PASS; window-level coverage is
  probe-day only (storage-constrained: full 19-symbol x 303-day archive is
  ~259 GB vs ~73 GB free) — documented, never fabricated as full coverage.
- Research datasets staged for R3 (same window): 19 symbols x 4h klines
  (1830 rows/symbol, `data/r3_window/`) + 8h funding
  (1000 records/symbol, first 2023-06-01, covers window).
- zips removed after manifest recording (re-downloadable from
  data.binance.vision; hashes preserved).

## 6. R3 outcome on the redefined window (2026-08-23)

- Full wave2a hypothesis grid (9 hypotheses x 19 symbols x 4h) evaluated on
  `2023-06-01..2024-03-29` with the R2 L1 store as the spread provider:
  **venue_cost_verified = TRUE for all 9** (real official BBO answering every
  certification probe).
- **NO candidate passes the certification contract**: every hypothesis has
  `CI_BELOW_THRESHOLD` (22 bps min); best is `W2A-MR-TREND-L`
  (ci_low = 14.14 bps, net_edge = +104.8 bps, 150 OOS samples). Several also
  fail sample-count / positive-net-edge.
- `CERTIFIED_CANDIDATE = NONE` (unchanged, correct). R4-R7 NOT_REACHED.
- This is a genuine research/data outcome on the redefined window; the Gate
  (22 bps CI, >= 50 samples, positive net economics, venue-verified cost) was
  not lowered and no candidate was fabricated.
- Full per-hypothesis metrics: `docs/audits/2026-08-22-r2-official-evidence/r3_evaluation.json`.

## 6b. R3 pre-registered matrix CLOSED (h24, 2026-08-24)

- The WAVE2A_HORIZONS pre-registered matrix `(6, 12, 24)` is now complete:
  h6 (`r3_evaluation.json`), h12 (`r3_evaluation_h12.json`), h24
  (`r3_evaluation_h24.json`), all on the same 19-symbol x 4h panel over
  2023-06-01..2024-03-29 with the R2 L1 store as the spread provider
  (venue_cost_verified = TRUE for all 27 cells).
- h24 result: **no hypothesis passes the full certification gate**. The two
  with CI >= 22 bps (W2A-MR-RANG-S ci_low=32.16, n=4; W2A-MR-HVOL-L
  ci_low=56.99, n=1) fail the >= 50 OOS sample gate; all others fail CI or
  net-edge. 22 bps Gate unchanged.
- **R3 is formally fixed as COMPLETED-NO-CANDIDATE.** CERTIFIED_CANDIDATE =
  NONE; no candidate was fabricated or parameter-tuned; no new research wave
  is proposed from this result.

## 7. Direct real-trading path (isolated, manual/HITL small-capital pilot)

- The pilot mainnet path is an explicit, audit-trailed **direct real-trading
  route** fully isolated from the Research/Certification path: it requires a
  fresh pre-trade safety gate (symbol allowlist, leverage=1, notional cap,
  auto-confirm off, force-open off, capital band, risk yaml, credentials,
  watchdog config, live preflight, runtime truth/reconciliation, safety state,
  zero pending approvals) BEFORE any approval is created, plus the existing
  per-approval human confirm (HITL) and `--consent-real`.
- It is NOT a `CERTIFIED_CANDIDATE` promotion and never sets
  `REAL_TRADING_ELIGIBLE`. R2/R3 NO-CANDIDATE does not block this path.
- Kill switch / emergency flatten / protection / reconciliation / ledger /
  audit remain governed by the existing safety controls (test-verified; live
  usage requires the standing human approval gates).

## 8. Supplemental / sparse historical coverage (2026-08-23)

- Storage-budgeted acquisition (hard cap 25 GB, effective = min(cap, free -
  safety), auto-stop) of representative official days: **10 files = 10
  distinct months x 10 distinct symbols** (2023-06-15 .. 2024-03-15), sha256
  verified, 19.9M rows in a separate supplemental store. Labeled
  `supplemental/sparse historical coverage`; never presented as
  window-complete. R2 probe-day certification evidence untouched.
