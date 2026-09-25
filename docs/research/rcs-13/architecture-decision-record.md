# RCS-13 — Architecture Decision Record(PROPOSAL — PENDING_HUMAN)

- Date (UTC): 2026-09-25
- Status: PROPOSED(全部 Decision 为 Human Gate 项,无一自动生效)

## ADR-1 Forecast Foundation Layer(TimesFM)

```text
POSITION: Research Plane 的 Forecast Foundation Layer(layer2_forecast 的正式化)
AUTHORIZED OUTPUT: ForecastArtifact(见下)—— 仅进入 Research/Evidence 链
FORBIDDEN: 直接 TradeIntent / 直接 Candidate / 进入 Production 路径
MODEL POLICY(Human 分叉):
  3.0(google/timesfm-3.0-pytorch)= 研究用(权重 non-commercial license;
      production/commercial 禁止 —— 官方 README 明示)
  <=2.5(Apache-2.0)= 唯一可走生产侧的版本(能力弱于 3.0)
  → 若未来生产需要 forecast 能力,必须另行 license 或模型选择决策
ForecastArtifact(REQUIRED fields):
  forecast_id, model_id, model_version, as_of(= 数据 availability time,
  采用 provider received_time 语义,与 received_time<=entry_time 同源),
  symbol, venue, input_window, forecast_horizon, forecast_frequency,
  forecast_value, forecast_direction, uncertainty(quantiles/interval,
  语义以模型卡为准), input_fingerprint, forecast_fingerprint, created_at
FORBIDDEN fields: position/size/order/venue routing 任何交易语义
PT CONTRACT: data_availability_timestamp <= forecast_created_at <= entry_time;
  输入窗口只含 availability <= as_of 的行;OOS 评估使用冻结版本的
  ForecastArtifact(模型/版本不可回改)
```

## ADR-2 Decision/Qualification Layer(Jev)

```text
POSITION: Decision/Qualification 消费层 —— 消费 ForecastArtifact + market context
  + evidence,输出 DecisionArtifact;决不直接执行交易
PREREQUISITE(进入 Evidence 链的硬条件):
  确定性可 replay(温度 0/固定种子)、model+version 绑定、
  输入 fingerprint 绑定、决策全量记录、fail-closed
DecisionArtifact(REQUIRED):decision_id, research_unit_ref, hypothesis_id,
  forecast_refs[], evidence_refs[], decision, qualification_state, rationale,
  uncertainty, model_id, model_version, input_fingerprint, decision_fingerprint,
  created_at
FORBIDDEN:position/order/venue 字段;promotion 语义;绕过
  Qualification/Certification 的任何字段
UNKNOWN:Jev 本体(接口/模型/机制)—— 仓库零证据,需 Human 提供 spec
```

## ADR-3 架构选项(比较,无排名)

```text
A Loose Coupling:TimesFM→ForecastArtifact→Jev→DecisionArtifact→Research
  优点:治理最简、可逆;缺点:每 hypothesis 重复 forecast 计算
B Research-Native:Forecast/Decision/Evidence 层挂在 Research Unit 内
  优点:与既有 unit/admission/LOCK 生命周期同构;缺点:forecast 复用受限
C Shared Forecast Foundation:单一基础层服务多 hypothesis(各自 Jev)
  优点:经济;缺点:模型缺陷跨 hypothesis 污染 + 3.0 license 使生产侧不可行
失败模式矩阵、PT/leakage contract、boundary 表:见 architecture-audit-report.md
```

## ADR-4 与主线的兼容性

```text
保持不变:Research→Evidence→Qualification→Candidate→Certification→
  Production Strategy Authority→StrategyDecision→TradeIntent→Policy/Risk/HITL→
  OMS→Binance→Execution Truth→EconomicSample→Evaluation/Evolution
扩展点:layer2_forecast(Forecast Foundation);新增 Decision Layer(研究侧)
禁止出现:TimesFM/Jev 于 layer5_execution、Production Authority、
  Certification plane、StrategyDecision/TradeIntent 生成路径
兼容结论:A/B 均不冲突;C 在生产侧与 3.0 license 冲突
```

## ADR-5 Next Gates(PROPOSED)

```text
RCS-14 Forecast Foundation Validation(需 D1 决策):
  ForecastArtifact 试运行(2025-01→cutoff 已有 Binance-native OHLCV/funding/OI
  作 covariates)、PT/leakage audit、replay 验证 —— 不做 alpha 判断
RCS-15 Decision/Qualification Validation(需 D2 + Jev spec):
  DecisionArtifact 契约试运行 + determinism audit
两 Gate 均止于 LOCK/Run 之前。
```
