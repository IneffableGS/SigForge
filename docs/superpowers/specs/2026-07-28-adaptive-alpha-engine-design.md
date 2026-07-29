# Adaptive Alpha Engine (AAE) Phase — Design Spec

> **文档类型**：Architecture Design Spec（brainstorming → 待评审，非实现）
> **日期**：2026-07-28
> **作者身份**：Chief Quant Architect / Principal Engineer
> **阶段更名**：原 "Phase 3" → **Adaptive Alpha Engine Phase（AAE Phase）**
> **核心约束**：不破坏 Execution Truth / OMS Contract / Risk Gate / Safety State Machine / Fill-Outcome 数据链路
> **本阶段唯一目标**：从"能安全交易"演进到"能判定 Alpha 是否真实存在"——建裁判与记分牌，不建选手。

---

## 0. 摘要

SigForge 的执行层（Native OMS + Binance Spine + Truth + SCAS + Kill Switch）已完成并冻结。
合同脊柱（`Prediction → AlphaAssessment → SignalBundle → TradeIntent → PolicyVerdict → Outcome`）
已在 `contracts/` 中预埋，但标注"M1 仅类型未接线"。

因此 AAE Phase 的本质**不是新建 Alpha 范式**，而是：

> 给已有合同接线并建立"可证伪、可回测、可解释、可撤销、可迭代"的 Alpha 验证闭环。

AAE Phase 3A 的唯一目标是建立 **裁判（Governance 门槛）+ 记分牌（AlphaScorecard）+ 可证伪假设库（Hypothesis Registry）**。
本阶段**不追求盈利**，只追求"具备可验证盈利的能力"。

---

## 1. 阶段定位与边界

### 1.1 In Scope（3A）
- Alpha 假设登记表（≥10 条储备，五要素证伪结构）
- 验证记分牌补齐：walkforward 加 Sharpe/MaxDD/Calmar，IC 加 IC_IR，Stability 复用 decay
- `AlphaScorecard` 聚合器（裁判单一真相面）
- Alpha Governance 门槛冻结为 ADR
- 从储备中挑最高置信的首批假设（H01/H02/H03）跑 OOS 验证

### 1.2 Out of Scope（明确不做）
- 不写 Prediction v2 / Strategy Bandit / Orderbook Alpha 的生产代码（3B 及以后）
- 不碰任何冻结区：Execution Truth / OMS / RiskGate / Safety SM / Fill-Outcome
- 不引入 Deep RL / LLM 直接交易决策 / 分布式复杂架构 / 过度 Agent 化

### 1.3 五项原则贯彻
| 原则 | 3A 如何兑现 |
|---|---|
| 可验证 | 每条假设五要素 + 门槛表硬判定 |
| 可回测 | 复用 walkforward + IC 基座，补齐风险指标 |
| 可解释 | factor_attribution 经 `Prediction.extensions` 引用链留痕 |
| 可撤销 | 全部新增为可选字段/新函数，无 schema 迁移，旧测试全绿 |
| 可迭代 | 假设库 status 流转；记分牌复用于后续每个 Alpha |

### 1.4 Prediction v2 字段落点（对齐 ADR-0301）

grill 评审已定案：`expected_drawdown` 与 `regime_probability` 采用**强类型可选字段**
直接加入 `contracts/prediction.py::Prediction`（默认值保证向后兼容），
**不走 extensions 灰度**。此为合同脊柱变更，依据 ADR-0301。

- `expected_drawdown: float | None = None`
- `regime_probability: dict[str, float] = {}`

估算口径（grill 定案，修正原 p05 错误）：`expected_drawdown` 存**正数幅度**，由分位数派生——LONG 用 `abs(p10-p50)/p50`，SHORT 用 `abs(p90-p50)/p50`（`Forecast.quantiles` 实际键为 p10/p50/p90，无 p05）。缺分位数 → `None` + 留痕。
向后兼容由回归测试保证（旧 Prediction 反序列化不报错）。
---

## 2. Alpha 假设登记表

### 2.1 五要素证伪结构（登记强制标准）
| 字段 | 含义 |
|---|---|
| `hypothesis_id` | 唯一编号（AAE-Hxx） |
| `source` | 因子/信号来源（须映射现有能力或标注数据缺口） |
| `expected_direction` | 预期方向逻辑 |
| `regime` | 生效市场状态 |
| `falsifiable_ic` | 可证伪 IC 区间（目标值 + 无效阈值） |
| `kill_condition` | 失效判死条件 |

附加治理字段：`data_readiness` / `horizon` / `status`（backlog/validating/passed/shadow/small_capital/production/killed）/ `priority`。

### 2.2 储备候选清单（H01–H12）
| ID | source | regime | horizon | data_readiness | 首批? |
|---|---|---|---|---|---|
| H01 | funding_zscore 极端回归 | high_vol / range | 4–8h | 已接入 | 是 |
| H02 | oi_change_24h + 价格背离 | trending | 12h | 已接入 | 是 |
| H03 | btc_corr_7d / dominance 切换 | 全 regime | 24h | 已接入(graph) | 是 |
| H04 | liq_bias 清算瀑布前动量 | high_vol | 1–4h | 已接入 | 候补 |
| H05 | volume_ping_1h / CVD 方向 | 全 regime | 1h | 已接入 | 候补 |
| H06 | long_short_ratio 反向 | range | 8h | 已接入 | 候补 |
| H07 | exchange_netflow_proxy | trending | 24h | 代理值 | backlog |
| H08 | macro_news_sentiment 事件 | event_risk | 6h | 已接入 | backlog |
| H09 | rsi_14 极值均值回归 | range | 4h | 已接入 | backlog |
| H10 | ma_dev_20 趋势延续 | trending | 12h | 已接入 | backlog |
| H11 | etf_flow_24h 流入动量 | 全 regime | 24h | 文件缓存 | backlog |
| H12 | term_consistency 多周期一致 | trending | 12h | 已接入(Forecast) | backlog |

### 2.3 首批三条完整五要素登记

**AAE-H01 — Funding 极端均值回归**
- source: `funding_zscore`（`layer2_factor/registry.py::compute_derivatives`）
- expected_direction: funding_zscore 极端为正（拥挤多头）→ 预期前向收益为负（回归下跌）；极端为负反之
- regime: `high_volatility` / `range`
- falsifiable_ic: 目标 |IC| > 0.03；|IC| < 0.01 判无效
- kill_condition: 滚动 30 天 IC 符号翻转，或 OOS IC < IS 的 50%

**AAE-H02 — OI 背离动量**
- source: `oi_change_24h` + 价格方向（`compute_derivatives` + OHLCV）
- expected_direction: 价格上行且 OI 放大 → 趋势延续做多；价格上行但 OI 收缩 → 背离，趋势衰竭
- regime: `trending`
- falsifiable_ic: 目标 IC > 0.025；< 0.01 判无效
- kill_condition: 滚动 30 天 IC 符号翻转，或单窗口 direction_accuracy < 0.45

**AAE-H03 — BTC Dominance / 相关性切换**
- source: `btc_corr_7d`（`layer2_graph/features.py`）
- expected_direction: alt 与 BTC 相关性骤降 + BTC 走强 → alt 相对弱，做空 alt/做多 BTC 方向偏移
- regime: 全 regime（切换点触发）
- falsifiable_ic: 目标 |IC| > 0.02；< 0.008 判无效
- kill_condition: 滚动 30 天 IC 符号翻转，或 sample_n < 最小样本阈值持续两窗口

---

## 3. 验证记分牌补齐

### 3.1 已核查的基座缺口
- `ForecastWalkForward`（`layer2_forecast/walkforward.py`）：有 direction_accuracy + baselines（momentum/buyhold），**无 Sharpe/MaxDD/Calmar**。
- `ic.py`（`layer2_factor/ic.py`）：有横截面 Pearson IC，**无 IC_IR**。
- Governance 门槛表中 Sharpe/MaxDD/Calmar/IC_IR 目前**全部无实现**。

### 3.2 补齐范围（新增计算，向后兼容）
| 指标 | 定义 | 接线位置 | 改动性质 |
|---|---|---|---|
| IC_IR | mean(IC) / std(IC) | `layer2_factor/ic.py` 新增 `information_ratio()` | 纯新增函数 |
| Sharpe | mean(ret)/std(ret) × sqrt(周期) | `layer2_forecast/walkforward.py` | `WalkForwardResult` 加可选字段 |
| MaxDD | 累计收益曲线最大回撤 | 同上 | 同上 |
| Calmar | 年化收益 / MaxDD | 同上 | 同上 |
| Stability | 滚动 IC 符号一致率 | 复用 `layer7_evolution/alpha/decay.py` | 复用/扩展 |

### 3.3 AlphaScorecard 聚合器（裁判单一真相面）
新建 `layer7_evolution/alpha/scorecard.py`，聚合上述全部指标为一个可序列化评分对象：

```
AlphaScorecard:
  hypothesis_id: str
  ic_mean: float | None
  ic_ir: float | None
  sharpe: float | None
  max_dd: float | None
  calmar: float | None
  stability: float | None
  decay: float | None
  sample_n: int
  is_oos: Literal["IS", "OOS"]
```

原则：
1. 全部新增为可选字段/新函数——`WalkForwardResult` 加 `sharpe/max_dd/calmar` 默认 None，旧调用零影响。
2. 记分牌是纯计算层——不触碰冻结区，不产生 TradeIntent，只读历史面板/OHLCV。
3. 单一入口——Governance 门槛判定只读 `AlphaScorecard`，不各自算指标。

### 3.4 文件级改动预览（非实现）
| 文件 | 改动 | 冻结区? |
|---|---|---|
| `contracts/prediction.py` | 新增 2 可选强类型字段（ADR-0301，合同脊柱变更，非冻结区） | 否 |
| `layer2_factor/ic.py` | 新增 `information_ratio()` | 否 |
| `layer2_forecast/walkforward.py` | `WalkForwardResult` 加 3 可选风险字段 + 派生 | 否 |
| `layer7_evolution/alpha/scorecard.py` | 新建 `AlphaScorecard` | 否 |
| `layer7_evolution/alpha/decay.py` | 复用/扩展 stability | 否 |
| `tests/` | 各指标单测 + 已知序列对拍 | 否 |

---

## 4. Alpha Governance 门槛 + 晋级流程

### 4.1 晋级流程（每级硬门禁，用 status 追踪）
```
backlog → validating → passed → shadow → small_capital → production
                ↓（任一门槛不过）
              killed（记录 kill_condition 触发原因）
```

### 4.2 门槛阈值表（拟冻结为 ADR，crypto 高噪声偏保守）
| 阶段跃迁 | 指标门槛 | 记分牌来源 |
|---|---|---|
| validating → passed | IS IC_mean > 0.02 且 IC_IR > 0.3 | ic.py |
| | OOS IC ≥ IS 的 50%，无单窗口崩溃 | walkforward.py |
| | Sharpe > 1.0、MaxDD < 20%、Calmar > 0.5 | AlphaScorecard |
| passed → shadow | 上述全绿 + 五要素完整 | 登记表校验 |
| shadow → small_capital | 纸面 ≥ 200 样本，paper-live gap 可控 | paper_live_gap.py（已有） |
| small_capital → production | 小资金 live IC 符号与 shadow 一致 + AlphaGate.allow=True | native_projection.py + gate.py（已有） |
| 任意 → killed | 滚动 30 天 IC 符号翻转 / 触及 decay_halt_threshold | decay.py（已有） |

### 4.3 进实盘充要条件（写死）
OOS Sharpe > 1.0 且 MaxDD < 20% 且 IC_IR > 0.3 且滚动 IC 稳定 且 Shadow ≥ 200 样本达标 且衰减未触发 halt。
任一不满足 → 停留上一级或判 killed。

### 4.4 ADR 清单
- ADR-AAE-01：AAE Phase 定位——建裁判不建选手，不碰冻结区
- ADR-AAE-02：五要素可证伪假设结构为登记强制标准
- ADR-AAE-03：门槛阈值表为 Alpha 准入唯一裁判，绕过=违规
- ADR-AAE-04：AlphaScorecard 为记分牌单一真相面
- ADR-AAE-05：TradeIntent 仅在 3C 需加 strategy_source，须独立 ADR（不在 3A）

---

## 5. 3A 落地顺序与交付

### 5.1 "接下来先做什么"——严格执行顺序（依赖敏感）
```
1. 写 spec 文档 + Alpha 假设登记表（本文档）
2. 冻结 5 条 ADR
3. 补齐记分牌：IC_IR → walkforward 风险指标 → AlphaScorecard 聚合器
4. 用 H01/H02/H03 跑首批 OOS 验证，产出真实记分牌数字
5. 按门槛表判定 H01/H02/H03 的 status（passed / killed）
6. 3A 复盘 → 决定 3B 是否上第一个生产 Alpha（Prediction v2）
```
核心纪律：第 3 步（补记分牌）必须先于第 4 步（跑验证）——先有裁判，再上选手。

### 5.2 交付物清单
- 本 spec（`docs/superpowers/specs/2026-07-28-adaptive-alpha-engine-design.md`）
- Alpha 假设登记表（本文档第 2 节，≥10 条）
- 5 条 ADR
- 记分牌补齐（ic.py / walkforward.py / 新建 scorecard.py + 测试）
- H01/H02/H03 首批 OOS 验证报告

### 5.3 验收标准
- 登记表 ≥ 10 条，每条五要素完整、可证伪
- AlphaScorecard 能对任一因子输出 IC/IC_IR/Sharpe/MaxDD/Calmar/Stability 全套数字，且对已知序列可对拍复现
- H01/H02/H03 有真实 OOS 数字并按门槛表得出 status
- 全程零冻结区改动；新增均为可选字段/新函数；旧测试全绿

### 5.4 禁止事项
- 不写 Prediction v2 / Bandit / Orderbook 生产代码
- 不碰 Execution Truth / OMS / RiskGate / Safety SM / Fill-Outcome
- 不为凑 Alpha 放松门槛阈值（阈值改动须走新 ADR）

---

## 6. 风险清单
| 风险 | 等级 | 缓解 |
|---|---|---|
| 记分牌指标实现有 bug 导致误判 Alpha | 中 | 对已知序列对拍复现；单测覆盖边界 |
| 历史面板数据密度不足，OOS 样本太小 | 中 | 门槛表设 min sample_n；不足则判 backlog 不判 passed |
| 假设事后编故事（p-hacking） | 中高 | 五要素须在跑验证前登记；kill_condition 前置写死 |
| WalkForwardResult 加字段影响下游 | 低 | 全用可选默认 None + 向后兼容测试 |
| 触碰冻结区 | 零 | 3A 完全不涉及 L5 |
| crypto 非平稳导致 IS 好 OOS 崩 | 中高 | 强制 OOS ≥ IS 50% 门槛；Stability 符号一致率把关 |

---

## 7. 转交
本 spec 评审通过后，下一步 **invoke writing-plans skill** 生成 3A 实现计划。
本文档不含生产代码，不是实现。writing-plans 是唯一后继 skill。
