# H-BBO-CD-BTCUSDT-H6 — Preregistration Skeleton（PREPARED / NOT LOCKED）

* created_at_utc：2026-09-05T16:10:45Z
* status：**PREPARED / NOT LOCKED**
* 本文件是 template/skeleton：不包含真实 hypothesis；不包含 Discovery
  才能产生的 feature/threshold/ranking/signal/primary。这些字段必须保持
  `[FROZEN_AT_LOCK]` / `[DISCOVERY_OUTPUT]` placeholder。

## 1. Lock fields（严格对齐 Binding Contract §9）

```text
research_unit_id        = H-BBO-CD-BTCUSDT-H6
lock_id                 = [FROZEN_AT_LOCK]
symbol                  = BTCUSDT
source                  = Binance Official USD-M Futures bookTicker (WS)
universe                = {BTCUSDT}
feature_set             = [DISCOVERY_OUTPUT] / [FROZEN_AT_LOCK]
feature_version         = [FROZEN_AT_LOCK]
horizon                 = h6
threshold               = [FROZEN_AT_LOCK]
ranking_rule            = [FROZEN_AT_LOCK]
signal_construction     = [FROZEN_AT_LOCK]
cost_model              = [FROZEN_AT_LOCK]
execution_assumptions   = [FROZEN_AT_LOCK]
evaluation_metric       = [FROZEN_AT_LOCK]
primary                 = [DISCOVERY_SELECTION_RULE_OUTPUT]
stopping_rule           = Binding Contract §19（fail-closed；无自动延长）
validation_window_start = [LOCK 后新 clean UTC days]
research_budget         = H20/C9/P50/U3
multiplicity_state      = Option A / PRIMARY_ONLY / tests_conducted 记账
lock_timestamp_utc      = [FROZEN_AT_LOCK]
human_approval          = [FROZEN_AT_LOCK]
```

LOCK 后任何上述字段变化 = new Research Unit + new prereg + new Human
Gate + new multiplicity accounting。

## 2. Temporal isolation（写死）

```text
Discovery-only exploration
        ↓ multiplicity ledger
        ↓ Hypothesis Formation
        ↓ LOCK（frozen primary）
        ↓ Validation（完全 post-LOCK 数据）
Validation data invisible before LOCK
禁止 rolling discovery / validation peeking /
result-dependent extension / post-validation tuning / repeated testing
```

## 3. CI method（C9-R，Binding Contract 冻结；禁止重搜）

```text
CI_METHOD = C9-R
Kiefer–Vogelsang (2005) fixed-b Bartlett mean CI；location model
b = 0.2 · M = floor(0.2T) · crit = 2.553（KV Table I 97.5th pct）
centered residuals · autocov denominator = T
CI = xbar ± 2.553 · sqrt(LRV_hat / T)
deterministic · SEED = N/A · N_BOOT = N/A
synthetic calibration PASS ≠ market calibration
LOCK BEFORE: real signal empirical calibration = REQUIRED
```

## 4. n semantics（Binding Contract §11，原样）

```text
n_raw / n_eligible / n_gate / n_effective 按 Contract §11
n_gate = n_eligible · n_effective 不定义
n ≥ 50 = counting criterion（NOT independence claim）
BTC-only per-symbol temporal：1 leg / decision timestamp
  → T = n_gate = n_eligible
未来同 timestamp 多 leg → timestamp cluster mean
（pooled legs 不得直接作为 C9-R sequence elements）
```

## 5. Gates

```text
22 bps gate        = CI-low ≥ 22 bps（unchanged；acceptance gate，
                    不是 edge guarantee）
Discovery          = 60 clean UTC days；no early stop；
                    no result-dependent extension
Validation         = 60 clean UTC days（post-LOCK）
Retention          = Mode B；GATE-DISCOVERY-RAW-DELETE 独立 Human Gate
```

## 6. 状态

```text
PREREG = PREPARED / NOT LOCKED
LOCK = NONE
本文件不产生任何 Data / Discovery / Validation。
```
