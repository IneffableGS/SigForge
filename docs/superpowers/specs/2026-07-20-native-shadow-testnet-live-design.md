# Native Shadow / Testnet / Small-Capital Live — Design

> **Status:** Accepted (design freeze)  
> **Date:** 2026-07-20  
> **Approach:** 方案 2 — 脊柱小硬化 + 运营包  
> **Depends on:** [`2026-07-19-personal-live-trading-mvp-design.md`](./2026-07-19-personal-live-trading-mvp-design.md)（WP-00…WP-10 Complete）  
> **Runbook (ops):** `docs/ops/native-shadow-testnet-live-runbook.md`（实现阶段创建；本文件为设计源）  
> **Checklist (ops):** `docs/implementation/Native_Soak_WP_Checklist.md`（实现阶段创建）

### Non-claim

本文**不**宣称：production live readiness、PnL / 收益正确性、OKX 执行就绪、Freqtrade 作为升档主路径。  
Human HITL（testnet/live 开仓类）为**运营要求**，不是自动化 Golden。  
gap / decay / excess_alpha 首版为**观察指标**，不是 Live 硬门。

---

## 0. 冻结决策摘要

| 项 | 冻结选择 |
|----|----------|
| 执行主路径 | Native OMS + Binance（USDT-M） |
| Analytics | Native Fill/Outcome → alpha-report / ops_gate |
| Freqtrade | 可选 Analytics Shadow；不在升档梯子；不共享 testnet/live 交易 key；不参与 Go/No-Go |
| Shadow | **Native Dry Run**（非 FT 旁路） |
| 升档梯子 | paper → Native Dry Run → Binance Testnet soak → Small Capital Live（≤200 USDT） |
| Soak | Dry Run ≥3–5 天；Testnet ≥14 天 + ≥50 笔 Native Outcome 样本 |
| Go/No-Go | 分阶段：Phase1 运营硬门；Phase2 样本+soak+资本硬门；gap/decay/excess 参考 |
| 部署 | 本机 Dry Run + 短 Testnet → VPS 做 14 天 soak 与 Live |
| 实现策略 | 方案 2（最小代码硬化 + 运营包）；不做常驻 Runner / 大 Dashboard |

---

## 1. 目标与约束

### 1.1 目标

在 Live MVP 架构已 Accepted 的前提下，交付可运营的升档闭环：

1. **Dry Run 显式能力** — 进程级 Native Shadow，禁 venue 真单  
2. **Native Outcome→alpha** — 升档样本唯一来自 Native OMS 闭环  
3. **分阶段 ops_gate** — Phase1 / Phase2 硬门分离  
4. **Native Runbook** — 唯一升档运营手册（本机→VPS）

### 1.2 硬约束（执行真相）

1. **Native OMS 为唯一执行事实源**  
   Intent、Order、Fill、Position、Outcome 均以 Native 链路为准。  
   Freqtrade **不进入执行路径**，**不拥有**成交事实写入权。

2. **成交事实**  
   testnet / live 成交只能来自 `OMS.record_fill()`。  
   Adapter ACK ≠ Filled。

3. **AI / Strategy 边界**  
   只提出 TradeIntent；不可绕过 RiskGuard / ApprovalPolicy。

4. **小步可回滚**  
   Flag 默认纪律保持；降档不删除 EventStore / Ledger / OMS 历史事实。  
   不引入第二执行引擎；不建设常驻 Runner 平台与大型 Dashboard。

5. **G01-B**  
   Paper Production Event Golden 不可回归；不把 Golden 绑成 live 路径。

### 1.3 与旧 P0 的关系

| 旧 P0 | 本设计 |
|-------|--------|
| Freqtrade 执行 + fill-ingest → `live_alpha` | Native Outcome → `live_alpha`（语义重定义） |
| `p0-live-alpha-runbook.md` 升档主手册 | **降级**为 FT Analytics Shadow 参考 |
| 单一 gate（常含 FT health / gap 硬门） | Phase1 / Phase2；FT health 不参与；gap/decay/excess 观察 |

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
              Outcome → EvaluationLedger (live_alpha 投影)
                         │
              alpha-report / 分阶段 ops_gate
```

**双轨：**

| 轨 | 职责 | 不负责 |
|----|------|--------|
| Native 执行轨 | 完整脊柱至 Fill/Outcome | Alpha 研究、FT 撮合 |
| Analytics 轨 | 消费 Native Outcome/Fill；报告与分阶段门禁 | 下单、成交写入 |

Freqtrade（若启用）= 独立 Analytics Shadow 进程/容器；独立 key；**不在**升档梯子。

---

## 3. Dry Run + Mode 行为矩阵

### 3.1 四种运行语义（不可混用）

| 语义 | 进入方式 | Exchange | `allow_real_order` | 成交 |
|------|----------|----------|--------------------|------|
| paper | `build_paper_app` | FakeExchange | false | Fake → OMS |
| **Native Dry Run / Shadow** | `build_dry_run_app`（新增） | Binance testnet **配置可注入**（鉴权/行情/Quote） | **false（构造强制）** | **禁止** venue 真单与交易所 fill |
| testnet | `build_testnet_app` | Binance Testnet | true | 仅 `record_fill` |
| live | `build_live_app` | Binance Mainnet | true | 仅 `record_fill` |

**定义冻结：**

- Dry Run **不是** paper（Fake vs 真实 venue 配置）。  
- Dry Run **不是** CLI 单次 `--dry-run`（仅风控预检）。  
- 建议标识：`mode=dry_run`，`venue=binance_testnet`，与 testnet 真单日志可区分。  
- `submit_order` 在 `allow_real_order=false` 时**失败关闭**，不得静默成功 ACK。

### 3.2 行为矩阵

| 维度 | paper | Dry Run | testnet | live |
|------|-------|---------|---------|------|
| 开仓 HITL | 可 auto | 必须演练 Approval 路径 | 必须人工 | 必须人工 |
| CLOSE/REDUCE | 可配置 | 可配置（仍无真单） | 可配置 | 可配置 |
| ExecutionQuote | 宽松 | 必须可拉且绑定 venue；按 testnet 规则演练 stale | stale 硬拒开仓 | stale 硬拒开仓 |
| Capital | 宽松 | 可配置演练 200 顶 | 中 | **≤200 USDT 硬顶** |
| Outcome→升档 alpha | 否（`paper_alpha`） | **否**（可选 `dry_run_alpha`，不计升档） | 是 | 是（运营观察） |
| Golden | 可 | 否 | 否 | 否 |
| 部署 | 本机 | 本机 3–5 天 | 本机短跑 → VPS ≥14 天 | VPS；独立 mainnet key |

### 3.3 ModeRuntime 边界

```
paper ──(重建 app)──► dry_run ──(重建)──► testnet ──(重建)──► live
                         ▲                    │
                         └──── 降档 / 重建回退（不删账本）─┘
```

- `promote` / `demote` **只**改 TradingContext，**不**热切换 Adapter，**不**改变执行语义。  
- Dry Run → Testnet → Live：**停旧进程 + 重新 `build_*_app`**。  
- 禁止用「testnet + allow_real_order=false」口头代替显式 `dry_run` 语义。

---

## 4. Native Outcome → alpha 与分阶段 ops_gate

### 4.1 Alpha 真相源

| 规则 | 说明 |
|------|------|
| 写入链 | `OMS.record_fill()` → Outcome（PEW-1）→ EvaluationLedger 投影 |
| Kind | `live_alpha` = **Native** testnet/live 样本（语义重定义；不再代表 Freqtrade） |
| 升档计数 | 仅 `mode ∈ {testnet, live}` 且具备真实 OMS Fill/Outcome 闭环 |
| 排除 | paper、Dry Run、FT bridge fill、无 OMS fill 的 intent |
| 幂等 | 同一 `fill_id` / outcome id 不计重复样本 |
| FT | 不得写入升档用 `live_alpha`；可保留独立 `ft_shadow_alpha`（默认不启用、不进 ops_gate） |

`paper_alpha` 仍专用于 paper。Dry Run 可选 `dry_run_alpha`，ops_gate **忽略**。

execution-gap：intent 预期价 vs **Native** fill 价。

### 4.2 Phase 1 — Native Operational Gate

证明具备持续运行 Testnet 的能力（出 Dry Run / 维持 Testnet 运营合格）。

| 检查 | 硬/参考 | 门槛 |
|------|---------|------|
| Dry Run 天数 | 硬 | ≥3 天（目标 3–5）无致命故障 |
| HITL / Approval / Kill / stale quote 演练清单 | 硬 | 全过 |
| Adapter 守卫（Dry Run 禁真单） | 硬 | 可测失败关闭 |
| 重建升档纪律 | 硬 | 使用 `build_testnet_app`，非仅 promote |
| 样本 / 14d soak | 参考 | 不挡进入 Testnet 真单 |
| gap / decay / excess | 参考 | 不挡 |
| FT health | 跳过 | 不参与 |

致命故障（runbook 细化）：反复崩溃、账本损坏、误真单、Position Sync 静默改写等。

### 4.3 Phase 2 — Native Outcome + 精简 Alpha Gate

进入 ≤200 USDT Live 的条件。

| 检查 | 硬/参考 | 门槛 |
|------|---------|------|
| Testnet 连续天数 | 硬 | ≥14 天 |
| Native `live_alpha` 样本 | 硬 | ≥50 笔 |
| 资本硬顶 | 硬 | `live_capital_max_usdt=200` + 独立 mainnet key |
| Position Sync / Recovery / HITL 升档清单 | 硬 | 全过 |
| execution-gap p50 | 参考 | 记录，不硬挡 |
| decay / excess_alpha | 参考 | 记录，不硬挡 |
| FT health | 跳过 | 不参与 |

**Verdict：** `phase1_go|no_go`、`phase2_go|no_go`。  
CLI：`sig-forge admin ops-gate --phase 1|2`（或一次输出两阶段）。

Soft-block 建议：仅在 **phase2_no_go** 且目标 mode=live 时阻挡开仓类 intent；勿用 phase2 样本不足误杀 testnet soak。

### 4.4 配置默认（Native 升档档）

- `alpha.ops_gate.require_ft_health: false`  
- 首版不把 gap/decay/excess 阈值设为阻断（可保留字段供观察）

---

## 5. 运营包

### 5.1 文档单一入口

| 文档 | 角色 |
|------|------|
| `docs/ops/native-shadow-testnet-live-runbook.md` | **唯一升档运营手册** |
| `docs/implementation/Native_Soak_WP_Checklist.md` | 与代码切片对齐的勾选清单 |
| `docs/ops/p0-live-alpha-runbook.md` | **Deprecated for promotion**；FT Analytics Shadow 参考 |
| `docs/implementation/Live_MVP_WP_Checklist.md` | 架构验收；不重复维护升档流程；链到 Native Runbook |

### 5.2 运行阶段（操作序）

```
Native Dry Run（本机 3–5 天）
  → Testnet 真单短跑（本机）
  → VPS Testnet Soak（≥14 天，样本→50）
  → Small Capital Live（≤200 USDT，VPS）
```

切换语义：停旧进程 + `build_dry_run_app` / `build_testnet_app` / `build_live_app`。  
禁止 promote 热切换执行语义。

### 5.3 VPS 迁移原则

- VPS = Testnet Soak 与 Live **正式**运行环境。  
- 迁移：**配置、密钥策略、运行环境**；不把「执行状态热迁移」当作升档手段。  
- 样本 DB：**禁止双写**导致 alpha/sample 计数污染（单一写入端或明确接续策略）。  
- FT **默认不部署**；若启用仅 Analytics Shadow、独立 key、不进 ops_gate。  
- HITL：runbook 指定一种默认通道（本机连 VPS CLI/API 或告警+确认）。

### 5.4 Stage 要点（供 Runbook 展开）

**Stage 0 — 本机就绪：** testnet key、preflight、flags 纪律、明确重建 app。  

**Stage 1 — Dry Run：** 全链路演练；禁真单证据；每日健康；Phase1 go → 允许重建 testnet。  

**Stage 2 — 本机 Testnet 短跑：** HITL 闭环；Native→`live_alpha`；Phase1 维持。  

**Stage 3 — VPS Soak：** 常驻 + cron（alpha-report、ops-gate、告警）；→ Phase2 go。  

**Stage 4 — Live ≤200：** 独立 mainnet key + IP 白名单；HITL；首周收敛频率；随时停机/降档。

---

## 6. 验收标准（本阶段 Done）

### 6.1 代码 / 测试

1. Dry Run 工厂 + 构造级 `allow_real_order=false`；submit 禁真单可测  
2. Native Fill/Outcome → `live_alpha`；FT 不再写入升档 kind（或仅 `ft_shadow_alpha`）  
3. 分阶段 ops_gate；Phase2 硬门 = 14d + 50 + 资本 200 配置；gap/decay/excess/FT 非硬挡  
4. T0+T1+T3 不回归；Live MVP flags 默认 OFF 纪律保持  

### 6.2 文档 / 运营

5. Native Runbook + Soak Checklist 可执行  
6. 旧 P0 runbook 已降级声明  
7. Non-claim 可见  

### 6.3 运营通过（非 Golden）

8. Phase1 go 后至少一次本机 testnet 真单 HITL 闭环  
9. Phase2 go 前必须：≥14 天 Testnet + ≥50 Native Outcome + 200 USDT 限制已配置；其后才允许 `build_live_app`

---

## 7. 显式非目标

- 常驻 Runner 平台、大型 Dashboard  
- FT 重回执行主路径或共享 testnet/live 交易 key  
- 以收益 / excess alpha 为正作为首版 Live 硬门  
- OKX、全自动无 HITL 开仓  
- 宣称 production live readiness / PnL 正确性  
- 用 ModeRuntime.promote 代替重建 app  

---

## 8. 建议实现切片（Roadmap → Implementation Plan）

| 切片 | 内容 |
|------|------|
| WP-A | `build_dry_run_app` + Adapter 守卫 + CLI/文档与单次 `--dry-run` 命名区分 |
| WP-B | Outcome→`live_alpha`；停 FT 升档写入；幂等；可选 `ft_shadow_alpha` / `dry_run_alpha` |
| WP-C | 分阶段 ops_gate + Native 升档配置默认（`require_ft_health: false`） |
| WP-D | Native Runbook + Soak Checklist + P0 降级声明 + Live MVP Checklist 链接 |

每切片：TDD；小步可回滚；不改 G01-B harness 为 live 路径。

---

## 9. 修订记录

| 日期 | 变更 |
|------|------|
| 2026-07-20 | 初稿：头脑风暴 §1–§4 冻结 Accepted；方案 2；双轨 Analytics 挂 Native；Shadow=Dry Run；资本硬顶 200 USDT |
