# A2 迁移影响分析：现有 factor evaluator / IC 测量路径 → 泛化 hypothesis validation

> 用途：ADR Review 输入（A2_Alpha_Research_Infrastructure.md §9 EP1 前置必做项）
> 日期：2026-08-03　范围：只读调研（未修改 src/、tests/）　方法：codegraph + rg + 定向源码阅读
> 结论摘要：Gate 层（scorecard/governance）确已通用且可复用；真正硬接线的是 IC 测量层（factor panel 截面 IC vs signal-store 方向 IC 双轨）与 registry 状态回写（无持久化、无事件）。泛化风险集中在"IC 语义统一"、"样本门槛不一致"、"缺数据默认放行"、"GateSnapshot 无生产 writer"四点。

## 1. 现状清单（每个 evaluator / IC 测量路径）

### 1.1 路径 A — Factor panel IC（成熟路径，registry 绑定）
| 项 | 内容 |
|---|---|
| 位置 | `src/sigforge/layer2_factor/ic.py`、`src/sigforge/layer2_factor/research.py` |
| 职责 | 对已入库的 factor panel 做截面 IC 测量、聚合与持久化 |
| 输入 | `FactorPanelStore`（`factor_values` / `forward_returns` / `factor_ic` 三张表，`store.py:10`）、`exchange`、`factor_id`、`horizon`（如 "4h"）、`window_days` |
| 核心函数 | `compute_ic_from_store`（`ic.py:55`）；`cross_sectional_ic_at_ts`（`ic.py:39`）；`information_ratio`（`ic.py:10`）；`build_factor_report`（`research.py:220`）；`aggregate_quintile_summary`（`research.py:52`）；`_ic_series`（`research.py:90`）；`compute_ic_decay`（`research.py:111`） |
| 输出 | `FactorICResult`（ic_mean / ic_ir / hit_rate / sample_n）；`FactorReport`（IC + quintile + decay + 可选 ic_series） |
| IC 计算语义 | **截面 Pearson**：同一 ts 内所有 symbol 的 factor value 与 forward return 的 Pearson 相关系数；`pearson` 要求 n>=3（`ic.py:25`） |
| 窗口/horizon | 时间戳按 `list_timestamps(limit=max(window_days,10))` 取（`ic.py:63`），`window_days` 是"最多取多少个 ts"，非严格日历窗口；horizon 由 `forward_returns` 表显式决定 |
| 样本门槛 | `len(forward) < 3` 跳过该 ts；无任何 ts → `sample_n=0` 空结果（不抛错）；quintile 需 >=5 symbol 且 >=2 个 bucket |
| regime | 无 regime 维度（面板层不切 regime） |
| decay | 后验指标：`compute_ic_decay` 最近 15 vs 前 15 个 IC 均值差，需 >=4 样本 |
| 清洗 | 仅跳过 `forward<3` 与缺 factor 的 symbol；无 z-score 前置（Pearson 尺度不变，`zscore_cross_section` 只在 `rank.py` 使用，`ic.py` 仅 import 未用） |
| 硬接线点 | factor_id 必须是 `layer2_factor/registry.py` 的 `ALL_FACTOR_IDS`；面板数据必须由 `FactorEngine`（`layer2_factor/engine.py`）写入；IC 结果回写 `factor_ic` 表（`store.save_ic`） |

### 1.2 路径 B — Orderbook alpha（orderbook 专用，目前仅测试使用）
| 项 | 内容 |
|---|---|
| 位置 | `src/sigforge/layer7_evolution/alpha/orderbook_alpha.py` |
| 职责 | orderbook 快照 → 信号 → SignalStore；evaluate = IC 序列 → scorecard → gate → registry 回写 |
| 信号生成 | `generate_orderbook_signal`（`orderbook_alpha.py:49`）：`compute_orderbook` 产出 5 个 `ORDERBOOK_FACTOR_IDS`，固定权重合成 composite，输出 bias/confidence/composite_score/factors |
| 信号入库 | `record_orderbook_signal`（`orderbook_alpha.py:187`）：写 `SignalStore`，regime **硬编码 `'ranging'`**，`horizon_bars=6`，agent_votes 内嵌 hypothesis_id |
| 评估 | `OrderbookAlphaEvaluator.evaluate`（`orderbook_alpha.py:131`）：**输入就是现成的 IC 序列 + window_returns**（`build_scorecard` → `evaluate_gate` → `registry.update_status`，status_map: passed/killed/backlog→validating） |
| IC 计算语义 | **测量段不存在**：`evaluate` 不自己算 IC，测试中 IC 序列由调用方手工构造（`ics=[0.05,...]*50`）。文档字符串声称 "SignalStore signals → IC series"，但代码里 signal→IC 的桥只存在于 `decay.py:17 information_coefficient`（方向 IC） |
| 生产接线 | **未接线**：rg 全仓显示 `OrderbookAlphaEvaluator` / `generate_orderbook_signal` / `record_orderbook_signal` 仅出现在 `__init__.py` 导出与测试中（`test_orderbook_alpha.py`、`test_module_wiring.py`） |

### 1.3 路径 C — Factor hypothesis 评估（L3，LLM 单发 + 规则）
| 项 | 内容 |
|---|---|
| 位置 | `src/sigforge/layer3_research/hypothesis.py` |
| 生成 | `_rule_hypothesis`（`hypothesis.py:36`）：liq_bias / funding_zscore / return_7d 三选一规则；`generate_factor_hypothesis`（`hypothesis.py:63`）：LLM 单发，factor_id 限制在 `ALL_FACTOR_IDS[:20]`，失败回退规则 |
| 评估 | `evaluate_hypothesis`（`hypothesis.py:110`）：内部调 `build_factor_report`（路径 A），判据 **`abs(ic_mean) >= min_ic`（默认 0.02）且 `sample_n >= 5`**，输出 `HypothesisEvaluation`（ic_mean/ic_ir/sample_n/decay_delta/passed） |
| 与 gate 关系 | **不是 scorecard/gate 路径**：单阈值、双向（abs）、无 IR/sharpe/drawdown/stability、无 IS/OOS、样本门槛 5（远低于 gate 的 200） |
| 调用方 | 仅 `cli/factor.py::cmd_factor_hypothesis`（`factor.py:192`）；**无任何测试覆盖**（codegraph 确认） |

### 1.4 路径 D — Signal-store outcome / 方向 IC（生产在用，语义不同）
| 项 | 内容 |
|---|---|
| 位置 | `src/sigforge/persistence/signal_store.py`、`src/sigforge/layer7_evolution/signal_outcome.py`、`layer7_evolution/alpha/decay.py`、`alpha/metrics.py` |
| 写入 | `SignalStore.record`（`signal_store.py:64`）：决策信号（bias/confidence/price/regime/agent_votes）→ `analysis_signals` + `agent_outcomes`；生产写入点在 `application/factory.py` 决策循环（约 `factory.py:1360`，记录 council 报告结论 bias） |
| outcome 结算 | `SignalOutcomeService.evaluate_pending`（`signal_outcome.py:53`）：用**最新 close 作 price_after**（非严格 horizon 对齐）；`evaluate_with_price`（`signal_outcome.py:28`）：±0.2% 阈值判 bias 方向正确 → `mark_outcome`（`signal_store.py:141`） |
| IC 语义 | `information_coefficient`（`decay.py:17`）= **Pearson(bias 符号, return_pct)**——方向 IC（时序），非截面 IC；`rolling_ic_stability`（`decay.py:44`）为符号一致性 |
| 生产消费 | `AlphaDecayMonitor.decay`（`decay.py:80`，30 天窗口 / min_samples=10 / metric ic|hit_rate）→ `_build_alpha_gate`（`factory.py:193`）→ 生产 `AlphaGate.allow`（`gate.py:48`）的 decay_halt_threshold；`accuracy_summary`（`signal_store.py:179`）→ `aggregate_signal_hit_rate`（`metrics.py:85`）→ `build_alpha_metrics`/`build_alpha_report`（`report.py:36`） |
| 样本不足语义 | decay 无样本 → 返回 0.0（**不 halt，默认放行**）；`accuracy_summary` 0/0 → accuracy=0.0（非 None，报表易误读） |
| regime | record 时带 regime 字段，`evaluated_in_window`（`signal_store.py:214`）可按 regime 过滤 |

### 1.5 路径 E — Gate 层（已通用，迁移目标形态）
| 项 | 内容 |
|---|---|
| scorecard | `build_scorecard`（`scorecard.py:27`）：纯函数，`ics + window_returns → ic_mean/ic_ir/sharpe/max_dd/calmar/stability/sample_n/is_oos`；ics 空 → None；window_returns 空 → max_dd/calmar None |
| 验证 gate | `evaluate_gate`（`governance.py:23`）：阈值 `IC_MEAN_MIN=0.02 / IC_IR_MIN=0.3 / SHARPE_MIN=1.0 / MAX_DD_MAX=0.20 / CALMAR_MIN=0.5`，`min_sample_n=200`；缺失 metric 或样本不足 → backlog（仅当无 breach）；有 breach → killed；**只吃 `AlphaScorecard`，不吃 spec/方向** |
| 生产 gate | `AlphaGate`（`gate.py:38`）+ `run_alpha_gate`（`application/decision_pipeline.py:427`）：决策时 gate，吃 expected_edge_bps / composite_factor_score / min_factor_score / rr / decay——**与验证 gate 语义不同（决策 gate vs 验证 gate），不要混淆** |
| 方向语义缺口 | `evaluate_gate` 只判 `ic_mean > 0.02`（正 IC），**不结合 `AlphaHypothesis.expected_direction` / `falsifiable_ic_range`**（如 H05 news_sentiment expected_direction=short，IC 为正反而是错向） |

### 1.6 路径 F — Registry / Ledger（状态与证据层）
| 项 | 内容 |
|---|---|
| Registry | `HypothesisRegistry`（`hypothesis_registry.py:96`）：纯内存 dict；内置 H01–H05（funding_zscore / ob_imbalance / ma_crossover / volatility_breakout / news_sentiment）；`update_status`（`hypothesis_registry.py:128`）原地替换对象，**无事件、无持久化** |
| Ledger | `EvaluationLedger`（`layer7_evolution/ledger.py:24`）：append-only SQLite `evaluation_entries`；`ALPHA_KINDS`（`metrics.py:10`）= research_alpha / signal_alpha / paper_alpha / live_alpha / execution_gap |
| 生产写入 | factory 决策循环只写 `kind="signal_alpha"`（拒绝记录，`factory.py:1335`）；`research_alpha` **无任何 producer**；`alpha_gate_snapshot` 只有 `test_alpha_pruning_run.py` 写，生产无 writer（`pruning_run.py:21` 只读） |

## 2. 调用面清单

### 生产路径
| Caller | 位置 | 调用 |
|---|---|---|
| API `/factor/ic` | `api/app.py:389` | `compute_ic_from_store` |
| API `/factor/ic/summary` | `api/app.py:411` | `compute_ic_from_store`（批量） |
| API `/factor/report` | `api/app.py:444` | `build_factor_report` |
| CLI `factor ic` / `factor report` | `cli/factor.py:80 / 102` | `compute_ic_from_store` / `build_factor_report` |
| CLI `factor hypothesis` | `cli/factor.py:192` | `generate_factor_hypothesis` + `evaluate_hypothesis` |
| GP 挖掘入库后 IC 复算 | `layer2_factor/mining/ingest.py:101` | `compute_ic_from_store` |
| Leaderboard | `layer2_factor/research.py:307` | `build_factor_report`（build_leaderboard 内部） |
| 决策循环 | `application/factory.py:1313` | `run_alpha_gate` → `AlphaGate.allow` → `decay_monitor.decay`（signal-store 方向 IC） |
| 决策信号入库 | `application/factory.py:~1360` | `signal_store.record` |
| 拒绝记录 | `application/factory.py:1335` | `ledger.append(kind="signal_alpha")` |
| CLI `forecast outcomes` | `cli/forecast.py:40` | `SignalOutcomeService.evaluate_pending` + `accuracy_summary` |
| API `POST /outcomes/evaluate` | `api/app.py:871` | `SignalOutcomeService.evaluate_pending` |
| API `/signals/summary`、`/dashboard` | `api/app.py:699 / 992` | `accuracy_summary` / `symbol_accuracy_summary` |
| API `/alpha/report`、CLI `alpha-report` | `api/app.py:1010`、`cli/admin.py:537` | `build_full_alpha_report` → metrics/report（依赖 `ALPHA_KINDS`、signal hit rate） |
| 离线 pruning CLI | `layer7_evolution/alpha/pruning_run.py` | `load_gate_snapshots` + `evaluate_pruning`（读 `alpha_gate_snapshot` kind） |
| 进化评估（旁路） | `layer7_evolution/service.py:80` | `TradeEvaluator.evaluate`（`evaluator.py`，与 factor IC 无直接关系，勿混入） |

### 测试路径
| 测试文件 | 覆盖对象 |
|---|---|
| `tests/test_orderbook_alpha.py` | OrderbookAlphaEvaluator.evaluate 全链路 + record_orderbook_signal + governance loop |
| `tests/test_module_wiring.py` | TestHypothesisRegistryWiring（registry 回写） |
| `tests/test_factor_research.py` | build_factor_report / quintile / leaderboard / correlation |
| `tests/test_alpha_scorecard.py`、`test_alpha_governance.py`、`test_alpha_stability.py` | gate 层纯函数 |
| `tests/test_alpha_hub.py` | AlphaDecayMonitor / information_coefficient / build_alpha_report（ALPHA_KINDS） |
| `tests/test_alpha_pruning.py`、`test_alpha_pruning_run.py` | pruning 纯函数 + ledger snapshot 读 |
| `tests/test_portfolio_execution_hypothesis.py` | HypothesisRegistry 5 要素 / update_status |
| `tests/test_p2_evolution.py` | generate_factor_hypothesis（test_rule_hypothesis） |
| `tests/test_priority_extensions.py`、`test_ops_gate.py` | SignalOutcomeService / mark_outcome / accuracy_summary |
| L3 面（§8 提及） | `test_research_engine.py`、`test_research_plugin_registry.py`、`test_plugin_host_research_forecast.py`、`test_news_weight_and_grounding.py` |

## 3. 测试影响

### 直接受影响（评估器泛化）
- **`tests/test_orderbook_alpha.py`** —— 5 个 evaluator 测试 + 2 个 record 测试 + `test_full_governance_loop`（signal→store→evaluate→gate→pruning）。核心断言：`evaluate` 返回 `(AlphaScorecard, GateVerdict)`；250 样本三态合法；200 门槛 → backlog 且 `"sample_n" in failed_checks`；负 IC 250 样本 → killed；pruning 空快照不降级、8 killed/10 窗口降级；`snapshot_from_verdict` 保留 hypothesis_id/status/created_at；record 后 `list_pending_outcomes` 可查 bias/symbol。**→ 是泛化引擎 gate 行为的最重要 parity 基准。**
- **`tests/test_module_wiring.py::TestHypothesisRegistryWiring`** —— 断言 evaluate 后 registry 状态从 backlog 变为 passed/validating/killed。**→ registry 回写契约基准；M0 事件化后此断言需改为"事件写入 → 投影状态"。**
- **`tests/test_portfolio_execution_hypothesis.py`** —— registry 内置 5 要素、注册/去重、by_status/by_regime、update_status 返回值。**→ M0 若改 status 驱动方式，仅 update_status 相关断言受影响。**
- **`tests/test_p2_evolution.py::test_rule_hypothesis`** —— `generate_factor_hypothesis(use_llm=False)` 输出 factor_id ∈ {funding_zscore, return_7d, liq_bias}。**→ M4 deprecation 保留 legacy adapter 即不破坏；可作生成器契约 parity。**
- **`tests/test_factor_research.py::test_build_factor_report_with_seeded_store`** —— 断言 sample_n>0、ts_count>0、long_short_spread>0、ic_series 非空。**→ factor adapter 保 parity 的黄金基准（M1 参数化 spec + parity 测试的种子）。**
- **`tests/test_alpha_hub.py`** —— `test_alpha_gate_blocks_on_decay_hit_rate`（signal 方向 IC 生产语义）、`test_information_coefficient_negative`、`test_build_alpha_report_from_ledger`（含 `ALPHA_KINDS` 层聚合）。**→ research_alpha 退役时必改。**
- **`tests/test_alpha_pruning_run.py`** —— 手工 seed `alpha_gate_snapshot` 到 ledger 再读回分组。**→ 泛化后若新增生产 writer，该 fixture 可复用为 ledger schema parity。**

### Gate 层测试（应保持不动，作为迁移护栏）
- **`tests/test_alpha_scorecard.py`** —— 数值断言：ics=[0.1]*3 → ic_mean=0.10、ic_ir=2.0、sharpe=2.0、max_dd=0.0、calmar=None（maxdd=0）、stability=1.0、sample_n=3；空输入全 None；序列化字段集合；execution_quality 透传。
- **`tests/test_alpha_governance.py`** —— passed / killed(ic_mean、max_dd) / backlog(sample_n、sharpe None)。
- **`tests/test_alpha_stability.py`** —— `rolling_ic_stability` 纯函数数值。

### L3 降级面（M4 相关，不阻塞 M1 主体）
- `test_research_engine.py` / `test_research_plugin_registry.py` / `test_plugin_host_research_forecast.py` / `test_news_weight_and_grounding.py` —— 主要受"L3 降级 + legacy 插件路径删除"影响；M1 泛化若在 `layer3_research/hypothesis.py` 内改 `evaluate_hypothesis` 实现，`cli/factor.py` 输出契约需回归。

## 4. 语义差异与风险

### 4.1 factor panel IC vs signal-store IC
| 维度 | factor panel IC（路径 A） | signal-store IC（路径 D） |
|---|---|---|
| 样本单位 | ts × 截面（多 symbol 同刻） | 信号事件（单 symbol 单刻） |
| IC 定义 | Pearson(factor_value, forward_return) 截面（`ic.py:39`） | Pearson(bias 符号, return_pct) 方向时序（`decay.py:17`） |
| 截面要求 | >=3 symbol（pearson）/ >=5（quintile） | 单 symbol 即可 |
| horizon | `forward_returns` 表显式 horizon | `horizon_bars=6` 记录时写入，但结算用"最新 close"（`signal_outcome.py:64`），不保证严格 horizon |
| regime | 无 | record 带 regime，可按 regime 过滤（`evaluated_in_window`） |
| decay | 最近 15 vs 前 15 均值差（`research.py:111`） | 30 天窗口 min 10 样本（`decay.py:80`） |
| 样本不足 | sample_n=0 空结果（"无法测量"） | decay=0.0（"无衰减、默认放行"） |
| 输出 | ic_mean/ic_ir/hit_rate + 持久化 factor_ic | accuracy/hit_rate + information_coefficient |

**结论**：两条路径的 IC 不是同一量纲。`IC_MEAN_MIN=0.02` 对截面 IC 与方向 IC 含义不同，泛化后同一阈值不可直接共用，否则 gate 结论会因"路径换成信号规格"而翻转。

### 4.2 数据缺失 / 样本不足处理差异
| 场景 | 现行为 | 泛化后问题 |
|---|---|---|
| factor 无面板 | `sample_n=0`，message "run factor compute"（不报错） | 应映射 `reason.primary = DATA_UNAVAILABLE`，仍不判杀 |
| factor 样本 <5 | `evaluate_hypothesis` 判不通过（`hypothesis.py:123`） | 与 gate `min_sample_n=200` 冲突——同一假设换路径结论翻转（fail vs backlog） |
| gate 样本 <200 | backlog（`governance.py:33`） | 需保留，映射 `SAMPLE_INSUFFICIENT` |
| signal 无 outcome | decay 返回 0.0 → 不 halt（放行） | 与 A2 "DATA_UNAVAILABLE 阻止验证"相悖；应区分"无样本"与"有样本无信号" |
| 0/0 accuracy | `accuracy=0.0`（`signal_store.py:191`） | 报表误读为 0% 命中；应返回 None/unknown |
| IC 全 None | `build_scorecard` → ic_mean None → gate backlog | OK，可保留 |

### 4.3 SourceSpec 分类草案（V1 契约）
```python
# 分类草案（M0 定稿）
SourceSpec =
    FactorSpec:      { kind: "factor",     factor_id: str, exchange: str }
    SignalSpec:      { kind: "signal",     signal_type: str, symbol: str,
                       regime: str | None, horizon_bars: int }
    ExpressionSpec:  { kind: "expression", expr: str, params: dict }   # 预留，不在 M0
```
- 每类必须显式声明：`ic_semantics`（cross_sectional | directional）、数据来源（FactorPanelStore | SignalStore | 未来 provider）、`min_sample_n`、`horizon`/`window`、regime 过滤、`expected_direction`。
- **关键提醒**：信号规格的现状能力是 outcome 跟踪（方向命中），不是截面 IC。若泛化要求"任意 source spec 可测 IC"，SignalSpec 要么接受方向 IC 语义，要么先聚合多 symbol 再算截面 IC——这是 SourceSpec 契约必须回答的问题。
- factor_id 规格直接映射现有 registry 绑定（`ALL_FACTOR_IDS`），是迁移代价最小的第一类；ExpressionSpec 是后续扩展位。

### 4.4 泛化接口签名草案
```python
# 测量层（M1 旗舰）
def measure_ic_series(spec: SourceSpec, *, exchange: str, horizon: str,
                      window_days: int) -> ICSeries:
    """返回 {ts: ic} 序列 + 元数据（样本数、覆盖率、清洗记录、ic_semantics）。
    factor 规格委托 compute_ic_from_store/_ic_series（保 parity）；
    signal 规格从 SignalStore 聚合（按 symbol/regime/horizon_bars）。"""

def evaluate_hypothesis_generic(spec: SourceSpec, *, exchange: str, horizon: str,
                                window_days: int, min_sample_n: int = 200,
                                is_oos: Literal["IS", "OOS"] = "OOS",
                                decay: float | None = None
                                ) -> EvaluationResult:
    """IC 序列 → build_scorecard → evaluate_gate → registry/ledger 回写。
    EvaluationResult = (AlphaScorecard, GateVerdict, ICSeries, TransitionEvent)。"""

# adapter 层
def build_factor_report(store, *, exchange, factor_id, horizon, window_days,
                        include_ic_series=False) -> FactorReport:
    """降为 factor adapter：内部仍走 measure_ic_series(factor spec) + quintile + decay。"""

def orderbook_evaluator_adapter(spec: SignalSpec, store) -> ...:
    """OrderbookAlphaEvaluator 测量段并入通用路径：generate_orderbook_signal → SignalSpec
    → measure_ic_series；evaluate 变为 evaluate_hypothesis_generic 的薄壳（保留 spec 注册样例）。"""
```
- 迁移后 `evaluate_hypothesis`（`hypothesis.py:110`）删除单阈值判据，改为 `evaluate_hypothesis_generic` 包装；`build_factor_report` 的 `factor_id` 参数语义不变但实现走 adapter。
- **必须新增的生产缺失件**：GateSnapshot 写 ledger（`alpha_gate_snapshot` kind 目前无生产 writer）；hypothesis transition 事件写入（M0）。

## 5. 风险分级表

| 级别 | 风险 | 影响 | 缓解措施 |
|---|---|---|---|
| 高 | IC 语义双轨（截面 vs 方向）共用同一 gate 阈值 | 同一假设走不同路径 gate 结论翻转，A2 可信度受损 | SourceSpec 强制声明 `ic_semantics`；按语义分别校准阈值或统一只吃截面 IC；parity 测试锁定两种语义的输出 |
| 高 | 样本门槛不一致（evaluate_hypothesis=5、gate=200、decay=10） | 泛化后"过/杀"取决于路径而非证据 | `min_sample_n` 单一来源（AlphaSettings）；删除 `evaluate_hypothesis` 内部门槛；映射 `reason.primary = SAMPLE_INSUFFICIENT` |
| 高 | Registry 无持久化 + `update_status` 无事件 | gate 结果不落盘，Alpha Memory 无真相源；M0/M2-a 必须前置 | M0 先做 Lifecycle Ledger；evaluate 回写改为 append transition event + 投影；`update_status` 由事件驱动 |
| 高 | "缺数据默认放行"（decay=0.0、accuracy 0/0→0.0） | 与 A2 `DATA_UNAVAILABLE` 阻止验证冲突，静默放行风险 | `AlphaDecayMonitor` 区分 insufficient 状态；`accuracy_summary` 0/0 返回 None；生产 gate 对 insufficient 改为 backlog/阻止 |
| 高 | `alpha_gate_snapshot` 生产无 writer | pruning 与 M2-b Evidence View 无数据来源 | 泛化 evaluate 统一写 ledger snapshot（schema 沿用 `test_alpha_pruning_run.py` fixture） |
| 中 | `build_factor_report`/leaderboard/quintile/heatmap 依赖 factor registry 绑定 | adapter 化后输出漂移，CLI/API 兼容性 | 保留原 `FactorICResult`/`FactorReport` 结构；`test_factor_research` 作为 parity 回归 |
| 中 | `evaluate_gate` 不结合 `expected_direction`/`falsifiable_ic_range`（H05 方向语义缺失） | 负向假设（news_sentiment reversal）会被误判 | 泛化接口携带 hypothesis；gate 判据纳入方向（或显式声明该版本不支持） |
| 中 | `SignalOutcomeService.evaluate_pending` 用"最新 close"非严格 horizon | signal IC 的 horizon 语义漂移 | record 时存期望结算时间/bar；evaluate 按 bar 对齐；或文档化"latest-close 近似" |
| 中 | `ALPHA_KINDS` research_alpha 退役牵动 metrics/report/测试 | `test_alpha_hub::test_build_alpha_report_from_ledger`、`report.py` labels 需同步 | 先确认无 producer 再删 kind；分两步：M0 停用 → 清理测试 |
| 低 | OrderbookAlphaEvaluator 仅测试使用 | 重构无生产回归，但 test_module_wiring 断言需同步 | 同步测试；保留为 spec 注册样例 |
| 低 | LLM 生成器受限 `ALL_FACTOR_IDS[:20]` | M1 泛化后生成器输出仍是合法 factor spec，耦合低 | M4 标记 deprecated 保留 legacy adapter |
| 低 | pruning_run 离线 CLI 只读 | 泛化后复用 snapshot kind 即可 | 无额外动作 |

## 6. 开放问题清单
1. **IC 语义统一**：截面 IC 与方向 IC 是否都允许进 scorecard？SignalSpec 是否接受时序 IC，还是要求先聚合多 symbol？
2. **样本门槛**：`min_sample_n=200` 是否对 factor 规格也强制（现状 evaluate_hypothesis 是 5）？不同 spec 类别是否允许不同门槛？
3. **SourceSpec 必填字段**：`expected_direction`、`ic_semantics`、`regime` 过滤放在测量层还是 gate 层？
4. **horizon 对齐**：signal outcome 结算如何保证严格 horizon（bar 对齐 vs 最新 close）？`horizon_bars=6` 的换算规则？
5. **decay 语义统一**：`AlphaDecayMonitor`（生产决策）与 `compute_ic_decay`（research）是否合并？`decay_halt_threshold` 与 gate 的 decay 字段关系？
6. **方向语义**：`evaluate_gate` 是否需要结合 `expected_direction`（H05 为 short，正 IC 是错向）？`falsifiable_ic_range` 如何参与判据？
7. **research_alpha 历史数据**：退役前 ledger 中是否存在需迁移/归档的 research_alpha 记录？
8. **GateSnapshot schema**：写 ledger 的 payload 字段（hypothesis_id/status/ic_mean/sample_n/regime）与 `reason.primary` 映射关系？
9. **min_ic 配置去向**：`evaluate_hypothesis` 现在吃 `factor_lab.gp_min_ic`（`cli/factor.py:209`），泛化后阈值配置放 AlphaSettings 还是 per-spec？
10. **IS/OOS 切分**：`compute_ic_from_store` 无 IS/OOS 概念，`build_scorecard` 有 `is_oos` 字段——测量层是否需要样本内/外切分支持？
11. **quintile/spread 是否泛化**：quintile 依赖截面 >=5 symbol，SignalSpec（单 symbol 时序）无对应物——scorecard 是否要新增时序版指标（如方向命中率）？

## 附录：本次实际检查的文件清单
- 文档：`docs/A2_Alpha_Research_Infrastructure.md`
- src：`layer2_factor/ic.py`、`layer2_factor/research.py`、`layer2_factor/store.py`、`layer2_factor/registry.py`、`layer2_factor/mining/ingest.py`、`layer3_research/hypothesis.py`、`layer7_evolution/alpha/orderbook_alpha.py`、`layer7_evolution/alpha/scorecard.py`、`layer7_evolution/alpha/governance.py`、`layer7_evolution/alpha/gate.py`、`layer7_evolution/alpha/decay.py`、`layer7_evolution/alpha/metrics.py`、`layer7_evolution/alpha/report.py`、`layer7_evolution/alpha/pruning.py`、`layer7_evolution/alpha/pruning_run.py`、`layer7_evolution/alpha/hypothesis_registry.py`、`layer7_evolution/alpha/ops_gate.py`（头部）、`layer7_evolution/ledger.py`、`layer7_evolution/signal_outcome.py`、`layer7_evolution/service.py`、`persistence/signal_store.py`、`application/decision_pipeline.py`、`application/factory.py`、`api/app.py`、`cli/factor.py`、`cli/forecast.py`、`cli/admin.py`
- tests：`test_orderbook_alpha.py`、`test_module_wiring.py`、`test_factor_research.py`、`test_alpha_scorecard.py`、`test_alpha_governance.py`、`test_alpha_stability.py`、`test_alpha_hub.py`、`test_alpha_pruning.py`、`test_alpha_pruning_run.py`、`test_portfolio_execution_hypothesis.py`、`test_p2_evolution.py`、`test_priority_extensions.py`、`test_audit_p1_p2.py`、`test_p1_p2.py`、`test_research_engine.py`、`test_research_plugin_registry.py`、`test_plugin_host_research_forecast.py`、`test_news_weight_and_grounding.py`（仅定位）
