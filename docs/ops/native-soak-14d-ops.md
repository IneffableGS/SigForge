# Native Testnet 14d Soak — Operations Pack

**Status:** RUNNING  
**Code Freeze:** 2026-07-22 → 2026-08-05  
**Soak Day0:** `2026-07-22 23:29:14`（本地） / `2026-07-22 15:29:14 UTC`  
**Soak Day14 target:** `2026-08-05 23:29:14`（本地） / `2026-08-05 15:29:14 UTC`  
**Profile:** `config/soak_testnet` + `data/soak_testnet`  
**Readiness:** `docs/ops/ov03c-native-soak-readiness.md`

---

## 1. 当前唯一目标

证明 **Native OMS + Recovery + RiskGuard + Binance Demo Trading** 能连续稳定运行 **14 天**。
（classic testnet 已退役/fail-closed；本 soak 的 v2 线为 demo。）

本阶段验证的是 **Operational Stability**，不是架构设计或功能开发。

---

## 2. Code Freeze（强制）

| 窗口 | 规则 |
|------|------|
| `2026-07-22` ~ `2026-08-05` | **Code Freeze** |

### 禁止修改

- Native Recovery Wiring / PositionSync / FillRecovery
- OMS contract / lifecycle
- RiskGuard / Fail-Closed interlock
- Pipeline Composition Root（非 Critical Bug Fix）
- Promotion Gate / ops_gate 升档公式
- 新增 Flags / Services / 新分层
- Alpha / 策略优化、架构重构、新功能开发
- Day14 前 **Promotion** 或进入 Small Capital Live

### 仅允许

| 类别 | 示例 |
|------|------|
| Critical Bug Fix | 导致无法下单 / 无法 recovery / 数据损坏的致命缺陷（须记 Incident） |
| 文档 | Soak checklist、runbook、incident log、metrics 填报 |
| 运维脚本 | 只读检查、日检汇总、报表导出、**Auto Ops Pack**（`scripts/ops/`、`tools/ops/`）；不得改交易语义 |

任何 Critical Fix 必须：先记 Incident → 最小 diff → 回归相关 pytest → 再继续 Soak。

---

## 3. 文档索引

| 文档 | 用途 |
|------|------|
| [native-soak-auto-ops.md](./native-soak-auto-ops.md) | **Auto Ops Pack**（日检/通知/调度/Drill） |
| [native-soak-daily-checklist.md](./native-soak-daily-checklist.md) | 每日运营检查 |
| [native-soak-restart-drill.md](./native-soak-restart-drill.md) | Day3 / Day7 / Day12 Restart Drill |
| [native-soak-metrics.md](./native-soak-metrics.md) | Soak 指标定义与累计表 |
| [native-soak-incident-log.md](./native-soak-incident-log.md) | 异常事件记录 |
| [ov03c-native-soak-readiness.md](./ov03c-native-soak-readiness.md) | Day0 门禁与证据 |
| [native-shadow-testnet-live-runbook.md](./native-shadow-testnet-live-runbook.md) | 升档手册（Day14 前勿执行 Promotion） |

---

## 4. 运行边界（不可变更）

```text
config_dir = config/soak_testnet
data_dir   = data/soak_testnet
backend    = native
adapter    = BinanceExchange (testnet futures)
flags      = recovery_v0 + risk_guard_v0 + oms_lifecycle_v0 + native_alpha_projection_v0
```

交易入口：

```powershell
# 每次进程新建后先 Recovery（Mandatory）
sig-forge admin native-recovery --config-dir config/soak_testnet --data-dir data/soak_testnet --all-symbols --json

# 交易（脚本需能读到 .env 中的 LLM_API_KEY；必要时先 bootstrap_env）
python scripts/native_soak_trade.py BTC/USDT --confirm
```

---

## 5. Day14 出口（禁止提前）

Day14 到达后输出：

1. **Native Testnet Soak Report**（指标 + Drill 结果 + Incident 汇总）
2. **Operational Review：GO / NO-GO**
3. 仅当 GO 时，再按 Runbook 评估是否进入 **Small Capital Live**

Day14 前禁止任何 Promotion 动作。
