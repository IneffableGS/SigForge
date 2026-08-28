# H-XSEC-4H-CHD-2026-08-R1 — Pre-OOS Readiness / Feasibility Check

- Date: 2026-08-28 · Mode: structural feasibility only — no returns, edge, CI,
  SNR, win-rate, Alpha, or certification computed; no OOS executed.
- Dataset: `data/cryptohftdata_long_window_s3` (authenticated hybrid build)
- Dataset fingerprint: `ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a` (stored = rebuilt = expected)
- Spec: `docs/research/2026-08-27-h-xsec-4h-cryptohftdata-preregistration.md`
- Spec SHA-256: `1acdff05625e31a8cf121bf38b7d7657ea6a6b8fa99cda6433d131c6341fc648` (matches prereg lock)
- Frozen baseline git HEAD (lock): `49d3e3841150ac22e92968487cc308adb98092cd`
- Check git HEAD: `b053bf948269354edcef80c383338ceacf8a1a73`
- Verdict: **PASS**

## Dataset / loader facts

- 19/19 symbols, common grid 746 bars (`2026-04-25T00:00:00Z`..`2026-08-27T04:00:00Z`),
  funding 373 rows per symbol (7,087 total), per-symbol 0 gaps / 0 duplicates /
  0 missing grid bars / 0 funding gaps; loader funding coverage 100%.
- Manifest consistency, per-file SHA-256, and deterministic fingerprint rebuilt
  independently all PASS.

## 9-cell structural split (wave2a._window_bounds(n=746, h, oos_frac=0.6))

`min_bars=40`; `oos_start_raw=447`; IS = `[40, 446]`; `purge=h`;
`embargo=max(h, 7)`; OOS starts: h6→460, h12→471, h24→495; OOS end 745.

| cell | k | h | purge | embargo | OOS interval | valid OOS idx | decision events (prereg / evaluator-clipped) | pooled legs (prereg / clipped) | ≥50 reachable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| k6-h6 | 6 | 6 | 6 | 7 | [460,745] | 286 | 48 / 47 | 288 / 282 | yes |
| k6-h12 | 6 | 12 | 12 | 12 | [471,745] | 275 | 23 / 22 | 138 / 132 | yes |
| k6-h24 | 6 | 24 | 24 | 24 | [495,745] | 251 | 11 / 10 | 66 / 60 | yes |
| k12-h6 | 12 | 6 | 6 | 7 | [460,745] | 286 | 48 / 47 | 288 / 282 | yes |
| k12-h12 | 12 | 12 | 12 | 12 | [471,745] | 275 | 23 / 22 | 138 / 132 | yes |
| k12-h24 | 12 | 24 | 24 | 24 | [495,745] | 251 | 11 / 10 | 66 / 60 | yes |
| k24-h6 | 24 | 6 | 6 | 7 | [460,745] | 286 | 48 / 47 | 288 / 282 | yes |
| k24-h12 | 24 | 12 | 12 | 12 | [471,745] | 275 | 23 / 22 | 138 / 132 | yes |
| k24-h24 | 24 | 24 | 24 | 24 | [495,745] | 251 | 11 / 10 | 66 / 60 | yes |

Since the smallest OOS start (460) exceeds the largest k (24), the k lookback
removes no decision timestamp; per-horizon counts are k-independent.
`pooled legs = decision events x 6` (top-3 long + bottom-3 short), matching the
frozen prereg section-8 semantics. Evaluator-clipped counts additionally require
`t+1` entry and `t+1+h` exit to exist in bars.

**Readiness judgment:** the frozen certification gate `pooled OOS samples >= 50`
is **structurally reachable for all 9 cells** (minimum: k24-h24 = 66 legs
prereg semantics / 60 legs evaluator-clipped, both ≥ 50). This is feasibility
only — it does not certify, select, or adjust any cell, and no OOS has run.

## Frozen Zone / git status

- Frozen paths (prereg, prereg lock, wave2a, evaluator, validation, canonical):
  **no changes** in the working tree.
- Working-tree tracked changes are only the pre-existing USER WIP
  (`docs/audits/2026-08-27-cryptohftdata-e2e/e2e_report.json`,
  `docs/ops/native-soak-incident-log.md`, `scripts/chd_build_canonical.py`);
  they were not staged by this check.
- `data/r3_window` untouched; no push, no PR, no trading; no new preregistration;
  no OOS executed.

Machine-readable evidence: `evidence.json`; harness: `pre_oos_readiness.py`.
