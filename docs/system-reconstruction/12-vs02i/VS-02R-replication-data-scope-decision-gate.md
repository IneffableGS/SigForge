# VS-02R — Replication Data Scope Decision Gate

> **Type:** read-only decision preparation. No source, test, contract, schema, fingerprint,
> identity, replay, threshold, config, data or Frozen Zone change; no replication implementation;
> no roadmap/Wave; no commit. This document is the only file created.
> **Baseline:** `master` @ `f0c116e`, 2026-10-01. Frozen Zone ZERO-DIFF · `git diff --check` clean.
> **Purpose:** prepare the replication canonical data-scope decision identified by VS-02Q as the
> single remaining blocker for restoring `QUALIFIED` reachability.

---

## Stage 1 — Current canonical research object

```text
research run root : data/foundation_runs/vs02c-h03-foundation/

ResearchRun .......... b50a4cbc2e64553d91d5ab7235eb1285b9c2726d0f6b5413cfea77df1a89f5f5
                       (content-addressed on run_kind · research_unit_ref · lock_sha256 ·
                        dataset_identity_fingerprint · …)
DatasetIdentity ...... dataset_ref = binance-spot-btcusdt-1h-1787176800000-1790773200000
                       window     = 2026-08-19T22:00:00Z → 2026-09-30T13:00:00Z  (1,000 closed 1h bars)
                       acquisition manifest: provider ccxt-binance-spot-public · market spot ·
                         symbol BTC/USDT · timeframe 1h · normalization none-raw-klines-v1 ·
                         closed_candle_policy SYNTACTIC_INCLUSIVE (v1) ·
                         observed_at 2026-09-30T15:25:40.109Z (VENUE_SERVER_TIME) ·
                         window HALF_OPEN_START_INCLUSIVE_END_EXCLUSIVE
ReplayManifest ....... replay_ref = …-replay · provider_id ccxt-binance-spot-public ·
                       clock_semantics venue-ms-utc · normalization none-raw-klines-v1 ·
                       dataset_byte_identity 27d25d5bc402105d4346c5b49ca42cea0202cdd0536fcdd24a9277f9bc015d7b ·
                       dataset_logical_identity dc663f86b23d193a229f8997ee3a09c503a2fb0952caa183acbbe3ef0a22eddd ·
                       replay_source ["dataset/bars.jsonl"] · requirement_ref null
EvidenceIdentityV1 ... 6f9306a5bc1c9fe4d815117b347821a91732520e2fd2d8e0cb762f7ddb5d6eab (LONG)
                       (binds research_run_id · lock_sha256 · dataset_identity_fingerprint ·
                        hypothesis identity · horizon 9 · sample_n 14)
declared requirement . config/research/requirements-h03-v2.jsonl :: req-h03-direct-v2
                       required_provider ccxt_ohlcv · required_closed_candles true ·
                       required_replay_semantics true · research_unit_ref H03-direct-no-unit
```

```text
identity capability (unchanged, per VS-02Q/VS-02G): DatasetIdentity · ReplayManifest · ResearchRun ·
EvidenceIdentityV1 are per-instance content-addressed types. A second dataset / run / evidence is a
NEW INSTANCE of the same types — no new namespace, no new identity type.
```

```text
decided replication parameters (DEC-VS02D §1.2, already adopted — not re-opened here)
  metrics        canonical directional edge statistic + sign agreement
  acceptance     same sign (primary edge > 0 AND replication edge > 0)
  minimum sample Temporal = 10 per window ; Cross-Market = NOT APPLICABLE
  under-populated NOT_RUN
  compatibility  spot ↔ spot AND same quote asset only
  provider       provider identity binding YES · same provider NO · same venue NO
  composition    TEMPORAL ONLY — Cross-Market does not enter the canonical criterion
  window rule    same symbol · same interval · a separately declared NON-OVERLAPPING window that
                 was not used for selection / refinement / threshold tuning
```

### Available local data (read-only, for scope feasibility)

| source | coverage | usable as a non-overlapping later window? |
|---|---|---|
| canonical H03 dataset | 2026-08-19T22:00Z → 2026-09-30T13:00Z | — (this is the primary window) |
| `data/foundation_runs/vs02b-h03/dataset` | 2026-08-17T21:00Z → 2026-09-28T12:00Z | **NO** — overlaps the primary window |
| `data/foundation_runs/e2e-real-1/dataset` | 2026-09-07T21:00Z → 2026-09-28T16:00Z | **NO** — inside the primary window |
| `data/experiment1b_research/raw/BTCUSDT-1h.csv` | 2020-09-14 → **2026-08-20T22:00Z** | **NO** — ends inside/at the very start of the primary window |
| later than 2026-09-30T13:00Z (any source) | **does not exist locally** | would require a NEW acquisition |

---

## Stage 2 — Candidate replication scopes

### Option A — same symbol + same market + later temporal window

```text
scope: BTC/USDT spot, 1h, a declared window that does NOT overlap the primary window
       (realistically: a later window, since none exists locally)
```

| requirement | assessment |
|---|---|
| satisfies Temporal replication? | **YES** — this is the adopted definition (same symbol, same interval, declared non-overlapping window) |
| satisfies DEC-VS02D? | **YES** — metrics/acceptance/minimum sample/under-populated are all already decided; window rule is satisfied by construction once a non-overlapping window is declared; provider binding is satisfiable by recording the provider |
| identity change? | **NO namespace change** — new **instances** (new `dataset_ref`/window → new `DatasetIdentity` fingerprint; new `ReplayManifest`; new `ResearchRun`; new `EvidenceIdentityV1`) |
| replay change? | **NO semantics change** — same replay authority/semantics, new manifest instance |
| EvidenceIdentity impact? | a **new instance** bound to the replication run/dataset; existing H03 evidence is untouched |
| certification impact? | none contract-wise; enables the replication criterion → restores `QUALIFIED` reachability |
| prerequisites | a **Human data-scope authorization** (symbol / interval / window / provider) + an acquisition (new dataset bytes) + a separate implementation authorization |

### Option B — same strategy + different symbol

| requirement | assessment |
|---|---|
| satisfies Temporal replication? | **NO** — it is Cross-Market replication, not temporal |
| satisfies DEC-VS02D? | **NO as adopted** — §R2-8 decided **Temporal only**; Cross-Market does not enter the canonical criterion. Adopting B requires a new governance decision changing R2-8 (and re-confirming the composition rule) |
| identity change? | no namespace change (new instances), but a second symbol needs its own compatibility evidence |
| replay change? | no semantics change |
| EvidenceIdentity impact? | new instance for the second market |
| certification impact? | would enable the criterion only after the R2-8 re-decision |

### Option C — same symbol + different provider

| requirement | assessment |
|---|---|
| satisfies Temporal replication? | **NO** — a different provider on the *same or overlapping* window is not a different temporal window; the adopted window rule requires a non-overlapping window. (Provider binding is decided, but it does not replace the window requirement.) |
| satisfies DEC-VS02D? | **partially** — §R2-7 permits a different provider with identity binding, but §B5's window rule still applies; and `req-h03-direct-v2` declares `required_provider = ccxt_ohlcv`, so a different provider family would need a declared requirement change |
| identity change? | no namespace change (new instances) |
| replay change? | no semantics change |
| EvidenceIdentity impact? | new instance (new dataset identity) |
| certification impact? | none, unless combined with a non-overlapping window |

### Option D — other findings

```text
D1  A + C combined: a later non-overlapping window acquired from a DIFFERENT provider (still within
    a declared requirement). Satisfies the window rule; the provider rule is already decided
    (binding YES, same provider NO). Requires either satisfying `required_provider = ccxt_ohlcv`
    or declaring a new requirement for the replication acquisition.
D2  A + B combined (later window AND a second market) — requires changing R2-8, therefore a new
    governance decision.
D3  extending / re-slicing the canonical window — NOT non-overlapping, therefore not Temporal
    replication (and the A2 contract already rejects same-dataset slicing).
D4  re-using `vs02b-h03` / `e2e-real-1` / the local CSV as the replication window — all overlap the
    primary window; also they would need to become canonical datasets, i.e. an implicit promotion
    the F5 decision forbids.
D5  no acquisition at all (Option B of VS-02Q) — the honest current posture; `QUALIFIED` stays
    unreachable.
```

---

## Stage 3 — Recommended candidate (not a decision)

```text
RECOMMENDED CANDIDATE: OPTION A (same symbol, same market, later non-overlapping temporal window),
optionally with D1's provider choice made explicit at authorization time.
```

```text
why A is the candidate that needs the fewest new governance acts
  * it is the ONLY option fully inside the already-adopted DEC-VS02D scope (Temporal only, same
    symbol, non-overlapping window, all acceptance parameters already decided)
  * it needs no contract change, no identity-namespace change and no replay change
  * B requires re-deciding R2-8; C alone fails the window rule; D3/D4 are excluded by the adopted
    semantics; D5 is the current posture

what the Human must still decide (the actual data-scope decision)
  1  symbol        — BTC/USDT (keep) or another spot USDT-quoted symbol
  2  interval      — 1h (keep) or another interval
  3  window        — an explicit [start, end) that does NOT overlap 2026-08-19T22:00Z → 2026-09-30T13:00Z
                     (a later window requires new acquisition; nothing local qualifies)
  4  provider      — ccxt_ohlcv family (satisfies `req-h03-direct-v2`) or an explicitly declared
                     alternative requirement for the replication acquisition
  5  acquisition authorization — who may acquire, and under which bounded authorization
  6  implementation authorization — the producer/verifier/consumer slice itself (still gated)

explicitly NOT decided here: the window, the provider, the acquisition authorization and the
implementation authorization. No data was downloaded or created, and no code was written.
```

---

## Result

```text
VS-02R = COMPLETE

Stage 1  canonical object confirmed by value (ResearchRun b50a4cbc… · DatasetIdentity window
         2026-08-19T22:00Z→2026-09-30T13:00Z · ReplayManifest ccxt-binance-spot-public /
         venue-ms-utc · EvidenceIdentityV1 6f9306a5… LONG); no local non-overlapping later window
         exists
Stage 2  A = satisfies Temporal + DEC-VS02D (no contract/identity/replay change; restores QUALIFIED
             reachability; needs a data-scope + implementation authorization)
         B = Cross-Market: requires a new decision changing R2-8 (Temporal only)
         C = provider swap alone fails the non-overlapping window rule (and `required_provider`)
         D1 combined A+C (permitted by the provider rule, requirement must be declared),
         D2 A+B (needs an R2-8 change), D3 re-slicing (rejected), D4 legacy windows (overlap /
         forbidden promotion), D5 no acquisition (current posture)
Stage 3  recommended candidate = OPTION A (optionally with D1's provider made explicit at
         authorization); the final choice, the window, the provider and the authorizations remain
         Human decisions

no implementation · no replication code · no acquisition · no contract/identity/threshold change
Source diff: ZERO (this document is the only file created)
Frozen Zone: ZERO-DIFF
Commit:      NOT DONE
Push:        NOT DONE
```

```text
STOP.
```
