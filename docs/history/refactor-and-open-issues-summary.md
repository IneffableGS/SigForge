# 2026-10 至 2026-11 系统重构、审计与未决问题历史总结

> **文档角色**：整合替代原 `docs/refactor/` 目录下的 8 份过程性重构方案、审计报告与实施自审文档（`REFACTOR-2026-10.md`、`2026-10-22`–`2026-11-09` 系列审计与计划）。原 `docs/refactor/OPEN-ISSUES.md` 因被 `docs/registries/` 中 `PRICE-EARLY-RESEARCH` 作为 `evidence_ref` 承重引用，故保留原路径只读不动（后续新未决项统一维护于 `docs/ROADMAP.md`）。其余原始过程文件可在 Git 历史及 tag `pre-refactor-baseline`（`a65fcc0`）查阅。

## 1. 2026-10 架构重构关键成果（`refactor/cleanup`）

1. **包循环依赖大幅收敛**：通过多轮依赖反转（`HG-AUDIT-1025-07` → `HG-BATCH-1026`–`1026D`），最大强连通分量（SCC）从 **26 个包降至 3 个包**（当前上限 `max_largest_scc_size <= 3` 由 `config/governance.yaml` 强制门控；剩余 3 包 `{application, layer5_execution, layer7_evolution}` 受 Frozen Zone 零 diff 约束，暂为下限）。模块级循环归零。
2. **外部行为与文档引用守护**：引入 `tests/characterization/` 锁定 CLI 命令集、OpenAPI 路由表、离线 GET 响应快照及代码对 `docs/` 文件的引用（`test_docs_references.py`）；引入 `.gitattributes` 解决 Windows CRLF 破坏历史证据字节指纹的问题。
3. **API 安全收口**：`/api/*` 写操作统一强制要求 `X-API-Key` 鉴权；前端通过 `apiFetch()` 注入 key；`POST /api/binance/order` 恒 403。
4. **代码与工具基线**：引入 `ruff`（`F` + `E9`）与前端 CI（`tsc --noEmit` + `vite build`），清理 1087 份早期过程文档，迁移术语至 `docs/glossary.md`。

## 2. 2026-11 证据驱动演进与关键修复

1. **因子与研究口径纠偏**：
   - `factor_long_short_returns` 修复并列因子用未来收益打破的偏差（`OI-42` / `CHG-2026-11-001`），升级为 `factor_long_short_q30_v2`。
   - `ValidationPolicy` 年化口径修正（`OI-02` / `HG-OI02-1026`），因子假设风险门禁改用多空分位组合收益（`OI-26`）。
   - 研究与认证门禁升级为周期无关门槛与分层标准 `cert-v2`（`OI-48` / `CHG-2026-11-009`、`CHG-2026-11-012`），同时保留受保护常量 `PRODUCTION_MIN_EDGE_BPS = 22.0` 与历史复算兼容。
   - 探索记账正式接入（`OI-44` / `CHG-2026-11-003`），写入 `exploration_ledger.jsonl`。
2. **统一币种与数据基线**：
   - 发布月度 `index20` / `u100` 宇宙合同（排除稳定币/锚定资产/代币化股票），消除手工 universe 约 29% 年化幸存者偏差。
   - 实测往返执行成本（`OI-06`）：155 小时 20 币 1000 USDT 名义中位数 10.0–16.2 bps，经评估**保留 17 bps** 全包保守成本假设，设定实测单笔上限 1000 USDT（`tests/test_production_cost_envelope.py`）。
3. **前端假数据清理（`2026-11-09`）**：全面排查前端与 bridge 中的启发式/种子假数据，统一改为返回 `null` + `source`、前端显示 `--`，落实 “Truth before comfort” 原则。
4. **负向研究经验总结（避免重复踩坑）**：
   - `ml-direction`（含 extended OI 特征）在 BTC/ETH 6/12/24h 均未显著优于基线（McNemar p ≥ 0.31，Brier 差于气候态），已退役并纳入 `FREEZE-2026-11-05`。
   - 价格横截面多因子排序器（4h 1 年 / 1d 4 年）扣 34 bps 成本后显著为负，1d 样本外 IC 翻号，未预注册。
   - LLM 辩论/情景/叙事组件经 484 条 / 242 组配对 A/B 试验结案认定无显著正向增量，纳入冻结待移除清单。
   - 离线仓位（`rl/` / FinRL）与 bandit 推荐运行时已移除，仅保留历史账本回放兼容的 `ARM_IDS` 与 `outcome_replay`。

## 3. 遗留未决事项（已转入 `docs/ROADMAP.md` 持续跟踪）

原 `OPEN-ISSUES.md` 中超过 50 项问题均已修复或关闭，仅以下 4 项仍处于待实施或观察状态（统一由 [docs/ROADMAP.md](../ROADMAP.md) 维护，不再保留独立 OI 表）：

| 原编号 | 事项 | 当前状态与边界 |
|---|---|---|
| `OI-51` | `bandit/prior.py` 启发式策略选择权重未评估 | **观察中**：按所有者决定保留不动，由 `tests/test_strategy_selection_stays_audit_only.py` 强制约束配置仅允许 `audit_only` / `off` |
| `OI-52` | Alpha 权威 `expected_edge_bps` 毛/净口径未显式区分 | **观察中**：当前无 `ENHANCE_ACTIVE` 权威；首个真实权威生产方出现前须明确毛（22 bps）vs 净（5 bps 缓冲）口径 |
| `OI-53` | 月度 `index20` 缺少月中下架/暂停事件剔除 | **待实施**：目前仅按月重算成分，需在采集侧跳过非 `TRADING` 标的或记录当月 flags |
| `OI-55` | `P5` 连续性链因缺认证候选与 R7 状态保持 `P5_FAIL_CLOSED` | **观察中（HG-1 已复核）**：按 ADR-0516 不绕过 I4/R7，待出现认证候选后再开新链 |
