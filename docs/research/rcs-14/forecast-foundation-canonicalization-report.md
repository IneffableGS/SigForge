# RCS-14b — Forecast Foundation Canonicalization & Controlled Replay Report

- Date (UTC): 2026-09-25
- HEAD: `e458222b…`(master, ahead 3;worktree 271 = 49 mod / 222 untracked 既有;本轮新增 4 件:canonical 模块 + 测试 + schema + replay results + 本报告;零 Frozen Zone)
- Gate basis:D1' APPROVED(ForecastArtifact canonicalization)/ D1'' REVISED(3.0=PRIMARY candidate,2.5=BASELINE)/ D3 APPROVED(Forecast Foundation Contract)/ PT contract(§13 冻结)

## 1. ForecastArtifact Canonicalization = DONE

```text
module  = src/sigforge/layer2_forecast/forecast_artifact.py
tests   = tests/test_forecast_artifact.py → 4 passed
契约    = data/research../rcs-14/forecast-artifact-schema.json(forecast-artifact-v1)
字段    = 必备 17(含 as_of/data_availability_timestamp/input_fingerprint/
          forecast_fingerprint/model_version/checkpoint_identity)
禁止字段= 14 项交易语义(position/side/order/... /promotion_to_*)fail-closed
 fingerprints = input_fingerprint(symbol/venue/as_of/availability/frequency/
          window/rows 逐行绑定)+ forecast_fingerprint(self-excluding canonical)
```

## 2. Controlled Replay — TimesFM-2.5(FACT)

```text
input   = BTCUSDT 1h closes[-1024:],as_of=2026-08-20T22:00Z(Binance-native 既有数据)
ifp     = 3048dc323a8ab23a…
model   = google/timesfm-2.5-200m-pytorch(load 7.4s,已缓存)
Run A vs Run B(same input/model/config/env):path + quantiles + return 全等
  → REPLAY DETERMINISTIC = PASS(实证,非仅配置声明)
return  = -0.011204(路径终点收益;仅记录,非 alpha 判断)
forecast_fingerprint(2.5 artifact)= e4ca7a4834a9ed52276dfec57ad81c1ef035f7bdfa1d148f6ed800d4734e9f72
```

## 3. TimesFM-3.0 Replay = BLOCKED

```text
尝试:TimesFM_2p5_200M_torch.from_pretrained("google/timesfm-3.0-pytorch")
结果:RuntimeError missing keys(tokenizer.hidden_layer.weight/bias 等)
      → 3.0 架构(Stacked Mixing Transformer + tokenizer)与已安装
        timesfm 包(2.5 类)不兼容
→ 3.0 replay = BLOCKED;需升级/安装 3.0 兼容库 = HUMAN_ACTION_REQUIRED
      (属环境变更,超出本 Sprint 授权)
```

## 4. 2.5 vs 3.0 Foundation Comparison(受控,非 alpha)

| 维度 | 2.5(实证) | 3.0(文档) |
|---|---|---|
| 定位 | BASELINE/COMPATIBILITY | PRIMARY CANDIDATE |
| license | Apache-2.0 | **non-commercial v1.0**(个人用途语义 = LEGAL REVIEW UNKNOWN) |
| 单变量 close 预测 | PASS(确定性实证) | 未知(库不兼容) |
| quantiles | PASS(continuous quantile head) | config 声明 q10–q90 |
| multivariate(≤32 var)+ covariates | 不支持 | 支持(官方声明;config max_variates=32) |
| deterministic | 实证 PASS | config 声明 true(未实证) |
| 可加载性 | PASS | FAIL(需新库) |

## 5. Legacy Adapter Boundary(FACT,不修改)

```text
forecast_to_prediction(trend→LONG/SHORT/NEUTRAL)被调用链:
  decision_pipeline.py 与 trade_service.py(LEGACY PRODUCTION COUPLING,已记录)
Canonical ForecastArtifact 与 Legacy RawForecast 分离:
  Canonical → Research/Evidence;Legacy RawForecast → legacy adapter boundary
其背后模型(data/models/*.joblib)为退化工件(direction_accuracy=0.0,
  brier≈1.0,calibrated=false)→ 该桥当前实际承载的"智能"为零,
  风险 = 既有生产语义耦合,修复属后续治理 Sprint
```

## 6. PT Contract(冻结,实现于 canonical 模块)

```text
T_exchange <= T_available <= T_forecast_created <= T_entry
input 行 availability <= as_of;exchange_ts<=as_of 但 received_time>as_of
  → LOOK-AHEAD FAIL(对 CHD 源强制;Binance 官方源近似等号)
canonical input_fingerprint 绑定 availability boundary(as_of 改变→fp 改变)
```

## 7. Determinism

```text
2.5:PASS(实证;seed 无关,模型推理确定性;torch/compile 配置已记录)
3.0:UNKNOWN(未加载)
```

## 8. Jev

```text
状态 = OUT OF SCOPE(仓库零证据;spec 未提供)
未来路径:Jev 消费 ForecastArtifact(canonical,禁止交易语义)→
  DecisionArtifact → Research Evidence;determinism 契约为其硬前提
```

## 9. Final State

```text
STATE B — FOUNDATION CONDITIONAL
ForecastArtifact = CANONICAL(契约+实现+测试)
PT = PASS(冻结契约)
Input Fingerprint = PASS(确定性+敏感性 4 测试)
Forecast Fingerprint = PASS(self-excluding,敏感性验证)
Replay 2.5 = PASS(确定性实证)
Replay 3.0 = BLOCKED(库不兼容 → HUMAN_ACTION)
Determinism 2.5 = PASS(实证)/ 3.0 = UNKNOWN
Multivariate/Covariates = 3.0 能力已证(文档),验证 = BLOCKED(同上)
Legacy Bridge = 已记录(LEGACY PRODUCTION COUPLING,未修改)
剩余 blocker = timesfm 库升级(Human 授权环境变更)+ 3.0 加载路径
```

## 10. Next Legal Action

```text
Human Gate:批准 timesfm 库升级/3.0 加载路径(环境变更授权)→
  RCS-14c(3.0 replay + foundation comparison 补全);
或接受 2.5 为 baseline、3.0 候选状态保持 CONDITIONAL → 进入 RCS-15
  (Jev/Decision Validation,前提 = Human 提供 Jev spec)。
未决定前:HARD STOP,零下游动作。
```
