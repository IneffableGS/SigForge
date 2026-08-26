# H-XSEC-4H Replication Preflight / Baseline Audit

- 日期：2026-08-27（Asia/Shanghai）
- 性质：Phase 0 基线审计。只读 + 只新增文档/证据基线；不改 production / evaluator /
  Gate / Frozen Zone / USER WIP。
- 任务：H-XSEC-4H-k24-h24 证据链收口（Multiplicity → Independent Replication →
  Robustness → Certification）。

## 1. 当前事实

| 项 | 值 |
| --- | --- |
| HEAD | `e9887129e7a3c1f424d56f1849ed7e9d838d1925`（本地 master） |
| origin/master | `cffe88935e48ab49047104a6a063a9b0d46c9ce2` |
| branch / ahead | `master`，ahead 1 / behind 0（本地 HEAD 为 landscape 文档 commit） |
| Frozen Zone diff | **0 diff**（`layer5_execution/**`、`config/small_live/**`、`config/soak_demo/**`、`core/config/binance_env.py`、`application/live_preflight.py`、`core/secrets/**`） |
| USER WIP | `docs/ops/native-soak-incident-log.md`（M）+ 未跟踪 docs/audits/superpowers/global-packages.txt 等（详见 porcelain 快照）；**未触碰** |
| CERTIFIED_CANDIDATE | NONE（无 certified AlphaEvidence；trade 链 `NO_CERTIFIED_CANDIDATE` fail-closed） |
| REAL_TRADING_ELIGIBLE | FALSE（派生状态，未因本任务改变） |

## 2. Round-1 Discovery 到底做了什么（代码事实）

- 预注册（先于 OOS）：`docs/research/2026-08-27-h-xsec-4h-preregistration.md`，
  冻结 9 cells（k∈{6,12,24} × h∈{6,12,24}，top-3/bottom-3 等权）。
- 数据：`data/r3_window/*-klines-4h.csv` + `funding/*.csv`（R2 窗口
  2023-06-01..2024-03-29，19 symbols，4h）。公共网格 = 全部 19 symbol 的
  timestamp 交集 = 1458 bars（UNI 缺 2024-01、XRP 缺 2023-10，各 186 根）。
- dataset fingerprint：`1a2d41e47d4a3a3233aa0b282093cd5d89f3ebf3605219c1d29e3d811cfb1822`
  （逐文件 sha256 manifest，运行前校验一致）。
- 信号：trailing k-bar return（close[t]/close[t-k]-1，仅用 t 及以前）→ 升序排名 →
  top-3 = +1 / bottom-3 = -1 / 其余 0；平局按 symbol 字典序（确定性）。
- 评价：复用 `evaluate_signal_array`（t+1 open 进，t+1+horizon close 出，
  `sampling_interval=horizon` 非重叠）→ `_pool_metrics` 池化 → 
  `time_block_bootstrap_mean_ci(block_size=24, seed=0, n_boot=2000)`。
- 窗口：`_window_bounds(n, horizon, 0.6)`（min_bars=40；OOS 起点 =
  int(0.6n) + purge(=h) + embargo(=max(h, 1%n))；一次性 OOS，不重切不复跑）。
- 成本：`base_round_trip_cost_bps()`=18.1 + `funding_bps_per_bar`（真实 funding，
  long 付 / short 收）；venue spread 仅作数据可用性布尔门，不计入成本。
- 结果：9 cells 全部记录；8 FAIL；`H-XSEC-4H-k24-h24` 机械满足
  CI low 23.4 ≥ 22、OOS n=132 ≥ 50、net +223.8 > 0 → `CERTIFICATION_ELIGIBLE`，
  multiplicity `correction_required=True`。

## 3. 候选现有事实（k24-h24）

- OOS n = 132；gross 242.4 bps；total cost 18.67 bps；net 223.8 bps；
  CI [23.4, 374.0]；per-trade SNR 0.17（mean/std，非 annualized）；win 50.8%。
- IS net = −3.4 bps（IS/OOS 方向不一致）。
- long_net +638.7 / short_net −191.2（edge 集中于 long 腿）。
- degraded OOS CI low = −91.4；1.5× cost stress CI low = +14.4。
- 已知脆弱性：long-leg concentration、short 腿为负、IS/OOS divergence、
  cost sensitivity、CI 极宽、multiplicity=9 未校正。

## 4. Replication 能否真正独立

能。Round-1 脚本为单一构造路径；Replication 将：
- 使用**独立实现**的 CSV 加载 / 公共网格构造 / 信号排名（不 import
  `scripts/h_xsec_4h_discovery.py`）；
- 复用已冻结、已审计的 canonical 组件（`evaluate_signal_array`、
  `_pool_metrics`、`time_block_bootstrap_mean_ci`、`_window_bounds`、
  `base_round_trip_cost_bps`、`funding_bps_per_bar`、`governance_meta`）；
- 参数只来自 pre-registration（k=24/h=24/top-3），**不读取第一次结果来选择参数**；
- 独立 provenance（脚本路径、git HEAD、数据文件 sha256、fingerprint 校验）。

## 5. Accidental OOS reuse / selection leakage

- 未发现 OOS 复用：Round-1 只评估一次；OOS 结果未参与任何参数或窗口选择。
- 预注册先于 OOS（文档在运行前冻结，fingerprint 一致）。
- k24-h24 是在 9-cell 全量结果之后唯一机械通过三条件的 cell——这是评审对象的选择
  （selection by gate），不是参数搜索；按 multiplicity=9 记账。
- 无隐藏失败 cell：9 个 cell 全部在 `discovery_results.json` 中，含 8 个 FAIL。

## 6. 脚本 / 实现风险

| 风险 | 评估 |
| --- | --- |
| 数据缺口（UNI/XRP 整月缺失） | 预注册公共网格规则覆盖；causal，无 look-ahead |
| funding None | 既有 fail-closed（UNKNOWN → 跳过该腿），不视为 0 |
| 平局排名 | 确定性字典序，测试覆盖 |
| 排名 causality | `build_rank_signals` 仅用 close[0..t]，测试覆盖 |
| 池化顺序 | 每 symbol 升序、symbol 顺序固定 → max_drawdown 等可复现 |
| CI 确定性 | bootstrap seed=0 固定 → 同输入同输出 |
| **研究 CI vs 生产 CI 语义** | 研究=time-block bootstrap；production=`validate_alpha_evidence` 正态 CI + TCA 17.0。两者**不得混用**；Phase 4 将分别检查 |
| 成本语义 | 研究=18.1+funding；production=17.0 TCA。`venue_cost_verified` 仅布尔门 |
| production evidence 消费能力 | `validate_alpha_evidence` 要求 `measurement_source=="measured"` + `window_returns` + 年龄 ≤30 天；研究证据为 pooled-leg 研究口径，**不能不经语义转换进入生产路径**（转换即改 evidence semantics，禁止） |

## 7. Protocol ambiguity

- landscape 建议首轮 ≤6 cells vs 本任务预注册 9 cells：已在 Round-1 记录，按任务
  指令执行并以 tests_conducted=9 记账（比 R3 当时的 per-cell 记账更严格）。
- 「certification gate」存在两个既有口径：研究协议（bootstrap CI，18.1+funding）
  与 production 协议（normal CI，17.0 TCA，measured records）。本审计明确区分；
  认证决策将分别按研究 gate 复查主结果，并按 production 正式路径验证可消费性。
- evaluator 窗口切分与本研究匹配（`_window_bounds` 60/40+purge+embargo），
  无需修改 evaluator。

## 8. 结论：是否需要 STOP

**不需要 STOP。** 无 blocker：
- Frozen Zone 0 diff；USER WIP 未污染；
- fingerprint 一致；预注册先于 OOS；无 OOS 复用；无隐藏失败；
- replication 可独立构造；canonical 组件可复用；
- 生产/研究语义差异已记录，将在 Phase 4 按 fail-closed 分别验证。

继续 Phase 1（Multiplicity Review）。
