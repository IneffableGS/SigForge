# Operational Verification-03C — Native Testnet Soak Readiness

**Date:** 2026-07-22  
**Status:** Readiness prep (config/ops only; no OMS/RiskGuard/Pipeline architecture change)  
**Prior gates:** OV-04C PASS · OV-03B Day0 baseline captured · OV-03B **NO-GO** (persistent config)

---

## 1. Soak 配置方案（与默认开发配置隔离）

| 项 | 默认开发 `config/` | Soak `config/soak_testnet/` |
|----|-------------------|-----------------------------|
| 主文件 | `sigforge.yaml`（`backend: freqtrade`，flags OFF） | `sigforge.yaml`（`backend: native`，Soak flags ON） |
| 数据目录 | `data/` | **建议** `data/soak_testnet/`（与开发 ledger 隔离） |
| FT health | `require_ft_health: true` | `require_ft_health: false` |
| HITL | `auto_confirm_modes: []` | 保持 `[]` |

### 必需 flags（Soak 配置已开）

- `oms_lifecycle_v0: true`
- `native_alpha_projection_v0: true`
- `mode_runtime_v0` / `execution_quote_v0` / `risk_guard_v0` / `kill_switch_v0`
- `fill_immutable_v0` / `outcome_lifecycle_v0` / `approval_expired_v0`
- `adapter_idempotency_v0`
- `recovery_v0: true`（模块可用；见 §3 接线缺口）
- `emergency_gate_v0` / `ops_gate_phases_v0` / `capital_thin_limits_v0`

### 加载方式

```text
build_testnet_app(
  config_dir="config/soak_testnet",
  data_dir="data/soak_testnet",
)
```

CLI `sig-forge trade --testnet` **默认仍读** `config/`（无 `--config-dir`），因此 Soak **不得**只靠裸 `--testnet` + 默认 yaml。

运营入口脚本：`scripts/native_soak_trade.py`（见 §2）。

---

## 2. Native Testnet 启动入口审计

### 正确入口（能力）

| 入口 | 结果 |
|------|------|
| `build_testnet_app(...)` | mode=testnet，`_force_native_backend` → native，`BinanceExchange`，`signal_bridge=null` |
| `sig-forge trade … --testnet` | 调用 `build_app("testnet")` → 同上（但 **config_dir 固定为 `config/`**） |

### 误入风险（运营，不改架构）

| 风险 | 触发 | 运营解决 |
|------|------|----------|
| 误入 paper | 漏写 `--testnet`；或 `sf serve`（`build_app("paper", with_execution=False)`） | Soak 禁 `serve`/`sf start`；只用 soak 脚本；checklist 写明禁止无 flag 的 `trade` |
| 进入 SignalBridge | 默认 yaml `backend: freqtrade` + 非 testnet factory | Soak 配置强制 `backend: native`；禁止 FT trade / fill-ingest 作为升档路径 |
| 绕过 OMS lifecycle | flags OFF 时仍可下单但不写 `oms_orders` | Soak 配置强制 `oms_lifecycle_v0` + `native_alpha_projection_v0`；Day0 后每日核对 `oms_orders` Δ |
| mode-promote 假安全感 | `mode-promote --to testnet` 不换适配器 | Runbook 已声明；Soak 禁止用 promote 当真入口 |

**结论：** `sig-forge trade --testnet` 是**唯一正确的 CLI 模式开关**，但**不是唯一足够的 Soak 入口**——必须叠加 `config/soak_testnet` + `data/soak_testnet`（经脚本）。

---

## 3. PositionSync / FillRecovery（只读分析）

### 现状（`build_testnet_app`）

| 组件 | 注入？ | 证据 |
|------|--------|------|
| PositionSync | **否** | `RiskGuard(..., recovery_v0` 未传；`position_sync=None`) |
| FillRecovery | **否** | factory / pipeline 无构造与挂载 |
| `recovery_v0` settings | 可读 | Soak yaml 可为 true，但 **未传入 RiskGuard** |

### 缺失位置

1. `ExecutionPipeline.__init__`（`pipeline.py` ~166–173）：构造 `RiskGuard` 时未传 `recovery_v0` / `position_sync`
2. `_build_execution_pipeline` / `build_testnet_app`：未创建 `PositionSync(oms)` / `FillRecovery(oms, exchange)`
3. 无 CLI/admin 命令在 Restart 时强制 `PositionSync.sync()`

### 最小补丁方案（**未实施**）

1. 在 `ExecutionPipeline` 于 OMS 创建后：  
   `position_sync = PositionSync(oms, recovery_v0=settings.recovery_v0)`  
   `fill_recovery = FillRecovery(oms, exchange, recovery_v0=...)`  
2. 构造 `RiskGuard(..., recovery_v0=..., position_sync=position_sync)`  
3. 将二者挂到 `pipeline` 属性，供 Restart/ops 调用（可选：admin 薄封装）

**预计 diff：** ~40–80 行（`pipeline.py` + 可选 `factory.py` / 1 个 admin 入口 + 1–2 测试）

### Frozen Principles 判定

| 原则 | 是否违反 |
|------|----------|
| 不改 OMS 合同 / `record_fill` | 否 |
| 不改 RiskGuard **规则**（仅接线已有构造参数） | 否 |
| 不新执行引擎 / Runner / Dashboard | 否 |
| 不改 Promotion Gate 阈值 | 否 |
| Flag 默认 OFF（主配置） | 否（仅 Soak 配置 ON） |

→ **允许作为后续最小接线 WP**；OV-03C **不直接改代码**。

---

## 4. Readiness Matrix

| 域 | 状态 | 说明 |
|----|------|------|
| Native runtime | **READY** | testnet + native + BinanceExchange；OV-04C 已证 |
| Config | **READY（隔离配置已建）** | `config/soak_testnet/`；默认 `config/` 仍非 Soak |
| OMS | **READY（配置开）** | lifecycle + dual-ID 路径已证；须用 soak 配置 |
| PositionSync | **READY（实现后）** | Fail-Closed + `admin native-recovery` |
| Recovery | **READY（实现后）** | FillRecovery DI + CLI |
| Emergency | **READY（机制+配置）** | flag ON in soak；当前 CLEAR |
| Capital | **READY（配置）** | thin limits 200；flag ON in soak |

---

## 5. 是否可以开始 Day0 14 天 Soak？

**NO-GO（完整 Runbook Soak）** — 因 Position Sync / Fill Recovery 在 `build_testnet_app` 路径未注入，Restart Mandatory 无法落地。

**可选：有限 Day0（已知缺口）** — 仅当运营书面接受：

- 仅用 `scripts/native_soak_trade.py` + `config/soak_testnet` + `data/soak_testnet`
- 每日人工核对 venue vs OMS 持仓；Restart 前人工 sync 检查表
- 不宣称 Phase2 Promotion Ready

推荐顺序：先做 §3 最小接线 WP → 重跑 OV-03C → 再 **GO Day0**。
