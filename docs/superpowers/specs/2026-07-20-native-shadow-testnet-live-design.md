# Native Shadow / Testnet / Small-Capital Live — Design

> **Status:** Accepted (Design Freeze + Ops Safety Review patches)  
> **Date:** 2026-07-20  
> **Approach:** 方案 2 — 脊柱小硬化 + 运营包（Spine Hardening + Ops Package）  
> **Depends on:** [`2026-07-19-personal-live-trading-mvp-design.md`](./2026-07-19-personal-live-trading-mvp-design.md)（WP-00…WP-10 Complete）  
> **Plan:** [`docs/superpowers/plans/2026-07-20-native-shadow-testnet-live.md`](../plans/2026-07-20-native-shadow-testnet-live.md)  
> **Runbook (ops):** `docs/ops/native-shadow-testnet-live-runbook.md`（WP-D 创建）  
> **Checklist (ops):** `docs/implementation/Native_Soak_WP_Checklist.md`（WP-D 创建）

### Non-claim

本文**不**宣称：production live readiness、PnL / 收益正确性、OKX 执行就绪、Freqtrade 作为升档主路径。  
Human HITL（testnet/live 开仓类）为**运营要求**，不是自动化 Golden。  
gap / decay / excess_alpha 首版为**观察指标**，不是 Live 硬门。  
`valid_ratio` 告警不是 No-Go 条件。

---

## 0. 冻结决策摘要

| 项 | 冻结选择 |
|----|----------|
| 执行主路径 | Native OMS + Binance（USDT-M） |
| Analytics | Native Fill/Outcome → alpha-report / ops_gate |
| Freqtrade | 可选 Analytics Shadow；不在升档梯子；不共享 testnet/live 交易 key；不参与 Go/No-Go |
| Shadow | **Native Dry Run**（非 FT 旁路） |
| 升档梯子 | paper → Native Dry Run → Binance Testnet soak → Small Capital Live（≤200 USDT） |
| Soak | Dry Run ≥3–5 天；Testnet ≥14 天 + ≥50 **valid** Native Outcome 样本 |
| Go/No-Go | P0 Emergency 横切；Phase1 运营硬门；Phase2 样本+资本+Checklist；gap/decay/excess 观察；`valid_ratio` Warning |
| 部署 | 本机 Dry Run + 短 Testnet → VPS 做 14 天 soak 与 Live |
| 实现策略 | 方案 2；不做常驻 Runner / 大 Dashboard / 新 Risk Engine / Phase3 |

---

## 1. 目标与约束

### 1.1 目标

1. **Dry Run 显式能力** — 进程级 Native Shadow，禁 venue 真单  
2. **Native Outcome→alpha** — 升档样本唯一来自 Native OMS 闭环；Sample Quality 过滤计数  
3. **分阶段 ops_gate + P0 Emergency** — Emergency 覆盖 Phase1/2；Phase1/2 硬门分离  
4. **Native Runbook + Promotion Checklist** — 唯一升档运营手册（本机→VPS）

### 1.2 硬约束（执行真相）

1. **Native OMS 为唯一执行事实源** — Intent/Order/Fill/Position/Outcome 以 Native 为准；FT 无成交写入权。  
2. **成交事实** — testnet/live 仅 `OMS.record_fill()`；ACK ≠ Filled。  
3. **AI / Strategy** — 只提 TradeIntent；不可绕过 RiskGuard / ApprovalPolicy。  
4. **小步可回滚** — Flag 默认 OFF；降档不删账本事实；不引入第二执行引擎 / Runner / Dashboard。  
5. **G01-B** — Golden 不可回归；不把 Golden 绑成 live 路径。  
6. **不修改** OMS / RiskGuard / ApprovalPolicy / TradingContext / ExchangeAdapter **核心合同**（仅扩展枚举字段、配置键、闩与投影过滤）。

### 1.3 与旧 P0 的关系

| 旧 P0 | 本设计 |
|-------|--------|
| Freqtrade 执行 + fill-ingest → `live_alpha` | Native Outcome → `live_alpha`（语义重定义） |
| `p0-live-alpha-runbook.md` 升档主手册 | **Deprecated for promotion**；FT Analytics Shadow 参考 |
| 单一 gate（常含 FT health） | P0 Emergency + Phase1/2；`require_ft_health: false`（Native 升档档） |

---

## 2. 总体架构

```
L1 MarketDataHub → MarketSnapshot → Strategy / L2–L4
                         │
                         ▼
                    TradeIntent
                         │
         TradingContext + ExecutionQuote
                         │
    RiskGuard → Approval → PositionSizer → RiskGuard.post
                         │
                    OrderCommand
                         │
              LiveOMS → ExchangeAdapter
                         │
              OMS.record_fill() ＝ Filled 真相
                         │
              Outcome → EvaluationLedger (live_alpha 投影 + Sample Quality)
                         │
              alpha-report / P0 Emergency + Phase1/2 ops_gate
```

| 轨 | 职责 | 不负责 |
|----|------|--------|
| Native 执行轨 | 完整脊柱至 Fill/Outcome | Alpha 研究、FT 撮合 |
| Analytics 轨 | 消费 Native Outcome/Fill；报告与门禁 | 下单、成交写入 |

---

## 3. Dry Run + Mode 行为矩阵

### 3.1 四种运行语义（不可混用）

| 语义 | 进入方式 | Exchange | `allow_real_order` | 成交 |
|------|----------|----------|--------------------|------|
| paper | `build_paper_app` | FakeExchange | false | Fake → OMS |
| **Native Dry Run** | `build_dry_run_app` | Binance testnet 配置可注入 | **false（构造强制）** | **禁止** venue 真单与交易所 fill |
| testnet | `build_testnet_app` | Binance Testnet | true | 仅 `record_fill` |
| live | `build_live_app` | Binance Mainnet | true | 仅 `record_fill` |

- Dry Run ≠ paper；≠ CLI 单次 `--dry-run`。  
- 标识：`mode=dry_run`，`venue=binance_testnet`。  
- `submit_order` 在 `allow_real_order=false` 时**失败关闭**。  
- `promote`/`demote` 只改 Context；语义切换必须**重建 app**。

### 3.2 行为矩阵（摘要）

| 维度 | paper | Dry Run | testnet | live |
|------|-------|---------|---------|------|
| 开仓 HITL | 可 auto | 演练 Approval | 必须人工 | 必须人工 |
| ExecutionQuote | 宽松 | 必须绑定 venue | stale 硬拒开仓 | stale 硬拒开仓 |
| Capital | 宽松 | 可演练薄限额 | 中 | **≤200 + Thin Limits** |
| 升档 alpha | 否 | 否 | valid 样本 | 运营观察 |
| 部署 | 本机 | 本机 3–5 天 | 本机→VPS ≥14 天 | VPS；独立 mainnet key |

---

## 4. P0 Emergency Gate（Ops Safety Patch）

### 4.0 优先级

**P0 Emergency Gate 为最高优先级**，横切覆盖 Phase1 与 Phase2：

```
P0 Emergency Active ──► Phase1/Phase2 go 无效；禁升档与开仓类
        │
        ▼ (CLEAR)
   Phase1 Operational Gate
        │
        ▼
   Phase2 Sample + Capital + Checklist
```

**不**新增 Phase3；**不**新增 Risk Engine / Emergency Service。

### 4.1 复用与闩

| 机制 | 用途 |
|------|------|
| `kill_switch` / `trading_state=HALTED` | 拒 OPEN / ADD / REVERSE（现有 RiskGuard 行为） |
| `promotion_locked` | 禁 Dry Run→Testnet、Testnet→Live（ops_gate + Runbook Hard） |
| Emergency 原因码 | 写入 Context/审计/告警（实现可用旗标 + reason 字符串） |

### 4.2 Active 时允许 / 禁止

```
allow:  CLOSE / REDUCE / RECOVERY（Fill Recovery、Position Sync rematch）
deny:   OPEN / ADD / REVERSE / PROMOTION（含任何升档重建 go）
```

解除：人工确认 + Sync/Recovery 清单 + CLEAR 旗标；**禁止自动解除**。

### 4.3 触发（首版）

unexpected venue order（含 Dry Run 误真单）、position mismatch 超时、duplicate fill、ledger corruption、recovery failed、capital bypass、OMS state corruption、Runbook 定义的其他致命故障。

---

## 5. Native Outcome → alpha · Sample Quality · 分阶段 ops_gate

### 5.1 Alpha 真相源

| 规则 | 说明 |
|------|------|
| 写入链 | `OMS.record_fill()` → Outcome → EvaluationLedger |
| Kind | `live_alpha` = Native testnet/live 样本（不再代表 FT） |
| 升档计数 | 仅 **valid** 样本（见 §5.2） |
| 排除 | paper、Dry Run、FT bridge、无 OMS fill |
| 幂等 | 同 `fill_id` / outcome id 不计重复 |
| FT | 不得写升档 `live_alpha`；可选 `ft_shadow_alpha`（默认关、不进 ops_gate） |

### 5.2 Sample Quality Gate

| 规则 | 级别 |
|------|------|
| fill 存在 + `fill_id`；Outcome 终态完整；fee 存在（含显式 0）；去重；非 orphan；`mode ∈ {testnet,live}` | **Hard（计数资格）** |
| **`valid_samples >= 50`** | **Hard（Phase2）** |
| **`valid_ratio < 0.95`** | **Warning only** — **不**单独构成 No-Go |
| gap / decay / excess | Observation |

不合格样本**永不**计入 50。完整性 ≠ Alpha Quality。

### 5.3 Phase 1 — Native Operational Gate

| 检查 | 硬/参考 |
|------|---------|
| Emergency CLEAR | 硬 |
| Dry Run ≥3 天（目标 3–5）无致命故障 | 硬 |
| HITL / Approval / Kill / stale 演练清单 | 硬 |
| Adapter 禁真单可测 | 硬 |
| 使用 `build_testnet_app` 重建 | 硬 |
| 样本 / 14d / gap / decay / excess | 参考 |
| FT health | 跳过 |

### 5.4 Phase 2 — Sample + Capital + Checklist

| 检查 | 硬/参考 |
|------|---------|
| Emergency CLEAR | 硬 |
| Testnet ≥14 天 | 硬 |
| **valid_samples ≥ 50** | 硬 |
| Capital Thin Limits 已配置（见 §6） | 硬 |
| Promotion Checklist Hard 项 | 硬（§7） |
| `valid_ratio < 95%` | Warning |
| gap / decay / excess | 参考 |
| FT health | 跳过 |

Soft-block：仅 **phase2_no_go 且 mode=live** 时挡开仓类；勿误杀 testnet soak。

### 5.5 配置默认（Native 升档档）

- `alpha.ops_gate.require_ft_health: false`  
- `alpha.min_live_samples: 50`（计 **valid**）  
- `alpha.soak_days_target: 14`  
- 首版不把 gap/decay/excess 设为阻断  

---

## 6. Capital Thin Limits（≤200 USDT Live）

| 键 | 默认 | 说明 |
|----|------|------|
| `live_capital_max_usdt` | **200** | 冻结硬顶 |
| `max_position_notional_usdt` | **100** | ≤50% 资本 |
| `max_open_orders` | **3** | 防挂单喷溅 |
| `max_total_exposure_usdt` | **200** | 与资本硬顶对齐 |
| `max_daily_loss_percent` | **0.10** | 相对 `live_capital_max_usdt`（200→等效 20） |
| `max_daily_loss_usdt` | `null` | **若设置则优先生效**；否则用 percent×capital_max |

落入现有 CapitalGuard / Risk 配置；**不**引入 Portfolio Risk 引擎。日亏触发 → HALTED 开仓（复用 Kill/状态）。

---

## 7. Promotion Checklist（双层）

### 7.1 ops_gate 自动化子集（Hard）

- Emergency CLEAR  
- soak_days ≥ 14  
- valid_samples ≥ 50  
- capital_max ≤ 200 且 Thin Limits 键已配置  
- Position Sync `opens_blocked == false`（查询时点）  

### 7.2 Runbook 人工 Hard

```
[ ] Emergency CLEAR
[ ] ≥14 days Testnet soak
[ ] ≥50 valid Native Outcome samples
[ ] Capital PASS (200 + thin limits)
[ ] Position Sync PASS (promotion-time)
[ ] Recovery PASS
[ ] HITL PASS
[ ] Kill PASS
[ ] Mainnet Key PASS（独立 key）
[ ] IP Whitelist PASS
[ ] Rebuild build_live_app（非 promote）
        ↓
      Phase2 GO
```

---

## 8. Position Sync

| 场景 | 策略 | 级别 |
|------|------|------|
| Promotion（任意升档）前 | 必须 Sync PASS | **Mandatory Hard** |
| Restart 后、首笔开仓类前 | 必须 Sync | **Mandatory Hard** |
| Testnet soak 例行 | 启动 + **每 30 min**（建议） | **Runbook Default**（非 Hard Gate） |
| Live ≤200 例行 | 启动 + **每 15 min** + 空闲≥30min 后首次 OPEN 前（建议） | **Runbook Default**（非 Hard Gate） |

不一致 → 告警 + 阻断开仓；**不静默改写** OMS Position（MVP 已冻结）。

---

## 9. 运营包

### 9.1 文档单一入口

| 文档 | 角色 |
|------|------|
| `docs/ops/native-shadow-testnet-live-runbook.md` | **唯一升档运营手册** |
| `docs/implementation/Native_Soak_WP_Checklist.md` | WP 勾选 + Promotion Checklist |
| `docs/ops/p0-live-alpha-runbook.md` | Deprecated for promotion |
| `docs/implementation/Live_MVP_WP_Checklist.md` | 架构验收；链到 Native Runbook |

### 9.2 运行阶段

```
Native Dry Run（本机 3–5 天）
  → Testnet 真单短跑（本机）
  → VPS Testnet Soak（≥14 天，valid→50）
  → Small Capital Live（≤200 USDT，VPS）
```

切换：停旧进程 + `build_*_app`。禁止 promote 热切换执行语义。  
VPS：迁配置/密钥/环境；禁样本双写；FT 默认不部署。

---

## 10. 验收标准（Done）

1. Dry Run 工厂 + 构造级 `allow_real_order=false`；submit 禁真单可测  
2. Native→`live_alpha`；FT 不写升档 kind；Sample Quality 过滤；valid≥50 Hard；ratio Warning  
3. P0 Emergency（Kill/HALTED + promotion_locked）；Phase1/2 ops_gate；Thin Limits 配置  
4. Native Runbook + Checklist；P0 降级声明；Sync 节奏为 Runbook 默认；Promotion/Restart Mandatory  
5. T0+T1+T3 不回归；flags 默认 OFF  
6. Non-claim 可见；不以收益为 Live 硬门  

---

## 11. 显式非目标

- 常驻 Runner、大型 Dashboard、新 Risk Engine、Emergency Service、Phase3  
- FT 主路径 / 共享 testnet/live 交易 key  
- 以收益 / excess / `valid_ratio` 为 Live No-Go  
- OKX / 无 HITL 全自动开仓 / Production Ready 宣称  
- 用 promote 代替重建 app  
- 重设计 OMS / RiskGuard / ApprovalPolicy 核心合同  

---

## 12. 实现切片（→ Plan WP-A…D）

| WP | 内容 |
|----|------|
| WP-A | `build_dry_run_app` + Adapter 守卫 + CLI 命名区分 |
| WP-B | Outcome→`live_alpha`；停 FT 升档写入；Sample Quality；幂等 |
| WP-C | P0 Emergency + Phase1/2 ops_gate + Capital Thin Limits + soft-block |
| WP-D | Native Runbook + Checklist + P0 降级 + Sync 默认建议文案 |

Flags 默认 OFF；TDD；小步可回滚；不回归 G01-B。

---

## 13. 修订记录

| 日期 | 变更 |
|------|------|
| 2026-07-20 | 初稿 §1–§4 冻结 |
| 2026-07-20 | **Accepted + Ops Safety patches：** P0 Emergency；Sample Quality（valid Hard / ratio Warning）；Capital Thin Limits（daily loss %）；Promotion Checklist 双层；Position Sync Mandatory vs Runbook Default；Revise→Go |
