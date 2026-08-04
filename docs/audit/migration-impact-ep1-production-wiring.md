# EP1 生产接线迁移影响分析：measure_ic_series → 生产数据管线

> 用途：`docs/architecture/2026-08-04-alpha-infrastructure-architecture-review.md` §6 G1（M1 测量桥未接生产数据）的落地前置分析
> 日期：2026-08-04　范围：只读调研（未修改 `src/`、`tests/`）　方法：codegraph + rg + 定向源码阅读
> **Phase 1 状态（2026-08-04）：已实现**——`src/sigforge/layer7_evolution/alpha/validation_runner.py`（factor 路径生产 harness + 纯测量 provider）+ `tests/test_validation_runner.py`（10 passed）+ M1 定向回归 32 passed。见 `docs/implementation/EP1_Phase1_Implementation_Log.md`。Phase 2（signal 序列化）/ Phase 3（CLI 挂载）待实施。
> **Phase 2 状态（2026-08-04）：已实现**——signal per-bucket IC 序列化（`measure.py` `signal_ic_series*`）+ window_returns 派生语义（`validation_runner.py`，ADR-0506 v0.2）+ trace_id 轮次唯一化。`tests/test_validation_runner.py` 21 passed，定向回归 113 passed。见 `docs/implementation/EP1_Phase2_Implementation_Log.md`。Phase 3（CLI 挂载 / signal ics_provider 接线）待实施。
> **Phase 3 状态（2026-08-04）：已实现**——`sf alpha validate` CLI（factor + signal 双路径，人类触发）+ `scripts/ep1_production_wiring_exit_gate.py`（E-1~E-4 全 PASS）+ `tests/test_cli_alpha_validate.py`（13 用例）。详见 `docs/implementation/EP1_Phase3_Implementation_Log.md`。`experiment run --production` 按 D-1 决策不做。
> 结论摘要：**测量函数本身已存在且可复用**——factor 路径 = `build_factor_report`（生产函数，`layer2_factor/research.py`），signal 路径 = `decay.information_coefficient`（`layer7_evolution/alpha/decay.py`）。真正缺的是三件事：①**生产 harness**（SourceSpec → 测量 → scorecard → Gate → evidence → 状态迁移的连续驱动入口）；②**signal 路径的 IC 序列化**（现只有 batch 级单点，`scorecard.sample_n=1` 永远达不到 `judgment_min_samples=200`，signal 假设永久 backlog）；③**regime 维度与 horizon 对齐**（factor 面板无 regime 切分；signal outcome 用 latest-close 近似）。迁移面集中在 `measure.py` 扩展 + 新 harness；验证引擎（scorecard / governance / memory）零改动。

## 1. 现状清单（测量段三条路径）

### 1.1 路径 A — factor panel 生产测量（函数已存在，零接线）
| 项 | 内容 |
|---|---|
| 位置 | `src/sigforge/layer2_factor/ic.py`、`src/sigforge/layer2_factor/research.py` |
| 核心函数 | `build_factor_report(store, exchange, factor_id, horizon, window_days, include_ic_series)` → `FactorReport(ic, quintiles, decay, ic_series)`；内部走 `compute_ic_from_store`（截面 Pearson，逐 ts） |
| 通用桥现状 | `measure_ic_series`（`layer7_evolution/alpha/measure.py:26`）factor 分支**直接复用 `build_factor_report`**——测量层已接上，只要传入生产 `FactorPanelStore` |
| 副作用 | `compute_ic_from_store` 内部调 `store.save_ic`（写 `factor_ic` 表）——复用即产生既有写行为，非新写入 |
| 硬约束 | `factor_id` 必须 ∈ `ALL_FACTOR_IDS`；**已验证**：`research_agent.PANEL_SOURCE_POOL` 8 源全部 ∈ `FACTOR_SETS` 并集（funding_zscore / return_7d / rsi_14 / volatility_20d / oi_change_24h / long_short_ratio / liq_bias / macro_news_sentiment），生成器产出的 factor 源全部可测 |
| regime | 无 regime 维度：`list_timestamps(limit=max(window_days,10))` 全量取，面板层不切 regime |
| 窗口语义 | `window_days` 是"最多取多少个 ts"，非严格日历窗口 |

### 1.2 路径 B — signal store 生产测量（存在单点，无序列）
| 项 | 内容 |
|---|---|
| 位置 | `src/sigforge/persistence/signal_store.py`、`src/sigforge/layer7_evolution/signal_outcome.py`、`src/sigforge/layer7_evolution/alpha/decay.py` |
| 数据源 | `SignalStore.evaluated_in_window(symbol, regime, since_iso, limit)` → `StoredSignal`（bias / return_pct / regime / created_at / horizon_bars） |
| 测量函数 | `decay.information_coefficient(signals)`：bias 符号（+1/-1）与 return_pct 的 Pearson → **batch 级单点 IC** |
| 通用桥现状 | `measure_ic_series` signal 分支 = `IcPoint(ts="batch", ic=单点)`——**无时间序列** |
| 后果 | `scorecard.sample_n = len(ics) = 1` → `evaluate_hypothesis_gate` 判 `insufficient_evidence` → backlog 永久；`judgment_min_samples=200` 语义（IC 序列长度）与 signal 条数语义错位 |
| regime | **支持**：`evaluated_in_window` 可带 `regime` 过滤（signal 路径反而比 factor 路径完整） |
| horizon | 漂移：`SignalOutcomeService.evaluate_pending` 用 `ohlcv[-1].close`（latest-close 近似），`horizon_bars` 只决定取数上限，不保证 bar 对齐结算 |

### 1.3 路径 C — orderbook legacy（仅测试）
`OrderbookAlphaEvaluator.evaluate`（`orderbook_alpha.py:131`）输入就是现成 IC 序列 + window_returns，测量段不存在；生产未接线（仅 `test_orderbook_alpha.py` / `test_module_wiring.py` 引用）。保留为 spec 注册样例，不在本次迁移范围。

### 1.4 消费者现状（谁在驱动验证循环）
| 消费者 | 驱动方式 | 与生产接线的关系 |
|---|---|---|
| `scripts/a2_exit_gate.py validate()` | 手造 IC 序列（固定 +0.10 等） | 证明闭环语义，不代表生产数据 |
| `scripts/ep1_capture_baseline.py` | 种子 panel → `build_factor_report`（**factor 路径已走真实测量函数**） | parity 基线，可扩展为生产接线 parity 面 |
| `scripts/ep1_validate_migration.py` | 同一 IC 序列过迁移后 Gate | 只对比 Gate 语义，不覆盖测量层 |
| `alpha/experiment.py run_round` | `ics_provider: Callable[[str], list[float]]` 回调注入 | **挂载点已预留**，但无生产实现 |
| `cli/alpha.py` | 无 validate 子命令 | 生产 harness 需要 CLI/调度入口 |

## 2. 差距分析（G1 细化）

- **差距 1 — 无生产 harness**：`experiment.run_round` 的 `ics_provider` 签名（`Callable[[str], list[float]]`）已为生产实现预留，但没有任何代码把 `SourceSpec → measure_ic_series → build_scorecard → evaluate_hypothesis_gate → record_validation_evidence → update_status` 串成可调度调用。缺口 = 一个 `validate_hypothesis(source_spec, registry, evaluation)` 生产实现 + 一个驱动入口。
- **差距 2 — signal 路径无 IC 序列（最硬）**：`information_coefficient` 输出单点；需要 per-bucket 聚合器（按 `created_at` 时间桶分组，每桶算一个 IC 点），或把 `sample_n` 语义显式改为"参与聚合的 signal 条数"。二选一是本迁移的第一个架构决策。
- **差距 3 — regime 不进测量（factor 路径）**：`build_factor_report` 无 regime 参数；H03（trending）/H04（high_volatility）等 regime 受限假设会得到全 regime 混合 IC。signal 路径天然支持 regime 过滤（`evaluated_in_window`）。
- **差距 4 — horizon 不对齐**：`evaluate_pending` 的 latest-close 近似使 `return_pct` 相对声明 horizon 漂移，signal IC 语义随之漂移（既有迁移分析 §5 已列此项为中风险，本次接线把它变成必须决策）。
- **差距 5 — SourceSpec 语义缺口**：`SourceSpec.horizon`（默认 "4h"）/`window_days`（默认 210）对 factor 路径成立；signal 路径无对应物——signal 无 horizon 概念（结算靠 outcome 时间窗），`window_days` 需调用方自行换算 `since_iso`。

## 3. 影响面清单

| 面 | 文件 | 变更类型 | 风险 |
|---|---|---|---|
| 测量扩展 | `layer7_evolution/alpha/measure.py` | signal 路径新增 per-bucket IC 序列聚合器（或 sample_n 语义声明） | 中 |
| 生产 harness | 新增（建议 `layer7_evolution/alpha/validation_runner.py` 或 `scripts/`） | `ics_provider` 生产实现 + 连续验证步骤封装 | 低（复用既有步骤） |
| 编排挂载 | `layer7_evolution/alpha/experiment.py` | 不改签名，仅接入生产 `ics_provider` 默认实现 | 低 |
| regime 过滤 | `layer2_factor/research.py`（新增可选参数）或 harness 层 | factor 路径按 `effective_regime` 切分 | 中（面板无 regime 标签） |
| horizon 对齐 | `layer7_evolution/signal_outcome.py` | `evaluate_pending` bar 对齐（或文档化 latest-close 近似） | 中 |
| CLI | `cli/alpha.py` | 新增 `sf alpha validate`（或 `experiment run --production`） | 低 |
| parity | `scripts/ep1_*`、`docs/audit/parity_baseline/` | 扩展"生产接线"parity 面（真实 store fixture 跑通闭环） | 低 |
| 测试 | `tests/test_generic_ic_measurement.py`（现唯一覆盖） | 新增 signal 序列化用例 + harness 用例 | 低 |

验证引擎零改动：`scorecard.py` / `governance.py` / `memory.py` / `lifecycle.py` / `hypothesis_registry.py` 均不触碰（B1–B5 冻结延续）。

## 4. 迁移方案（分阶段）

**Phase 1 — factor 路径生产接线（低风险，先做）**
1. 新增 `validation_runner.py`：`run_validation(hypothesis, source_spec, factor_store, window_returns) -> ValidationEvidence`，复用 `measure_ic_series`（factor 分支）→ `build_scorecard` → `evaluate_hypothesis_gate` → `record_validation_evidence` → `update_status`。
2. 挂载为 `experiment.run_round` 的生产 `ics_provider`（`(hypothesis_id) -> ics`）。
3. regime 处理：harness 层显式声明"factor 路径 v0.1 全 regime"，`effective_regime != all` 的 factor 假设在 Phase 2 前不进自动验证（保守，防误判）。
4. parity：以 `ep1_capture_baseline.py` 同种子 panel 断言 Phase 1 输出与 baseline 判决一致。

**Phase 2 — signal 路径 IC 序列化（中风险）**
1. 新增 per-bucket 聚合器：`signal_ic_series(signals, bucket="day"|"horizon") -> list[IcPoint]`，每桶 `information_coefficient`。
2. 冻结决策点 D1（见 §5）：序列长度 vs signal 条数决定 `sample_n` 语义。
3. horizon 对齐：`evaluate_pending` 改为按 `horizon_bars` 索引结算，或文档化 latest-close 近似并纳入 SourceSpec。

**Phase 3 — 收尾**
1. CLI 入口：`sf alpha validate --hypothesis <id> --source <spec>` 或 `experiment run --production`。
2. 新退出门：`scripts/ep1_production_wiring_exit_gate.py`（真实 store fixture 断言"SourceSpec → 证据 → 状态迁移"闭环 + 与 ep1 parity 一致 + 零引擎改动回归）。

## 5. 风险与决策点

| # | 决策点 | 选项 | 建议 |
|---|---|---|---|
| D1 | signal 路径 `sample_n` 语义 | A. per-bucket IC 序列长度（序列化）；B. 参与聚合的 signal 条数（单点 + 条数门槛） | A（序列化），与 factor 路径同构；B 作为 A 未落地前的过渡 |
| D2 | regime 过滤放哪 | A. `build_factor_report` 加参数（面板需 regime 标签）；B. harness 层过滤 timestamps；C. 显式不支持 | B（harness 层，零面板改动），Phase 2 前 factor 假设仅 `all` |
| D3 | horizon 对齐是否入本迁移 | A. bar 对齐重构；B. 文档化 latest-close 近似 | B（文档化），bar 对齐单独工作项 |
| D4 | harness 落位 | A. `alpha/` 新模块；B. `scripts/`；C. 仅 CLI | A（模块可测试）+ C（CLI 薄封装） |
| D5 | factor 路径写 `factor_ic` 副作用 | 复用 `build_factor_report`（保留 save_ic）vs 新增只读测量 | 复用（既有行为，parity 一致） |

## 6. 开放问题
1. per-bucket 聚合的桶宽：按日 / 按 horizon / 按固定条数？（factor 路径按 ts 天然成桶，signal 需要显式定义）
2. `experiment.run_round` 的 `ics_provider` 签名（`Callable[[str], list[float]]`）是否足够承载 source_spec 上下文，还是需要升级为 `Callable[[AlphaHypothesis], list[float]]`？ ✅ **决议（ADR-0507 v0.2 AD-2）：升级接线而非签名——新增 `validate_hook: Callable[[AlphaHypothesis], ValidationRun]`，`ics_provider` 退役（仅供 legacy fixture）。**
3. `window_returns` 从哪来（factor 路径无 canonical window_returns，ep1 baseline 用固定常量）——生产 harness 需要真实 forward returns 或显式 None 语义。
4. 连续验证的触发时机：CLI 手动 / B3 实验轮内 / 定时调度？（B4 周期推进已有 cursor，接线后可用同一节奏） ✅ **决议（ADR-0507 v0.2 AD-3）：v0.1 = B3 轮起始冻结候选快照自动验证；定时/调度 defer。**

## 附录：本次实际检查的文件清单
- `layer2_factor/research.py`、`layer2_factor/ic.py`、`layer2_factor/store.py`、`layer2_factor/registry.py`、`layer2_factor/schema.py`
- `layer7_evolution/alpha/measure.py`、`experiment.py`、`scorecard.py`、`governance.py`、`decay.py`、`orderbook_alpha.py`、`__init__.py`
- `layer7_evolution/signal_outcome.py`、`persistence/signal_store.py`
- `scripts/ep1_capture_baseline.py`、`scripts/ep1_validate_migration.py`
- `tests/test_generic_ic_measurement.py`
- 文档：`docs/audit/migration-impact-factor-evaluator-generic-hypothesis-validation.md`、`docs/audit/b1_validation_parity_baseline.md`、`docs/architecture/2026-08-04-alpha-infrastructure-architecture-review.md`
