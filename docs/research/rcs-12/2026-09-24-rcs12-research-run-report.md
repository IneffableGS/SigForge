# RCS-12 — H-OI-CASCADE-8H LOCKED Research Run Report

- Date (UTC): 2026-09-24
- Research Unit: `H-OI-CASCADE-8H-SOL-BTC-ETH`(LOCKED)
- LOCK: identity `49f0a11e…8aa4` / lock `3378ff56…bec2`(重算验证 PASS)
- Dataset: `097d9be455d54d599a0e1d42c2a899da885001fd8d134a32a9f3f1a537fcf212`(重算 MATCH)
- Prereg: v2(`h-oi-cascade-prereg-v2`,fingerprint 重算 MATCH;RCS09-AMEND-001)
- HEAD: `e458222b…`;NO COMMIT / NO PUSH;Frozen Zone diff = 0

## Executive State

```text
RCS-12 = COMPLETED
LOCK = VERIFIED      DATASET = VERIFIED      PREREG = VERIFIED      PRIMARY = W02
OOS_N = 181(pooled;24h non-overlap 后)
OOS_MEAN_NET = -11.82 bps
BOOTSTRAP_P(one-sided)= 0.7255
BTC = -16.58 bps(n=65)  ETH = -0.34 bps(n=72)  SOL = -23.55 bps(n=44)
REPLICATION = FAIL(0/3 symbols positive)
IS_OOS_DIRECTION = FAIL(IS +4.73 vs OOS -11.82)
RESEARCH_RESULT = FAIL(OOS gate FAIL:mean net < 0 且 p=0.7255;
  两个满足 per-symbol minimum 的 symbol(BTC/ETH)亦均为负)
CERTIFICATION = NOT RUN   CANDIDATE = NONE   PRODUCTION = UNCHANGED
FROZEN_ZONE = ZERO-DIFF
```

## 1-4. Governance / Locked Inputs / Dataset / Event Population

- LOCK/admission/prereg/dataset 四重 hash 重算全部 MATCH(claim-evidence.json)。
- W02 事件(8h boundary,PT-eligible):pre-overlap 907 → **24h non-overlap 后 626**
  (greedy:同 symbol 相邻事件间隔 ≥24h;prereg §Event definition 强制)。
- Outcome 不可用事件 = 0(全部事件 t+24h 均在 Binance klines 覆盖内)。

## 5-6. PT / Leakage / Outcome Construction

- 全部 X 满足 received_time ≤ entry_time(0 violations;PT-A received_time 逐行可证)。
- Outcome = direction×raw_24h − 14bps − direction×realized_funding(24h 内结算求和;
  long 支付正 funding,short 反向)。direction = −sign(funding_8h)(frozen)。

## 7-8. IS / OOS Results(pooled 与 per-symbol;gross/cost/funding/net 分列见 research-run.json)

```text
IS(n=445): mean_gross +17.56  mean_net +4.73  win 49.2%  dir_hit 51.7%
OOS(n=181): mean_gross +0.92   mean_net -11.82 win 38.1%  dir_hit 42.5%
per-symbol OOS net: BTC -16.58(n=65) ETH -0.34(n=72) SOL -23.55(n=44)
```

## 9. Symbol Replication

0/3 symbols OOS mean net > 0 → **FAIL**(要求 ≥2/3)。BTC 与 ETH(两者 per-symbol n≥50)
均为负 → 失败不依赖 SOL 的样本短缺(SOL n=44<50 已记录为 limitation)。

## 10-11. Bootstrap / Research Gate

```text
circular block bootstrap: block=21 events, B=2000, seed=7, one-sided
observed mean net = -11.82 bps;boot p50 = -17.14 bps
p(one-sided) = 0.7255  → 远未达 0.05;方向甚至倾向为负
95% CI = [-59.76, +48.42] bps(跨零)
IS/OOS 方向一致性 = FAIL(+4.73 vs -11.82)
GATE = FAIL → 按 prereg §5:closed_scope = 本构造(CLOSED),不得条件化拯救
```

## 12. Research Result

```text
RESEARCH_RESULT = FAIL
H-OI-CASCADE-8H 机制下
(IF ΔOI_8h>0 ∧ sign(funding)≠sign(price_ret_8h) THEN 24h 方向 = -sign(funding))
在 LOCKED 数据集、pre-registered v2 契约、严格 PT 约束下未能通过 confirmatory OOS gate。
```

## 13-16. Reproducibility / Verification / Anti-Drift

- bootstrap 同 seed 重跑 array_equal = True;全部 hash 重算一致;
- artifact:research-run.json / oos-and-is-results.parquet / oos-results.csv /
  symbol-results.json / bootstrap-results.json / claim-evidence.json / 本报告;
- hypothesis/event/outcome/cost/PT/leakage/minimum/split 零修改;无参数搜索;
- Frozen Zone diff = 0;Production/Execution/OMS/Binance = UNCHANGED。

## 17. 诚实结论边界

- 本 FAIL 关闭的是:**该 frozen 构造**在该 LOCKED dataset 上的研究假设;
- 不证明"Binance OI 无信息"、不证明其他机制/其他构造无效;
- IS/OOS 符号反转再次复现了 RC-01 式模式(历史段与确认段方向相反),
  已如实记录;不得以任何理由重开该构造或更换窗口重试。

## Final Decision

```text
RESEARCH_RESULT = FAIL → CLOSED(closed_scope = H-OI-CASCADE-8H frozen construction)
LOCK_READY 阶段结束;Research Run 已消耗该 LOCK 的确认样本。
Candidate = NONE;Certification = NOT RUN;Production = UNCHANGED。
```

## Next Legal Action

```text
Human 可选(均为新 Gate/新决策,agent 不自行执行):
- 登记本 FAIL closure 至 Universe v1.1(Hypothesis Universe 追加 closed entry);
- 若仍研究 OI/positioning 信息:必须 NEW MECHANISM / NEW CONSTRUCTION /
  NEW INFORMATION(经 admission,不得复活本构造);
- 任何 live measurement 想法需独立 measurement Gate(REAL_* 不变)。
```
