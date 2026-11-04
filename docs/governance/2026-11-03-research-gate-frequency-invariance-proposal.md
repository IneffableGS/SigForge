# HG-GATE-1103 — 研究门槛改为与周期无关（22 bps 的重构提案）

> **类型：** Human Gate 决定记录 + 实施授权
> **日期：** 起草 2026-11-03；批准 2026-11-04
> **状态：** **已批准**。所有者 2026-11-04 的原话："全部批准"（针对 §7 的三项待决事项）。
> **approved_by：** IneffableGS（仓库所有者）。由 AI 助手起草，只负责记录决定。
> **涉及受保护阈值：** 22（`PRODUCTION_MIN_EDGE_BPS`）。按 CLAUDE.md，变更需要本 Human Gate 加 `CHANGE-LEDGER.md` 记录。50 / 200 / 35 / 3 不在本提案范围内。

## 1. 摘要

- **两个缺陷：**
  - 22 bps 按其推导（17 bps 保守成本 + 5 bps 统计缓冲）本应是毛收益门槛，实际却用在已扣成本的净收益上，**成本被扣了两次**。
  - 它是"每期" bps，**门槛的严格程度随持有周期变化**：对 1 小时、4 小时的单元，等价于要求年化净收益的置信下限达到 1,927% / 482%。OI-02 修正 Sharpe 门槛时已经识别过同类问题，但当时把 22 bps 排除在范围外。
- **提案：** 今后新预注册的研究单元改用一组与周期无关的门槛（§4）。
  - 已冻结的单元不变。
  - 认证和生产路径上的 22 bps 本次也不变：等第一个通过新门槛的单元在报价模拟账户中测到真实成本后，再另做决定（§5）。
- **不是放水：** 用历史记录核对（§6）。新门槛不会把任何历史 FAIL 改判为 PASS。旧门槛下唯一机械通过的 H-XSEC k24-h24，在新门槛下会因多重检验校正而 FAIL。

## 2. 22 bps 的来源与用法（FACT）

| 事实 | 位置 |
|---|---|
| 2026-08-16 由提交 `59d70415`（"unify production min-edge contract"）统一为 `PRODUCTION_MIN_EDGE_BPS = 22.0`，`AlphaSettings.min_edge_bps` 的默认值由 8 改为 22 | `layer7_evolution/alpha/production_contract.py`、`core/config/settings.py` |
| 推导：`conservative_tca()` 的成本 = 手续费 10（VIP0 吃单 0.05% × 2）+ 价差 1.5 + 滑点 3 + 6 小时资金费率 1.5 + 冲击 0.5（< 10 USDT 名义）+ 精度 0.5 = **17**；`min_edge_bps = total cost + buffer` = 17 + 5 = **22** | `layer7_evolution/alpha/evidence_pipeline.py:354` |
| 语义登记："17.0 conservative TCA + 5.0 statistical buffer = 22.0 threshold" | `application/cost_semantics.py`（`production_min_edge_22`） |
| 实际比较：`edge = mean - cost_bps`，再判 `edge - 1.96·se >= 22` | `evidence_pipeline.py:310–316` |
| 研究门槛：净收益 CI 下限 ≥ 22（每期） | `h_xrev.py`、`h_newinfo.py`、`h_hlpos.py` 等单元，`research_certification.py` |
| 生产路径：`StrategyEngine` 在 `ci_low_bps < 22` 时拒绝；冻结区 `config/small_live/sigforge.yaml` 中 `alpha.min_edge_bps: 22` | `application/strategy_engine/engine.py:77` |
| 从未被评估过：两份 22 bps 统计审计都把它列为冻结项（"22 bps is treated as FROZEN. This audit does not evaluate or change it"） | `docs/system-reconstruction/18-22bps-statistical-decision/` |

## 3. 缺陷分析

### 3.1 成本扣了两次（FACT，由代码推出）

22 已经包含 17 bps 成本，又被用在扣过成本的净收益上，所以：

| 交易形态 | 毛收益 CI 下限的实际要求 | 按推导原意应为 |
|---|---|---|
| 单笔往返（成本 17） | ≥ 39 bps | ≥ 22 bps（即净收益 CI 下限 ≥ 5） |
| 多空组合满换手（成本 34） | ≥ 56 bps | ≥ 39 bps |

### 3.2 严格程度随周期变化（FACT，代数推导）

用 T 年数据评估时，"每期净收益 CI 下限 ≥ 22 bps"等价于"年化净收益 CI 下限 ≥ 22 bps × 每年期数"：

| 每期长度 | 每年期数 | 等价的年化净收益下限 | 在途单元（已冻结，不受本提案影响） |
|---|---|---|---|
| 1 小时 | 8,760 | ≈ 1,927% | H-OFLOW-1H |
| 4 小时 | 2,190 | ≈ 482% | H-XREV-4H、H-NEWINFO 三个单元 |
| 1 天 | 365 | ≈ 80% | H-HLPOS-24H |
| 1 周 | 52 | ≈ 11.4% | — |

在高频一端，这个要求在结构上几乎无法满足（推断，由上式直接推出）。在低频一端，它对评估结果影响不大，因为那里真正的约束是 CI 的宽度：CI 有多宽，取决于收益的波动和评估期长短（见 07 文档"H-LOWVOL-1W 功效核算与决定"）。

### 3.3 一个数承担了三件事

成本可能被低估、统计上是否显著、经济上是否值得做，三件事现在都由"CI 下限 − 22"这一个数决定，哪件都管不准。成熟做法是三件分开管：
- 成本不确定用成本压力测试；
- 多重检验用试验次数校正（Holm、DSR）；
- 经济上值不值得做用与周期无关的指标（年化 Sharpe）。

### 3.4 成本模型的适用场景

17 bps 对应一种具体场景：VIP0 吃单、约 6 小时持有、名义金额 < 10 USDT。OI-06 实测：1,000 USDT 时 p90 ≤ 16.6 bps，100,000 USDT 时多数山寨币为 19–56 bps。"按实际成交量测成本"属于成本模型的问题，应在成本模型里解决，不应靠门槛里多加的那 5 bps 去兜底。

### 3.5 外部对照（详见 `docs/research/global-quant-platform-benchmark/`）

- LEAN、NautilusTrader、Qlib、Freqtrade、VeighNa 都没有研究层的最低边际门槛。
- Hummingbot 的 `min_profitability` 作用在**单笔交易层面**：预期利润超过成本加余量才下单。这正是 22 的推导原意。
- WorldQuant BRAIN 的提交标准（公开资料，凭记忆，以官网为准）用的是年化 Sharpe、fitness、换手区间和相关性。
- 学术界用 t ≥ 3、Deflated Sharpe 和最短记录长度。
- 没有一个体系用"每期固定 bps 的 CI 下限"作研究门槛。

## 4. 提案：与周期无关的研究门槛（适用于本决定之后新预注册的单元）

一个期 = 预注册声明的持有期，各期互不重叠。成本按实际换手扣除，每单位名义往返成交扣 `PRODUCTION_CONSERVATIVE_TCA_BPS` = 17 bps；多空组合满换手为 34 bps。

| 条件 | 定义 | 管的是什么 | 与现状的关系 |
|---|---|---|---|
| G1 样本量 | n ≥ 50 期 | 最低样本 | 不变（受保护的 50） |
| G2 净收益显著为正 | 净收益均值的**双侧** 95% 时间块 bootstrap CI 下限 > 0（`time_block_bootstrap_mean_ci`，seed 0，2000 次重抽样，块长在预注册中声明） | 统计上是否真实 | 取代"CI 下限 ≥ 22"。仍用双侧 95%，不改为单侧：单侧会更松（见 22 bps 统计决策分析 §1 第 4 点） |
| G3 成本稳健 | 成本加倍（每单位名义往返 34 bps）后，净收益均值 > 0 | 成本被低估 | 取代 22 中隐含的成本余量，并且显式可查 |
| G4 多重检验 | 一份预注册同时冻结 k > 1 个单元时，对 G2 做 Holm 校正（基于 bootstrap p 值）；k = 1 时不校正 | 一次测多个 | 新增（H-NEWINFO 族这类情况此前没有校正） |
| G5 经济意义 | 年化 Sharpe（不重叠期，点估计）> 1.5 | 值不值得做 | 沿用 OI-02 已批准的口径 |

**输出与 fail-closed：**
- 输出只能是 `PASS` / `FAIL` / `INVALID` / `EVIDENCE MISSING`。
- 任何一项为 UNKNOWN（例如持有期未声明，无法年化）都视为证据不足，**永远不会判为 PASS**。

**对预注册的新要求**（来自 H-LOWVOL-1W 的教训）：
- 冻结前必须附功效核算：按发现阶段的效应和 0.5 倍效应，分别估计单次评估的通过概率，并写明评估长度。
- 必须写明发现阶段的累计试验次数和 DSR。
- 通过概率多低就不该冻结，由所有者逐案决定，本提案不设数值。

**与周期无关的含义：** 在 G2 下，用 T 年数据通过，相当于实现的年化 Sharpe × √T > 1.96。例如 1 年数据需要 Sharpe > 1.96，2 年需要 > 1.39；再加上 G5 的 > 1.5。这对 1 小时单元和周度单元是同一个标准。

## 5. 范围与分阶段

| 对象 | 本提案批准后 |
|---|---|
| 已冻结单元（H-XREV-4H、H-NEWINFO 三个单元、H-HLPOS-24H、H-OFLOW-1H 及更早的单元） | **不变**。它们的预注册和锁文件写明 22 bps 为绝对门槛，更改会使单元作废。按原门槛完成单次评估 |
| 新预注册单元的研究门槛 | 改用 §4 |
| 认证（`research_certification`）与生产（`StrategyEngine`、`trade_service`、`config/small_live`） | **本次不变**，仍要求净收益 CI 下限 ≥ 22。通过新研究门槛的单元先进入报价模拟账户影子运行（07 DP-9，只用 paper），测量真实价差、滑点和资金费率；拿到这些证据后，再另做一个 Human Gate 决定认证和生产口径（届时建议恢复 22 的原意：单笔预期毛收益 ≥ 成本 + 缓冲） |
| `PRODUCTION_MIN_EDGE_BPS` 常量与 `config_invariant` 检查 | 不变 |
| 冻结区 | 零改动 |
| 历史证据 | 不重算、不重判 |

这样分阶段的理由：研究门槛是当前唯一实际卡住的环节，认证和生产路径要等研究门槛通过后才会被用到。先改研究门槛，影响面最小，也不碰真实交易的授权路径；生产口径等有了真实成本证据再定。

## 6. 历史对照：新门槛会不会放过本不该放过的东西

只读取已记录的结果，没有重跑任何单元（包括 H03）。

| 单元（记录） | 记录的结果 | 旧门槛 | 新门槛 |
|---|---|---|---|
| H03-SOL-1H-V1 long（`directional_claim/long/measurement.json`） | 净 −0.17，CI 下限 −27.0，n 584 | FAIL | FAIL（G2） |
| H03-SOL-1H-V1 short | 净 −24.7，CI 下限 −55.2 | FAIL | FAIL（G2） |
| H-XSEC-4H 其余 8 格（`2026-08-27-h-xsec-official-evidence/discovery_results.json`） | OOS CI 下限全部 < 0 | FAIL | FAIL（G2） |
| **H-XSEC-4H k24-h24** | OOS 净 +223.8，CI [23.4, 374.0]，n 132；2 倍成本时 CI 下限 5.3；9 格同时预注册 | **机械通过**（之后在稳健性审查中被否：空头腿显著为负，IS 与 OOS 方向相反） | **FAIL（G4）**：9 格的 Holm 校正要求最小 p ≤ 0.0056，而按 CI 近似 z ≈ 2.2，p ≈ 0.03（推断，正态近似）。G5 的不重叠期年化无法从记录中确定，视为 UNKNOWN，同样不会 PASS |
| OI-only BTCUSDT 8h（`2026-09-02-oi-only-oos/discovery_results.json`） | OOS 净 −58.6，CI 下限 −113.8 | FAIL | FAIL（G2） |
| Experiment 1（1h 规则类） | 扣成本后 OOS 净收益不为正 | FAIL | FAIL（G2） |
| Experiment 1b（BTC / ETH / SOL，126 个格子） | 个别格子 OOS 为正（如 ETH breakout_48@4 每笔 +0.15%），但没有任何组合在 ≥ 2 个币种上验证集与 OOS 同时为正；正格子的比例不高于偶然水平 | FAIL | FAIL（G4：126 格的 Holm 校正；单格 CI 未在文档中记录，按推断） |
| Basis / carry H1–H3 | H1 毛收缩 8–20 bps，低于约 28 bps 的两腿成本；H2 / H3 符号不稳 | FAIL | FAIL（G2 / G3） |
| RG-05 v1、RG-05 v2、RG-06（42 种构造） | 没有一个单元或构造的 CI 下限 > 0（最好的分别为 −4.48、−25.80、−11.41） | FAIL | FAIL（G2） |
| 低波动探索卡（`DISCOVERY-B2/B3-1103`，不是证据） | 年化 Sharpe 0.90 / 1.28，DSR 0.63 / 0.91 | 未预注册 | 按功效要求同样不会冻结；即使冻结，G5 也不过 |

**结论：** 在全部历史记录上，新门槛没有把任何 FAIL 改判为 PASS。旧门槛下唯一机械通过的那一格，新门槛会直接判 FAIL，因为它对多重检验更严。新门槛改变的是"什么样的信号**有可能**通过"：不再在结构上排除高频单元，同时把多重检验和成本压力变成显式条件。

## 7. 待所有者决定

1. 是否批准 §4 作为新预注册单元的研究门槛（G1–G5 与预注册新要求）。
2. 是否接受 §5 的分阶段安排：认证和生产的 22 bps 本次不变，等影子运行的成本证据出来后另行决定。
3. G3 的成本倍数取 2 倍（本提案默认），还是更严的"成本加倍后 CI 下限 > 0"。

批准后的实施（另行执行，每一步单独验证）：
- 新增一个共用的门槛函数，供新单元的评估器调用，先写测试；
- 在 `docs/architecture/naming-conventions.md` §3 登记名称（建议"周期无关研究门槛"）；
- 在 `CHANGE-LEDGER.md` 记录；
- 更新知识库中描述 22 bps 的段落（`docs/system-knowledge/01`、`15`），注明新单元与已冻结单元的区别；
- 不改任何已冻结单元的源码或锁文件。

## 批准记录

- 决定：§7 三项全部批准。
  1. §4 的 G1–G5 与预注册新要求，作为本决定之后新预注册单元的研究门槛；
  2. 按 §5 分阶段：认证与生产路径的 22 bps 本次不变；
  3. G3 采用本提案默认值：成本加倍后，净收益**均值** > 0。
- approved_by：IneffableGS（仓库所有者），会话原话"全部批准"。
- 日期：2026-11-04。
- 台账：CHG-2026-11-009。

## 执行记录（2026-11-04）

| 项 | 结果 |
|---|---|
| 门槛函数 | `layer7_evolution/research/period_invariant_gate.py`：`evaluate_period_invariant_gate(family, *, period_hours, block_size)`。输入为一个族（单个单元即族大小为 1），每个持有期一条组合 `PanelTrade`；输出逐条件结果（`PASS` / `FAIL` / `UNKNOWN` / `NOT_REQUIRED`）与结论。年化 Sharpe 的门槛直接取 `ValidationPolicy.sharpe_annualized_min`（OI-02），不另设常量 |
| bootstrap 复用 | `mean_reversion_cost_sensitivity.time_block_bootstrap_mean_ci` 抽出 `time_block_bootstrap_means`（纯重构），G2 的 CI 与 G4 的 p 值来自同一组重抽样。重构前后 36 组输出（含 1、2、3 个时间戳的边界）逐值一致；已冻结单元的评估行为不变 |
| 测试 | `tests/test_period_invariant_gate.py`，9 项，先失败后通过。其中一项验证周期无关：同一个年化 Sharpe 3 的策略，用 4 小时期和周度期表达，都判 PASS |
| 不变 | `PRODUCTION_MIN_EDGE_BPS`、`config_invariant`、认证、`StrategyEngine`、冻结区、所有已冻结单元的源码与锁文件 |
| 命名 | `docs/architecture/naming-conventions.md` §3.4 登记"周期无关研究门槛" |
