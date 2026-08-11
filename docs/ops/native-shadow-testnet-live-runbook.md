# Native Shadow / Demo / Small-Capital Live — Runbook

**唯一升档手册（Single Promotion Runbook）.** 覆盖 Native Dry Run → Testnet soak → ≤200 USDT Live 的完整阶段化升档流程。

- **Spec:** `docs/superpowers/specs/2026-07-20-native-shadow-testnet-live-design.md`
- **Plan:** `docs/superpowers/plans/2026-07-20-native-shadow-testnet-live.md`
- **Checklist:** `docs/implementation/Native_Soak_WP_Checklist.md`

## Non-claim（先声明）

本 Runbook **不**宣称：production live readiness、PnL 正确性、Freqtrade 作为主执行路径。
Human HITL（testnet/live 开仓类）为**运营强制**，非自动化 Golden。升档必须人工确认（HITL），不宣称 Production Ready。

---

## 0. 阶段总览（Stage 0–3）

| Stage | 语义 | 进入方式 | Exchange | allow_real_order | 成交写升档 |
|-------|------|----------|----------|------------------|-----------|
| 0 | 本机 Dry Run（Shadow） | `build_dry_run_app` / `--shadow-dry-run` | Binance Demo 配置可注入但 submit 关闭 | **false（构造强制）** | 否 |
| 1 | 本机短 Demo | `build_demo_app` / `serve-trading --env demo` | Binance Demo Trading | true | valid 样本 |
| 2 | VPS soak（≥14d） | `build_demo_app` on VPS | Binance Demo Trading | true | valid 样本 |
| 3 | Live ≤200 USDT | `build_live_app` / `--live` | Binance Mainnet | true | 运营观察 |

**Shadow = Native Dry Run**（`mode=dry_run`, `allow_real_order=false`），**不是** Freqtrade。
Dry Run / paper **不写** `live_alpha`。

## 0.1 重建 app 纪律（非 promote）

`ModeRuntime.promote` / `demote` **只**改 `TradingContext` / mode 字段，**不**热切换 Fake→Binance 执行适配器。

真实 testnet / live 下单**必须**用工厂按档位**重建应用**：

- Stage 1/2: `build_demo_app`（或 CLI `serve-trading --env demo`；classic testnet 已退役）
- Stage 3: `build_live_app`（或 CLI `--live`）

进程内 promote 后若仍挂 FakeExchange，只能用于 Context / 门禁演练，**不能**当作已接上真实 venue。

---

## 1. P0 Emergency Gate（最高优先级）

P0 Emergency **横切覆盖** Phase1 与 Phase2：Emergency Active 时两阶段 go 均无效。

Flag: `execution.emergency_gate_v0`（默认 OFF）。模块：`src/sigforge/application/emergency_gate.py`。

### 1.1 复用与闩

| 机制 | 用途 |
|------|------|
| `kill_switch=True` / `trading_state=HALTED` | 拒 OPEN / ADD / REVERSE（现有 RiskGuard 行为） |
| `promotion_locked=True` | 禁 Dry Run→Testnet、Testnet→Live（ops_gate + Runbook Hard） |
| `emergency_reason` | 写入 Context / 审计 / 告警 |

### 1.2 Active 时 allow / deny

```
allow:  CLOSE / REDUCE / RECOVERY（Fill Recovery、Position Sync rematch）
deny:   OPEN / ADD / REVERSE / PROMOTION（含任何升档重建 go）
```

### 1.3 触发（首版）

unexpected venue order（含 Dry Run 误真单）、position mismatch 超时、duplicate fill、ledger corruption、recovery failed、capital bypass、OMS state corruption、Runbook 定义的其他致命故障。

### 1.4 解除（人工确认，**禁自动**）

`clear_emergency()` 仅显式调用；清 `kill_switch` / `trading_state`。`promotion_locked` **不自动解除**——运营须按本 Runbook Promotion Checklist 逐项确认后手动放开。

---

## 2. Native Outcome → live_alpha · Sample Quality

### 2.1 Alpha 真相源（唯一）

- 写入链：`OMS.record_fill()` → Outcome → EvaluationLedger
- Kind: `live_alpha` = Native testnet/live 样本
- 排除：paper、Dry Run、FT bridge、无 OMS fill
- FT: 不得写 `live_alpha`；可选 `ft_shadow_alpha`（默认关、不过 ops_gate）

### 2.2 Sample Quality Gate（`sample_quality.py`）

| 规则 | 级别 |
|------|------|
| fill 存在 + `fill_id`；`oms_fill=True`；`fee_usdt` 存在（含显式 0）；mode ∈ {testnet, live}；去重 | **Hard（计数资格）** |
| `valid_samples >= 50` | **Hard（Phase2）** |
| `valid_ratio < 0.95` | **Warning only** — 不单独构成 No-Go |
| gap / decay / excess | Observation |

不合格样本**永不**计入 50。样本进度 `live_count` 只计 valid（`sample_progress.py`）。

---

## 3. 分阶段 ops_gate（Phase 1 / Phase 2）

Flag: `execution.ops_gate_phases_v0`（默认 OFF 时保持旧单一 verdict 兼容）。
CLI: `sig-forge admin ops-gate --phase 1|2|all`。

### 3.1 Phase 1 — Native Operational Gate

| 检查 | 硬/参考 |
|------|---------|
| Emergency CLEAR | 硬 |
| Dry Run ≥3 天（目标 3–7）无致命故障 | 硬 |
| HITL / Approval / Kill / stale 演练清单 | 硬 |
| Adapter 禁真单可测 | 硬 |
| 使用 `build_demo_app` 重建 | 硬 |
| 样本 / 14d / gap / decay / excess | 参考 |
| FT health | 跳过（`require_ft_health=false`） |

### 3.2 Phase 2 — Sample + Capital + Checklist

| 检查 | 硬/参考 |
|------|---------|
| Emergency CLEAR | 硬 |
| Testnet soak ≥14 天 | 硬 |
| **valid_samples ≥ 50** | 硬 |
| Capital Thin Limits 已配置（见 §4） | 硬 |
| Promotion Checklist Hard 项（全文） | 硬 |
| `valid_ratio < 95%` | Warning |
| gap / decay / excess | 参考 |
| FT health | 跳过 |

Soft-block（`should_soft_block_open`）：仅 **phase2_no_go 且 mode=live** 时挡开仓类；Emergency Active 时任意 live/testnet 挡开仓类（CLOSE 不挡）。**testnet + phase2_no_go 不 soft-block**，勿饿死 testnet soak。

---

## 4. Capital Thin Limits（`capital_thin_limits_v0`）

Live 升档档文档默认值（`CapitalThinLimitsSettings`）：

| 键 | 默认 |
|----|------|
| `live_capital_max_usdt` | 200 |
| `max_position_notional_usdt` | 100 |
| `max_open_orders` | 3 |
| `max_total_exposure_usdt` | 200 |
| `max_daily_loss_percent` | 0.10 |
| `max_daily_loss_usdt` | null（有值则优先） |

日亏上限：`effective_max_daily_loss_usdt()` = 显式 usdt 优先，否则 `live_capital_max_usdt * max_daily_loss_percent`（默认 200 × 0.10 = 20 USDT）。

---

## 5. Promotion Checklist（升档前逐项确认，Hard）

### 5.0 前置

- [ ] Emergency CLEAR 且 `promotion_locked=False`（人工确认后放开）
- [ ] 目标 mode 明确：`dry_run` → `testnet` → `live`（显式确认）

### 5.1 Phase 1 通过（Dry Run → Testnet）

- [ ] Dry Run ≥3d 无致命故障
- [ ] Adapter 禁真单可测通过（submit 在 `allow_real_order=false` 失败关闭）
- [ ] HITL / Kill / stale 演练清单通过
- [ ] 用 `build_demo_app` 重建（非仅 promote）

### 5.2 Phase 2 通过（Testnet → Live ≤200）

- [ ] Testnet soak ≥14d
- [ ] valid_samples ≥ 50（`ops-gate --phase 2` go）
- [ ] Capital Thin Limits 已配置（`live_capital_max_usdt≤200`）
- [ ] `build_live_app` / `--live` 重建；`allow_real_order` 与 mode 一致
- [ ] **独立 live API Key + IP 白名单**
- [ ] Kill switch / trading state 可用
- [ ] MVP flags 仅开启本档所需；其余默认 OFF 可回滚

### 5.3 HITL（testnet / live）

- [ ] OPEN_LONG / OPEN_SHORT / ADD / REVERSE **必须**人工确认（ApprovalPolicy）
- [ ] CLOSE / REDUCE 按配置；确认失败安全路径
- [ ] 过期 Approval（Expired）不得再 confirm 过 OrderCommand
- [ ] correlation_id / order_id / fill_id / quote_id 可审计

---

## 6. Position Sync（同步策略）

| 场景 | 要求 |
|------|------|
| Promotion（升档时） | **Mandatory** — 必须先跑 Position Sync 且无 opens_blocked |
| Restart（重启后） | **Mandatory** — 恢复前对齐持仓 |
| 周期巡检 | Testnet **30min** / Live **15min** 为 **Runbook Default Recommendation（非 Hard Gate）** |

Promotion/Restart 的 Position Sync 是 Mandatory；15/30min 周期仅为默认建议，可按运营调整，不作硬门禁。

### 6.1 Restart / Day0 Recovery（Explicit，Mandatory）

进程重启后、首笔 OPEN 类交易前，**必须**显式执行 Native Recovery（禁止依赖 Pipeline 自动恢复）：

```powershell
# Soak 配置与数据目录（示例）
sig-forge admin native-recovery --config-dir config/soak_demo --data-dir data/soak_testnet_v2 --all-symbols

# 日常重启（Active Exposure 默认）
sig-forge admin native-recovery --config-dir config/soak_demo --data-dir data/soak_testnet_v2
```

**门禁：** exit code `0` 且 `opens_blocked=false` 后才允许交易。  
`2` = BLOCKED（mismatch / 未 sync）；`1` = ERROR。

报告写入：`data/soak_testnet_v2/ops/recovery-report-*.json`

---

## 7. 降档（demote）

- [ ] 随时可 demote：**仅**改 mode / TradingContext（及可选关 flag）——**不**热切换适配器
- [ ] **不删除** EventStore / DecisionLedger / OMS Fill 历史事实
- [ ] 降档不清空 ledger；样本 soak 连续性保留

---

## 8. 相关命令速查

```powershell
# Dry Run（Shadow）
sig-forge trade --shadow-dry-run ...

# Ops gate（分阶段，需 ops_gate_phases_v0 ON）
sig-forge admin ops-gate --phase 1
sig-forge admin ops-gate --phase 2
sig-forge admin ops-gate --phase all --json

# Native Recovery（Restart Mandatory，需 recovery_v0 ON）
sig-forge admin native-recovery --config-dir config/soak_demo --data-dir data/soak_testnet_v2 --all-symbols

# 样本 / 报告
sig-forge admin fill-ingest
sig-forge admin alpha-report --json
sig-forge admin execution-gap --json
```

---

## 9. 回归门（每 WP / 升档前）

```bash
pytest tests/integration/test_wp_g01b_golden_chain.py \
       tests/test_live_mvp_flags_default_off.py \
       tests/test_sample_quality.py \
       tests/test_sample_progress_valid.py \
       tests/test_emergency_gate.py \
       tests/test_ops_gate_phases.py \
       tests/test_capital_thin_limits_settings.py -q
```

Flags 默认 OFF；G01-B / PEW T0 每 WP 保持绿。禁 glue / bus forge。
