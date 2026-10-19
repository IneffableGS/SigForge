# H03 — Horizon Candidate Range Analysis

> **Type:** read-only analysis (`AUDIT ONLY — NON-CANONICAL`). No code, contract,
> governance, threshold, CI or research change. Horizon is **not locked**.
> **Baseline:** `master` @ `26130fa`, 2026-09-30. Frozen Zone ZERO-DIFF.
> **Frozen inputs:** `H1=EVENT · H2=EVENT_OPPORTUNITY · H3=UNDEFINED · H4=ALLOW ·
> H5=E1` (recommendation set, consistency PASS) and
> `H03-STATISTICAL-CONTRACT-DRAFT.md` (unchanged by this analysis).

---

## 0. Final Report

```text
HORIZON RANGE ANALYSIS COMPLETE

H1 = EVENT
H2 = EVENT_OPPORTUNITY
H3 = UNDEFINED
H4 = ALLOW
H5 = E1

HORIZON = UNRESOLVED

SUPPORTED CANDIDATES                      = {6, 9}
PROVENANCE IN OTHER LINES/PLANES ONLY     = {1, 2, 4, 12, 24}
NO PROVENANCE ANYWHERE (cannot propose)   = {3, 18, 36, 48, 72}
EXCLUDED BY PLANE / OWNERSHIP             = forecast default_horizon=12,
                                            max_horizon=256, IC-plane horizon="4h",
                                            bandit/orderbook/signal-store horizons,
                                            any production holding period (H3=UNDEFINED)

STATISTICAL DESIGN = NOT STARTED
CODE CHANGES = NONE        RESEARCH CHANGES = NONE
ORDERS = ZERO              FROZEN ZONE = ZERO-DIFF
COMMIT = NOT DONE          PUSH = NOT DONE
```

## 1. Semantic Source Trace

All horizon-like parameters found in the repository, with plane ownership:

| Value | Where it appears | Plane / owner | Is it an H03 binding? |
|---|---|---|---|
| **6** | `canonical_research_measurement.measure_oos(..., horizon_bars=6)`; `measure_admitted_run(..., horizon_bars=6)`; `research_foundation_run.FoundationRunConfig.horizon_bars = 6` (+ run rules `horizon_bars: 6`); `cli/trade.py`, `p0_demo_e2e.py`, `native_soak_trade.py` → `build_production_evidence_provider(app, horizon=6)`; `scripts/r3_window_evaluation.py horizon=6`; `signal_store.horizon_bars=6`; `orderbook_alpha.horizon_bars=6`; `settings.bandit_horizon_bars=6` | alpha **research measurement** plane (plus bandit/orderbook planes that share the numeric default) | the STATE path's horizon; **no EVENT binding**, and no H03-v1 decision |
| **9** | `tests/test_event_direction_measurement.py` (`horizon_bars=9` — the only committed occurrence); untracked `docs/governance/2026-09-29-h03-v1-contract-freeze.md` (`horizon = 9 bars`, "a measurement window (NOT a production holding period)") | EVENT measurement path | **yes — the only value ever written for the EVENT path**, but at test level + in an untracked file |
| 1, 4, 12 | `docs/research/2026-09-08-experiment-1-1h-core-alpha-preregistration.md`: *"固定研究 `H ∈ {1, 4, 12}`（小时）"*; that line declares non-overlap sampling `step=H` as primary | the **Experiment-1 1H core-alpha research line** (a different unit/line) | no H03 binding |
| 2, 6, 24 | same prereg: *"若 H=1/4/12 均失败，可报告 2/6/24 为…"* (declared fallbacks) | Experiment-1 line | no H03 binding |
| 6, 12, 24 | `scripts/h_xsec_4h_discovery.py`: `HORIZON_GRID = (6, 12, 24)` | the **H-XSEC 4h** research line | no H03 binding |
| 24 | `scripts/oi_unit_discovery.py horizon=24` | OI research-unit script | no H03 binding |
| 12 | `config/{sigforge,small_live,soak_demo}.yaml`: `default_horizon: 12`; `research/hypotheses.py prediction_horizon=12` | **forecast plane** (wave-2 strategies) | no |
| "4h" | `alpha/spec.py SourceSpec.horizon: str = "4h"` | **IC / factor plane**, a *duration string*, not a bar count | no |
| 256 | `config/*.yaml max_horizon: 256` | forecast plane bound | no (a cap, not a horizon) |

```text
No committed artefact binds a horizon to H03 or to H03 v1. The horizon is therefore
UNRESOLVED by evidence; what exists is (a) a strong research-measurement default of
6, and (b) a single EVENT-path value of 9 with test/untracked provenance.
```

## 2. Candidate Matrix

Status vocabulary per the command: `SUPPORTED CANDIDATE` (semantic basis +
existing source + Research-plane ownership) · `POSSIBLE BUT UNSUPPORTED` ·
`EXCLUDED`.

| Horizon | Semantic basis | Existing source | Plane | Usable n | Overlap pairs | Max concurrency | Contract impact | Governance impact | Status |
|---:|---|---|---|---:|---:|---:|---|---|---|
| **6** | forward measurement window of the alpha research-measurement path (default across committed producers) | many committed code sites (section 1) | Research (measurement) | 26 | 0 | 1 | NONE | NONE | **SUPPORTED CANDIDATE** (provenance = STATE configuration) |
| **9** | the only horizon ever written for the **EVENT** path | committed test + untracked v1 draft | Research (EVENT measurement) | 26 | 2 | 2 | NONE | NONE | **SUPPORTED CANDIDATE** (provenance = test + untracked draft) |
| 1 | Experiment-1 declared primary set | Experiment-1 prereg | other research line | 27 | 0 | 1 | — | — | POSSIBLE BUT UNSUPPORTED (for H03) |
| 2 | Experiment-1 declared fallback | Experiment-1 prereg | other research line | 27 | 0 | 1 | — | — | POSSIBLE BUT UNSUPPORTED |
| 4 | Experiment-1 primary set; IC-plane "4h" string | Experiment-1 prereg; `alpha/spec.py` | other research line / IC plane | 27 | 0 | 1 | — | — | POSSIBLE BUT UNSUPPORTED |
| 12 | Experiment-1 primary set; H-XSEC grid; forecast default | three sources, none H03 | other lines + forecast plane | 26 | 3 | 2 | — | — | POSSIBLE BUT UNSUPPORTED (and the forecast-plane instance is EXCLUDED) |
| 24 | H-XSEC grid; OI script; Experiment-1 fallback | three sources, none H03 | other research lines | 26 | 6 | 2 | — | — | POSSIBLE BUT UNSUPPORTED |
| 3, 18, 36, 48, 72 | **none found** | none | — | 24–27 | 0–22 | 1–4 | — | — | no provenance — not proposable |

```text
Nothing above is ranked by performance. The "Usable n / Overlap / Concurrency"
columns are OBSERVATION-STRUCTURE facts only (artefact:
audit-h03-horizon-structure.json), and were not used to order the table.
```

## 3. Overlap Structure

Event spacing (horizon-independent): min 8, p10 10, median 30, mean 33.4, p90 53,
max 75 bars.

| Horizon | Usable n | Tail exclusions | Overlap pairs | Max concurrency | Overlap rate |
|---:|---:|---:|---:|---:|---:|
| 3 | 27 | 0 | 0 | 1 | 0% |
| 4 | 27 | 0 | 0 | 1 | 0% |
| **6** | **26** | 1 | **0** | **1** | **0%** |
| **9** | **26** | 1 | **2** | **2** | **7.7%** |
| 12 | 26 | 1 | 3 | 2 | 11.5% |
| 18 | 26 | 1 | 4 | 2 | 15.4% |
| 24 | 26 | 1 | 6 | 2 | 23.1% |
| 36 | 25 | 2 | 13 | 3 | 52.0% |
| 48 | 25 | 2 | 20 | 3 | 80.0% |
| 72 | 24 | 3 | 22 | 4 | 91.7% |

```text
`horizon <= minimum event gap (8)`  -> this dataset produces a fully
                                        non-overlapping event population;
`horizon >  minimum event gap`      -> overlapping windows appear (9 is the first).

Because H4 = ALLOW, overlap is permitted and is NOT by itself a reason to prefer a
shorter horizon. The open question is only whether the later Statistical Design can
build a legitimate inference for the chosen structure. No CI is designed here.
```

## 4. STATE vs EVENT Distinction

```text
STATE path (historical): horizon 6, one observation per bar, 944 observations,
                         100% adjacent overlap, max concurrency 6.
EVENT path (H1):         horizon UNRESOLVED, one observation per crossing,
                         26 usable observations, overlap depends on horizon.

The STATE horizon (6) may NOT be inherited automatically by the EVENT path:
  - no contract binds the two (no H03 StrategyDefinition, no adoption of EVENT);
  - the observation semantics has changed, so a horizon that was chosen for a
    per-bar measurement carries no binding for a per-event measurement.
  - "same hypothesis" is not evidence of "same horizon" (the draft's own reasoning).
```

## 5. Forecast-Plane Distinction

```text
default_horizon: 12 lives in config/{sigforge,small_live,soak_demo}.yaml and is
consumed by the forecast plane (`research/hypotheses.py prediction_horizon`).
There is NO H03 -> forecast horizon binding in any contract or producer.
=> 12 (as the forecast default) is EXCLUDED as an H03 horizon; the numeric 12 that
   appears in the Experiment-1 and H-XSEC research lines is a *different* line's
   parameter and is therefore "possible but unsupported" for H03, not excluded.
Similarly excluded: the IC-plane `horizon = "4h"` duration string, the
forecast-plane `max_horizon = 256`, and any production holding period
(H3 = UNDEFINED means no such semantics exists).
```

## 6. Historical Evidence Compatibility (run `50ce0726…`) — read-only

The run records STATE semantics, bar-level observations, horizon 6.

| Candidate horizon | Verdict | Reason |
|---|---|---|
| **6** | **REINTERPRETATION_REQUIRED** | the horizon matches, but signal semantics (STATE vs EVENT) and observation unit (bar vs event) do not — the evidence is a valid historical record, not evidence for an EVENT contract |
| **9** | **INCOMPATIBLE** (as evidence for that contract) | semantic, unit **and** horizon all differ |
| any other candidate | **INCOMPATIBLE** | same, plus the horizon differs |

```text
In every case the artifact is RETAINED: not deleted, not overwritten, not
relabelled as EVENT evidence.
```

## 7. Why Unsupported Values Are Not Recommended

```text
• "structurally runnable" is not "supported": every value in 1..72 can be run by
  the existing producer, so runnability carries no discriminating information.
• a value that only appears in the Experiment-1 line, the H-XSEC line, the OI
  script or the forecast plane belongs to ANOTHER owner's contract; borrowing it
  would import another research line's parameter semantics into H03.
• a value with no source at all (3, 18, 36, 48, 72) would be a NEW parameter,
  which this phase may not create.
• the recurring numeric default 6 does NOT count as support for the EVENT path
  just because it is frequent: its provenance is the STATE measurement path.
  It remains a legitimate candidate only as "the research plane's existing
  measurement-window default".
• no value was excluded, or preferred, because of its returns.
```

## 8. Single Value or Candidate Family?

```text
current run-level contract : a SINGLE value — the run's `evaluation_contract.json`
                             carries `"horizon_bars": 6` (one number per contract).
research-line precedent    : a declared, pre-registered SET is precedented —
                             `docs/research/2026-09-08-experiment-1-…` fixes
                             `H ∈ {1,4,12}` with declared fallbacks `{2,6,24}` and
                             prescribes non-overlap sampling `step = H`.

=> the existing system requires one horizon per declared evaluation contract, and
   already has a precedent for declaring a horizon FAMILY at the research-line /
   preregistration level. Adopting a family for H03 (and any anti-cherry-picking
   rule that goes with it) would be a declaration made by the Human, not a new
   governance mechanism invented here.
```

## 9. Exact Human Decision Still Required

```text
H-HORIZON remains unresolved.

Human must choose one value from:  SUPPORTED CANDIDATES = {6, 9}

  option 6 : the research plane's existing measurement-window default
             (provenance: the alpha measurement path; STATE configuration)
  option 9 : the only value with EVENT-path provenance
             (provenance: committed EVENT measurement test + untracked v1 draft)

If the Human instead wants a declared horizon family, the command's own rules
require that to be an explicit Human declaration (the Experiment-1 prereg is the
precedent), not a Codex choice.
No value is selected here, and the horizon is not locked.
```

## 10. Boundary

```text
Code changes         : NONE        Contract changes : NONE (draft not modified except
                                                     an analysis reference line)
Governance changes   : NONE        Threshold changes: NONE
CI changes           : NONE        Research changes : NONE
Identity / Gate      : NONE        H1-H5            : UNCHANGED
Economic semantics   : NONE (H3 stays UNDEFINED)
Orders               : ZERO (real / demo / testnet / mainnet)
Frozen Zone          : ZERO-DIFF
Commit               : NOT DONE    Push             : NOT DONE

Artefacts added      : H03-HORIZON-CANDIDATE-RANGE-ANALYSIS.md (this file)
                       audit-h03-horizon-structure.json (AUDIT ONLY - NON-CANONICAL)
Left unchanged       : all four prior 18-…-audit / decision / draft documents
```
