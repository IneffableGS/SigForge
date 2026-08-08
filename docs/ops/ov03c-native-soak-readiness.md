# Operational Verification-03C — Native Testnet Soak Readiness

**Date:** 2026-07-22  
**Status:** **GO (Wiring)** · **GO (Mini Soak Gate)** · **14d Soak RUNNING**  
**Soak Day0:** `2026-07-22 23:29:14`（本地） / `2026-07-22 15:29:14 UTC`  
**Soak Day14 target:** `2026-08-05 23:29:14`（本地） / `2026-08-05 15:29:14 UTC`  
**Code Freeze:** 2026-07-22 → 2026-08-05（见 [native-soak-14d-ops.md](./native-soak-14d-ops.md)）  
**Prior gates:** OV-04C PASS · Native Recovery Wiring · Position Source Hardening · Day0 Recovery PASS · First Trade + Mini Soak (≥3) 2026-07-22T09:35Z

**Soak Ops Pack：**

| 文档 | 用途 |
|------|------|
| [native-soak-14d-ops.md](./native-soak-14d-ops.md) | Code Freeze · 总览 · Day14 出口 |
| [native-soak-daily-checklist.md](./native-soak-daily-checklist.md) | 每日检查 |
| [native-soak-restart-drill.md](./native-soak-restart-drill.md) | Day3 / Day7 / Day12 Drill |
| [native-soak-metrics.md](./native-soak-metrics.md) | 指标定义与累计表 |
| [native-soak-incident-log.md](./native-soak-incident-log.md) | Incident 记录 |

---

## 0. OV-03C 验证摘要（2026-07-22）

| 步骤 | 结果 | 证据 |
|------|------|------|
| 1. Soak 配置 | **PASS** | `backend=native`, `recovery_v0=true`, `risk_guard_v0=true` |
| 2. Restart Drill（未 recovery） | **PASS** | `opens_blocked=true`, `recovery_state=init_required`; OPEN / ADD / REVERSE 均被 `[POSITION_SYNC]` 拒绝 |
| 3. Recovery Drill（`--all-symbols`） | **PASS** | exit `0`；BTC/ETH futures flat vs OMS 0（见 §0.3） |
| 4. 首笔 Soak Trade | **PASS** | dual-ID + fill + `live_alpha`（见 §0.4） |
| 5. Pipeline propose（blocked 态） | **PASS** | `risk_reasons=['[POSITION_SYNC] opens blocked: ...']` |
| 6. Fail-Closed 回归 | **PASS** | OPEN/ADD/REVERSE blocked → sync 后 OPEN 放行 |
| 7. Mini Soak Gate（≥3 trades） | **PASS** | 3 fills / 3 live_alpha；restart recovery synced |

**裁决：**

- **OV-03C Wiring / Fail-Closed / CLI：** **GO**
- **Mini Soak Gate：** **GO**（2026-07-22T09:35Z）
- **14d Soak Day0 计时：** **STARTED** — `Soak Day0 = 2026-07-22 23:29:14`

Recovery 报告（PASS）：`data/soak_testnet/ops/recovery-report-20260722T090310Z.json`

### 0.1 Day0 Closure — Recovery Before State（2026-07-22T08:26Z 只读）

```json
{
  "oms_position": "0 (positions 表空；oms_orders=0；execution_fills=0)",
  "venue_position": "0.01 (fetch_position_size 读自 futures wallet BTC crossWalletBalance，非合约仓位)",
  "mismatch": true
}
```

**根因（ops 发现，非代码变更）：**

- `fetch_position_size("BTC/USDT")` 在 ccxt 返回 `BTC/USDT:USDT` 合约符号时未命中 futures position 分支，**回退**到 `fetch_balance().BTC`（= `0.01`）。
- 同期 venue 实际状态：BTCUSDT **合约空仓**（已 ops 平掉原 `-0.0242` short）；ETHUSDT isolated long `1.027`（`--all-symbols` 下 ETH 仍 PASS，因 ETH 钱包余额为 0）。
- Testnet `fapi/v1/convert/*` 返回 500；`sapi/v1/asset/transfer` 等返回 `202` 空体且余额不变；Spot testnet key 与 futures testnet key **不通用**（`-2015`）。

**Phase 2 已尝试（venue 真实修复）：**

1. `reduceOnly` market BUY `0.0242` → 平掉 BTCUSDT futures short ✅  
2. Spot / Convert / Transfer API → 无法清零 `0.01` BTC wallet 余额 ❌  

**解除阻塞需人工（Testnet UI）：**

登录 [Binance Demo Trading](https://demo.binance.com/en/my/settings/api-management) → Demo Wallet → 将 **0.01 BTC** 跨钱包余额 Convert/Transfer 为 USDT（或转出），使 `fetch_position_size("BTC/USDT")==0`。
（classic testnet 已退役/fail-closed。）

### 0.2 Runtime Dependency Checklist（Day0）

| 依赖 | 状态 | 说明 |
|------|------|------|
| `BINANCE_API_KEY` / `SECRET` | ✅ | futures testnet 可用 |
| `OPENAI_API_KEY` / `LLM_API_KEY` | ❌ | `native_soak_trade.py --dry-run` live-preflight 失败 |
| Recovery PASS | ❌ | exit `2` BLOCKED |
| HTTP proxy (`config/soak_testnet`) | ✅ | `127.0.0.1:7890` |

---

## 1. Soak 配置方案（与默认开发配置隔离）

| 项 | 默认开发 `config/` | Soak `config/soak_testnet/` |
|----|-------------------|-----------------------------|
| 主文件 | `sigforge.yaml`（`backend: freqtrade`，flags OFF） | `sigforge.yaml`（`backend: native`，Soak flags ON） |
| 数据目录 | `data/` | **`data/soak_testnet/`**（与开发 ledger 隔离） |
| FT health | `require_ft_health: true` | `require_ft_health: false` |
| HITL | `auto_confirm_modes: []` | 保持 `[]` |

### 必需 flags（Soak 配置已开）

- `oms_lifecycle_v0: true`
- `native_alpha_projection_v0: true`
- `mode_runtime_v0` / `execution_quote_v0` / `risk_guard_v0` / `kill_switch_v0`
- `fill_immutable_v0` / `outcome_lifecycle_v0` / `approval_expired_v0`
- `adapter_idempotency_v0`
- **`recovery_v0: true`**（Pipeline DI + Fail-Closed + CLI）
- `emergency_gate_v0` / `ops_gate_phases_v0` / `capital_thin_limits_v0`

### 加载方式

```text
build_demo_app(
  config_dir="config/soak_testnet",
  data_dir="data/soak_testnet",
)
```

CLI `sig-forge trade --testnet` 已退役（fail-closed）；Soak 使用 `serve-trading --env demo` / `scripts/native_soak_trade.py`（demo）。

运营入口脚本：`scripts/native_soak_trade.py`（见 §2）。

---

## 2. Native Testnet 启动入口审计

### 正确入口（能力）

| 入口 | 结果 |
|------|------|
| `build_demo_app(...)` | mode=testnet（内部标签），`_force_native_backend` → native，`BinanceExchange`（demo endpoint），`signal_bridge=null` |
| `scripts/native_soak_trade.py` | 固定 `config/soak_testnet` + `data/soak_testnet` |
| `sig-forge admin native-recovery` | Explicit recover + sync + ops JSON report |

### 误入风险（运营，不改架构）

| 风险 | 触发 | 运营解决 |
|------|------|----------|
| 误入 paper | 漏传 `--env demo`；或 `sf serve` | Soak 禁 `serve`/`sf start`；只用 soak 脚本（demo） |
| 进入 SignalBridge | 默认 yaml `backend: freqtrade` | Soak 配置强制 `backend: native` |
| 绕过 OMS lifecycle | flags OFF | Soak 配置强制 lifecycle + alpha projection |
| Restart 未 recovery 即交易 | 进程重启后忘记 sync | **Fail-Closed：** `opens_blocked=true` 直至 `native-recovery` PASS |
| mode-promote 假安全感 | promote 不换适配器 | Soak 禁止用 promote 当真入口 |

**结论：** Soak 必须使用 `config/soak_testnet` + `data/soak_testnet` + Restart Mandatory `native-recovery`。

---

## 3. PositionSync / FillRecovery（OV-03C 已验证）

### 接线状态（`build_demo_app` + `recovery_v0=true`）

| 组件 | 注入？ | 证据 |
|------|--------|------|
| PositionSync | **是** | `pipeline.position_sync` 非 None；initial `opens_blocked=true`（testnet） |
| FillRecovery | **是** | `pipeline.fill_recovery` 非 None |
| RiskGuard | **是** | `risk_guard.position_sync is pipeline.position_sync` |
| 配置互锁 | **是** | `recovery_v0=true` + testnet/live 要求 `risk_guard_v0=true`，否则 `ConfigurationError` |

### Restart Mandatory 流程

```powershell
# Day0 / 每次重启后首笔 OPEN 前（Mandatory）
sig-forge admin native-recovery --config-dir config/soak_testnet --data-dir data/soak_testnet --all-symbols

# 门禁：exit 0 且 opens_blocked=false
python scripts/native_soak_trade.py BTC/USDT --confirm
```

### OV-03C Restart Drill 结果

```
opens_blocked: True
recovery_state: init_required
open_long   → POSITION_SYNC block
add_position → POSITION_SYNC block
reverse     → POSITION_SYNC block
```

---

## 4. Readiness Matrix

| 域 | 状态 | 说明 |
|----|------|------|
| Native runtime | **READY** | testnet + native + BinanceExchange；OV-04C 已证 |
| Config | **READY** | `config/soak_testnet/` 隔离配置 |
| OMS | **READY** | lifecycle + dual-ID；须用 soak 配置 |
| PositionSync | **READY** | Fail-Closed + `admin native-recovery`；OV-03C Restart Drill PASS |
| Recovery | **READY** | CLI PASS；futures-only position source；Day0 synced |
| Emergency | **READY** | flag ON in soak；当前 CLEAR |
| Capital | **READY** | thin limits 200；flag ON in soak |
| Day0 Trade 闭环 | **READY** | ≥3 native trades + live_alpha；Mini Soak Gate PASS |

---

## 5. 是否可以开始 Day0 14 天 Soak？

### OV-03C Wiring：**GO**

Native Recovery Wiring 已实现并通过 Restart Drill；Fail-Closed 与 CLI 行为符合 Spec。

### 14d Soak Day0：**STARTED**

```text
Soak Day0  = 2026-07-22 23:29:14 (local) / 2026-07-22 15:29:14 UTC
Soak Day14 = 2026-08-05 23:29:14 (local) / 2026-08-05 15:29:14 UTC
```

观察窗口：Native Testnet · `config/soak_testnet` · `data/soak_testnet` · 每次重启后 Mandatory `native-recovery --all-symbols`。

---

## 6. Day0 解除阻塞检查清单

- [x] Venue futures 与 OMS 一致（BTC/ETH flat 后 recovery PASS）
- [x] `native-recovery --all-symbols` → `verdict=PASS`, `opens_blocked=false`
- [x] `LLM_API_KEY` 已配置（`.env`；脚本需 `bootstrap_env()`）
- [x] 首笔 soak trade 成功（dual-ID + fill + live_alpha）
- [x] Mini Soak ≥3 trades 闭环
- [x] Fail-Closed 回归 — 2026-07-22T08:35Z
- [x] **14d Soak Day0 计时启动** — 2026-07-22 23:29:14

### 0.3 Recovery PASS（2026-07-22T09:03Z）

报告：`data/soak_testnet/ops/recovery-report-20260722T090310Z.json`

- ETH 孤儿仓 `positionAmt=1.027` isolated long 已 reduceOnly 平掉
- Position Source Hardening 后 BTC wallet 不再误报

### 0.4 First Native Trade + Mini Soak（2026-07-22T09:30–09:35Z）

| # | internal_order_id | exchange_order_id | fill_id | intent | live_alpha |
|---|-------------------|-------------------|---------|--------|------------|
| 1 | `oms-sig-2d2ffb6a6595-entry` | `23322166134` | `23322166134:1` | open_long | id=5 |
| 2 | `oms-sig-712efe63e06f-entry` | `23322641713` | `23322641713:1` | add_position | id=8 |
| 3 | `oms-sig-52ff59489505-entry` | `23322825255` | `23322825255:1` | add_position | id=11 |

OMS position：BTC/USDT long `0.0093`（与 venue futures 一致；restart recovery synced）

### OV-03C Day0 Closure Report（2026-07-22T15:29Z UTC）

```json
{
  "recovery_status": "PASS (synced, opens_blocked=false)",
  "first_trade_status": "PASS (3/3 dual-ID + fill + live_alpha)",
  "mini_soak_gate": "PASS",
  "soak_status": "RUNNING",
  "soak_day0": "2026-07-22 23:29:14",
  "soak_day14_target": "2026-08-05 23:29:14",
  "code_freeze": "2026-07-22..2026-08-05",
  "blockers": [],
  "next_action": "Daily checklist + Day3/7/12 restart drills; Day14 Operational Review GO/NO-GO"
}
```
