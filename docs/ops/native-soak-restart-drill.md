# Native Soak — Restart Drill Plan

**目的：** 验证 `restart → native-recovery → trade → fill → live_alpha` 全链路恢复能力。  
**原则：** 不修改 Recovery / OMS / RiskGuard 架构；只做运营演练与证据记录。

---

## 计划日程

| Drill | Soak Day | 建议日期（本地） | 窗口 |
|-------|----------|------------------|------|
| RD-1 | Day 3 | **2026-08-11** | Day0 + 3d |
| RD-2 | Day 7 | **2026-08-15** | 中期 |
| RD-3 | Day 12 | **2026-08-20** | Day14 前最后一次 |

若当日无法执行，±1 天内补做，并在 Incident Log 注明延期原因。

> Soak Cycle #2（Day0 = 2026-08-08）；Cycle #1（7/22–8/5）日程为历史记录。

---

## 标准流程（三次 Drill 相同）

### Step 0 — 基线快照

记录：

- `oms_orders` / `fills` / `live_alpha` 累计
- 当前 OMS open positions
- 最近一份 `recovery-report-*.json`

### Step 1 — Restart

1. 停止当前 soak 交易进程（若有）
2. **新建** `build_demo_app` / 新进程（模拟真实重启；classic testnet 已退役/fail-closed）
3. **不要先交易**；先确认 Fail-Closed：
   - `opens_blocked=true`
   - `recovery_state=init_required`
4. 可选：尝试 OPEN → 必须被 `[POSITION_SYNC]` 拒绝

### Step 2 — native-recovery

```powershell
sig-forge admin native-recovery `
  --config-dir config/soak_demo `
  --data-dir data/soak_testnet_v2 `
  --all-symbols `
  --json
```

**PASS 门槛：**

| 项 | 要求 |
|----|------|
| exit | `0` |
| `verdict` | `PASS` |
| `opens_blocked` | `false` |
| `recovery_state` | `synced` |
| symbols | 全部 `matched=true` |

保存报告路径到下表。

### Step 3 — Trade → Fill → live_alpha

在**同一进程已 recovery** 的前提下（或新进程再次 recovery 后）：

```powershell
# 确保 LLM_API_KEY 对进程可见
python scripts/native_soak_trade.py BTC/USDT --confirm
```

**PASS 门槛：**

| 项 | 要求 |
|----|------|
| order.success | true |
| `internal_order_id` | 存在 |
| `exchange_order_id` | 存在 |
| `execution_fills` | +1 |
| `live_alpha` | +1（`oms_fill=true`, `mode=testnet`） |

### Step 4 — 收尾

- 更新 [native-soak-metrics.md](./native-soak-metrics.md) Restart Count
- 失败则记 [Incident Log](./native-soak-incident-log.md)，**禁止**为通过 Drill 改代码绕过门禁

---

## Drill 结果表

### RD-1 · Day3 · 2026-07-25

| 项 | 结果 | 证据 |
|----|------|------|
| Fail-Closed before recovery | ☐ | |
| Recovery exit=0 / PASS | ☐ | report: |
| Trade success + dual-ID | ☐ | internal / exchange: |
| Fill + live_alpha | ☐ | fill_id / live_alpha id: |
| Overall | ☐ PASS / ☐ FAIL | |

备注：

### RD-2 · Day7 · 2026-07-29

| 项 | 结果 | 证据 |
|----|------|------|
| Fail-Closed before recovery | ☐ | |
| Recovery exit=0 / PASS | ☐ | report: |
| Trade success + dual-ID | ☐ | internal / exchange: |
| Fill + live_alpha | ☐ | fill_id / live_alpha id: |
| Overall | ☐ PASS / ☐ FAIL | |

备注：

### RD-3 · Day12 · 2026-08-03

| 项 | 结果 | 证据 |
|----|------|------|
| Fail-Closed before recovery | ☐ | |
| Recovery exit=0 / PASS | ☐ | report: |
| Trade success + dual-ID | ☐ | internal / exchange: |
| Fill + live_alpha | ☐ | fill_id / live_alpha id: |
| Overall | ☐ PASS / ☐ FAIL | |

备注：

---

## Day14 汇总门槛（Restart 维度）

| 项 | GO 倾向 | NO-GO 倾向 |
|----|---------|------------|
| 计划内 Drill | 3/3 PASS | 任一次未完成且未补做 |
| Recovery after restart | 全部 exit 0 | 多次 BLOCKED/ERROR 未根治 |
| 全链路 | 每次 Drill 至少 1 笔 fill+live_alpha | 只能 recovery 不能成交 |

---

## Soak Cycle #2 Drill 结果表（Day0 = 2026-08-08）

### RD-1 · Day3 · 2026-08-11

| 项 | 结果 | 证据 |
|----|------|------|
| Fail-Closed before recovery | ☐ | |
| Recovery exit=0 / PASS | ☐ | report: |
| Trade success + dual-ID | ☐ | internal / exchange: |
| Fill + live_alpha | ☐ | fill_id / live_alpha id: |
| Overall | ☐ PASS / ☐ FAIL | |

### RD-2 · Day7 · 2026-08-15

| 项 | 结果 | 证据 |
|----|------|------|
| Fail-Closed before recovery | ☐ | |
| Recovery exit=0 / PASS | ☐ | report: |
| Trade success + dual-ID | ☐ | internal / exchange: |
| Fill + live_alpha | ☐ | fill_id / live_alpha id: |
| Overall | ☐ PASS / ☐ FAIL | |

### RD-3 · Day12 · 2026-08-20

| 项 | 结果 | 证据 |
|----|------|------|
| Fail-Closed before recovery | ☐ | |
| Recovery exit=0 / PASS | ☐ | report: |
| Trade success + dual-ID | ☐ | internal / exchange: |
| Fill + live_alpha | ☐ | fill_id / live_alpha id: |
| Overall | ☐ PASS / ☐ FAIL | |

> Cycle #1 Drill 结果（7/25、7/29、8/3）保留在上方历史表。
