# Small-Capital Live Experiment — Design Spec

**日期:** 2026-08-05
**状态:** Approved (design) — 待用户审阅本 spec
**Baseline:** master = origin/master = `ef9b190` (working tree clean)
**范围:** 7 天内完成首笔 ≤200 USDT 真实交易的受控实验准备（CLI 隔离 + small_live profile + 验证边界）；不做任何长期架构建设。

---

## 1. 目标与非目标

**目标**
- 首笔真实交易 ≤ 7 天；初始资金 ≤ 200 USDT；首周极小仓位、人工 HITL。
- 真实交易用于验证 Execution / Risk / Recovery / Ops，而不是宣称 Alpha Validity、Profitability 或 Production Readiness。
- Phase 13 REAL OOS ACCUMULATION 继续独立运行，不成为 live 启动门槛，也不被 live 实验污染。

**非目标（明确不是本实验的启动条件）**
- 50 个有效 live_alpha 样本、210 天 OOS、3 个独立 OOS cycles、Alpha Claim、Alpha lifecycle promotion。
- Production Readiness / 收益正确性 / Freqtrade 主路径 / 多 venue。
- 任何"完整生产化"改造。

## 2. 已批准的设计决策

| 决策 | 内容 |
|---|---|
| CLI 方案 | **Option A**：`trade` / `trade-confirm` 增加 `--config-dir` / `--data-dir`，默认值保持 `config` / `data` |
| Profile 来源 | `config/small_live/` 基于 `config/soak_testnet/` 最小复制，共 4 个 YAML |
| 关键配置 | `testnet=false`、`backend=native`、`force_open=false`、live capital 100–200 USDT |
| 标的 | 首周仅 BTC/USDT，timeframe 沿用 soak 的 `1h` |
| HITL | `auto_confirm_modes=[]`；OPEN/ADD/REVERSE 恒人工确认 |
| 平仓 | CLOSE/REDUCE 保持现有 `auto_close_reduce=true`（可自动确认） |
| 日亏 | 首周人工检查 + -10 USDT/day manual stop threshold + kill/flatten；**不描述为损失上限或保证** |
| 隔离 | `data/small_live/` 与 `data/`、`data/soak_testnet/`、Phase 13、canonical/claim 数据完全隔离 |

## 3. CLI config/data 隔离（本阶段唯一允许的代码修改）

- **文件:** `src/sigforge/cli/trade.py`（仅此一个源码文件）。
- **改动内容:**
  1. `register_parsers`：`trade` 与 `trade-confirm` 各增加 `--config-dir`（默认 `"config"`）与 `--data-dir`（默认 `"data"`）。
  2. `cmd_trade` / `cmd_trade_confirm`：将两个值透传给 `build_app(mode, config_dir=..., data_dir=...)`。
- **约束:**
  - 默认值保持现状 → 现有调用零回归。
  - 不复制交易逻辑；不修改 `application/factory.py`、`layer5_execution/*`、`contracts/*`、`persistence/*`、`layer7_evolution/alpha/*`。
  - `mode_from_args` 行为不变。
- **备选（不采用）:** 专用入口脚本 `scripts/small_live_trade.py`（重复装配、双入口漂移）；环境变量 `SIGFORGE_CONFIG_DIR/DATA_DIR`（隐式全局状态、难审计）。

## 4. small_live profile（4 个 YAML）

来源：复制 `config/soak_testnet/` 下同名文件：

| 文件 | 说明 |
|---|---|
| `sigforge.yaml` | 主配置（交易所、L2 模型、数据源、memory、scenario、execution、alpha） |
| `sigforge_risk.yaml` | L5 硬风控限额（与根目录 `config/sigforge_risk.yaml` 内容一致） |
| `sigforge_regime_weights.yaml` | L4 regime 权重（缺失会导致构建抛错） |
| `sigforge_regime_models.yaml` | L2 regime → 模型路由（缺失会导致构建抛错） |

**`sigforge.yaml` 允许修改的字段（仅这些）：**

| 字段 | soak 值 | small_live 值 |
|---|---|---|
| `testnet` | `true` | `false`（live 工厂本就强制 mainnet，双保险） |
| `live_capital_min_usdt` / `live_capital_max_usdt` | 100 / 2000 | 100 / **200** |
| `symbols` | [BTC/USDT, ETH/USDT] | **[BTC/USDT]** |
| `alpha.ops_gate.force_open` | `true` | **`false`** |

**保持不变（禁止改小/删除）：**
- `execution.backend: native`；`execution.auto_confirm_modes: []`
- 全部已验证安全 flags = `true`：`mode_runtime / oms_lifecycle / execution_quote / risk_guard / fill_immutable / outcome_lifecycle / approval_expired / kill_switch / adapter_idempotency / recovery / native_alpha_projection / emergency_gate / ops_gate_phases / capital_thin_limits`
- `alpha.ops_gate.enabled: true`、`soft_block_modes: [live]`、`require_ft_health: false`
- `data_market_mode: mainnet`；`data_proxy`；`layer_health` 阈值；`sigforge_risk.yaml` 全文件（`max_position_pct=0.08` → 200 USDT 账户单仓名义 ≤ ~16 USDT，比 ≤100 更严）

## 5. 数据隔离（data/small_live）

- `data/small_live/` 首笔 live 前保持无人工数据；首次构建 app 时由 factory 自动生成隔离文件（events/db/audit/traces 等），全部落在该目录。
- **不得写入 / 不得触碰:**
  - `data/alpha_lifecycle.db`、`data/alpha_drafts.json`
  - `data/phase10_r1/*`、`data/factor_panel_phase10.db`
  - `data/claim_*`、claim submissions
  - `data/ohlcv_history_phase13.db`、`data/factor_panel_phase13.db`、`data/phase13_*`
  - `data/sigforge.db`（主目录）、`data/soak_testnet/*`
- **隔离验证:** 构建/运行 small_live 前后，上述 canonical/phase13 文件 mtime 与 SHA-256 不变；`data/` 与 `data/soak_testnet/` 无新增文件。
- Phase 13 accumulation 行为完全不变，继续独立运行。

## 6. 首笔 live 前 checklist（全部 PASS 才允许开仓）

1. `build_live_app(config_dir=config/small_live, data_dir=data/small_live)` 冒烟：backend=native、adapter=BinanceExchange、signal_bridge=None、mode=live。
2. `admin live-preflight` PASS（layer health + ML artifact）。
3. `trade --config-dir config/small_live --data-dir data/small_live --dry-run`：风控通过、无订单提交。
4. `admin native-recovery --config-dir config/small_live --data-dir data/small_live --all-symbols`：exit 0、`opens_blocked=false`、`truth_verified=true`、`reconciliation_pass=true`。
5. Kill/flatten 演练：testnet profile 全流程（kill → OPEN 拒绝 → resume → flatten）；small_live profile 仅做 kill-status/resume 与空账户 flatten（状态可回滚）。
6. Approval：OPEN 必须产生 pending；过期 approval 确认失败；`auto_confirm_modes` 为空。
7. Quote stale / thin-capital / `force_open=false` + no_go soft-block：定向测试 + small_live 配置 dry-run 验证。
8. 日亏预案：每日 equity 检查，达 -10 USDT 立即 kill + flatten + 复盘（人工闭环）。
9. 交易所侧确认：余额 ∈ [100, 200] USDT、仅 BTC/USDT 期货敞口、独立 API key + IP 白名单、无其他历史订单/持仓。

## 7. 安全边界（机制 → flag/代码位置）

| 机制 | 保证内容 | 生效条件 |
|---|---|---|
| HITL | OPEN/ADD/REVERSE 恒需 PendingApproval，不自动确认 | `approval_expired_v0=true` + `auto_confirm_modes=[]` |
| Approval expiry | 过期/终态 approval 不可 confirm 进 OrderCommand | `approval_expired_v0=true` |
| Kill switch | kill 后 OPEN/ADD/REVERSE 拒绝，持久 HALT | `kill_switch_v0=true` |
| Emergency gate | emergency 激活时 live/testnet 开仓 fail-closed，`force_open` 不绕过 | `emergency_gate_v0=true` |
| PositionSync / Truth | 未 sync 或 truth 未验证时开仓 blocked | `recovery_v0=true` |
| ExecutionQuote | live 下单必须 quote_id、venue 匹配、5s 内新鲜 | `execution_quote_v0=true` |
| Thin capital | equity ≤200、notional ≤100、exposure ≤200、持仓数 <3（LIVE 模式） | `capital_thin_limits_v0=true` |
| Ops gate | live + no_go → OPEN soft-block | `force_open=false`、`soft_block_modes=[live]` |
| 仓位/杠杆 | ≤8% equity、止损宽度 ≤3%、杠杆 ≤3x、持仓数 ≤3 | `sigforge_risk.yaml`（恒定） |
| 账户资金带 | equity 必须 ∈ [100, 200] | `live_capital_min/max_usdt` |

## 8. 首周人工日亏停止机制（非自动、非保证）

- **阈值:** -10 USDT/day（相对当日开始 equity），人工每日检查。
- **流程:** 触发或接近阈值 → `admin kill --confirm`（阻断新仓）→ `admin flatten --confirm`（平仓）→ 复盘，原因明确前不 resume。
- **明确表述:** 这是**人工运营停止阈值**，不是系统自动执行的"最大损失"或"损失上限保证"。当前 RiskStateService 自动日亏/回撤→HALT 闭环**未接入生产 runtime，不声称已生效**；自动闭环作为 P1 延后。

## 9. 明确禁止事项（红线）

- 修改 Phase 10 / ADR-0514 / canonical lifecycle / claim DB；创建 claim artifact。
- 调用 `validate` / `cycle-advance` / `claim-assess` / `approve`。
- 修改 Phase 13 accumulation 行为或数据。
- 让 `force_open=true` 出现在 small_live 配置。
- 复用旧 `data/` 作为 live 数据目录。
- 绕过 HITL / PositionSync / Recovery / ExecutionTruth / quote / thin-capital / ops-gate。
- 自动进行真实交易；任何真实下单必须人工确认后由 CLI 触发。
- 超出本 scope 的任何开发：RiskStateService 自动闭环、bandit/regime/FinRL、Freqtrade 清理、OKX、Chroma、新策略/新 Alpha、README/历史文档顺手修复、生产化重构。

## 10. TDD 验证范围（实施阶段）

**新增测试（`tests/test_cli_small_live_dirs.py` 等）：**
- 单元：`trade` / `trade-confirm` 默认 `config`/`data` 保持；显式 `--config-dir/--data-dir` 正确透传；`mode_from_args` 不受影响。
- 集成：tmp 目录构造 small_live 四件套 fixture → `build_live_app` → 断言 backend=native、adapter=BinanceExchange、mode=live、data 文件全部落在 tmp data dir。
- 隔离：构建 small_live app 前后 canonical/phase13 文件 hash 不变；`data/`、`data/soak_testnet/` 无新增文件。
- 配置：`force_open=false`、capital 100/200、`auto_confirm_modes=[]`、symbols=[BTC/USDT] 断言。

**回归：** 现有 231 个定向测试（claim/ops-gate/phase13/native/live/safety）与 CI 全量 pytest 保持绿。

## 11. 非声明（Non-claims）

- 受控真实交易实验 ≠ Alpha Validity ≠ Profitability Claim ≠ Production Promotion。
- 通过本 spec 不授予任何自动交易权限；实验期间冻结非必要功能开发。
- 日亏停止为人工运营阈值，非系统保证。

## 12. Out of scope（明确延后）

- RiskStateService 自动日亏/回撤闭环接入 runtime（P1）。
- `ops-gate` / `fill-ingest` 增加 `--config-dir/--data-dir`（P1）。
- small_live 的 Feishu 告警与每日报告 cron（P1）。
- live_alpha 样本累计、execution-gap、paper-vs-live 观察（实验开始后）。
- 文档纠偏（README / 默认配置 / Phase 13 spec 状态头）。
