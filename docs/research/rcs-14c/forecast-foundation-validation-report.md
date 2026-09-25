# RCS-14c — TimesFM-3.0 Runtime Compatibility & Controlled Foundation Validation Report

- Date (UTC): 2026-09-25
- HEAD: `e458222b…`(master, ahead 3;worktree 271→274:新增 rcs-14c 工件 + timesfm 包升级)
- 结论:**STATE B — FOUNDATION CONDITIONAL(核心单变量 Foundation READY)**

## 1. Runtime Resolution(§5-7)

```text
before: timesfm 2.0.1(仅 TimesFM_2p5_200M_torch;3.0 checkpoint 无法加载)
官方 3.0 路径:timesfm3-usage/notebooks 官方 demo
  → from timesfm3 import TimesFM3Forecaster
升级:timesfm 2.0.1 → 3.0.2(PyPI;before/after 已记录;click 8.1.8→8.5.0
  副作用已记录,semgrep 声明不兼容 —— 环境注记,不影响 sigforge runtime)
after: timesfm 3.0.2 + timesfm3.TimesFM3Forecaster
load   = PASS(7.7s,cached;device=cpu;global_context=15360)
TIMESFM_3_RUNTIME_READY = TRUE
2.5 回归检查:TimesFM_2p5_200M_torch 在 3.0.2 包中仍存在 → baseline 无回归
```

## 2. Single-Variable Replay(§8-9)

```text
input = BTCUSDT 1h closes[-1024:](与 2.5 baseline 相同;as_of=2026-08-20T22:00Z)
Run A vs Run B:bitwise identical(max_abs_diff = 0.0)
forecast_return(endpoint)= -0.000456
→ TIMESFM_3_DETERMINISM = PASS(实证)
```

## 3. Quantiles(§16)

```text
return_quantiles=True → shape (24,9),q10..q90 有序(实测行升序)
语义 = 分位数预测;NOT profit probability / direction probability / VaR
```

## 4. Multivariate(§12-13)—— 语义降级记录

```text
执行 PASS(input (1024,5) 无错误)但输出 shape (1024,24) 表明
(time×variate) 输入被解释为 1024 条单变量序列的 batch,而非 5 个 variate 通道
→ variate-channel 语义 = UNKNOWN(官方 demo 仅演示 univariate+covariates)
→ 需官方 multivariate 语义文档/方法后才可声称 multivariate READY
```

## 5. Covariates(§14-15)

```text
past-only covariate(funding 映射)执行 PASS;输出 (24,)
availability 全部 ≤ as_of;future covariate 未测
(模型支持 ≠ SigForge entry 前真实拥有 → 禁止进入 Research Contract,除非未来真实可知)
```

## 6. ForecastArtifact-v1 Materialization(§10)

```text
3.0 输出 → v1 17 字段全量物化 PASS
forecast_fingerprint = e928e215aa50eec0f55c8926e00528defd96abf6253a2bee8ed309318cfa7068
无交易语义字段(forbidden 检查通过)
```

## 7. 2.5 vs 3.0 Foundation Comparison

见 `foundation-comparison.json`(14 维度;无 alpha 排名)。核心事实:
- 确定性:2.5 bitwise PASS / 3.0 bitwise PASS(CPU)
- multivariate:2.5 无 / 3.0 语义 UNCERTAIN
- license:2.5 Apache-2.0 / 3.0 non-commercial(personal-use 语义需 legal review)
- ForecastArtifact-v1:两者均可物化

## 8. Final State

```text
RCS-14c = FOUNDATION CONDITIONAL
TIMESFM_3_RUNTIME_READY = TRUE
TIMESFM_3_DETERMINISM = PASS(bitwise)
TIMESFM_3_MULTIVARIATE = EXECUTED / SEMANTICS UNCERTAIN
TIMESFM_3_COVARIATES = PASS(past-only)
FORECASTARTIFACT_V1 = PASS(3.0 + 2.5 均可物化)
2.5 = BASELINE(升级后类保留,无回归)
Research Run = NOT RUN   Candidate = NONE   Certification = NOT RUN
Production = UNCHANGED   Frozen Zone = ZERO-DIFF
```

## 9. Blockers → Human Gate

```text
1. 3.0 variate-channel multivariate 语义 = UNKNOWN(需官方文档/方法确认)
2. 3.0 license 的 personal-automation-trading 语义 = LEGAL REVIEW UNKNOWN
3. timesfm 库升级的环境副作用(click 8.5.0 vs semgrep)已记录,由 Human 处置
```

## 10. Next Legal Action

```text
Human 决策:
(a) 接受 3.0 = PRIMARY(单变量 Foundation READY)+ multivariate 语义待官方澄清
    → RCS-15(Jev/Decision Validation,spec 前提 = Human 提供)
(b) 优先澄清 3.0 multivariate 语义(官方渠道)后再授权
(c) License/法律审查(3.0 non-commercial × 个人自动化交易语义)
未决定前:HARD STOP,零下游动作。
```
