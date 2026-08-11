# Native Soak — Daily Ops Checklist

**Soak Cycle #2 Day0:** 2026-08-08 17:02 UTC（WP-08F F-5 demo soak；Cycle #1 2026-07-22 记录保留为历史）
**Day14 target:** 2026-08-22 17:02 UTC
**Config / Data:** `config/soak_demo` · `data/soak_testnet_v2`

每日至少执行一次。结果填入下方「日检记录」或同等表格（飞书/表格均可）。

---

## A. Mandatory（每次检查）

| # | 检查项 | 命令 / 方法 | PASS 标准 | 结果 |
|---|--------|-------------|-----------|------|
| 1 | **Recovery PASS** | `sig-forge admin native-recovery --config-dir config/soak_demo --data-dir data/soak_testnet_v2 --all-symbols --json` | exit `0`；`verdict=PASS`；`opens_blocked=false`；`recovery_state=synced` | ☐ |
| 2 | **Position Match** | 读 recovery report `symbols[]` | 每个 symbol `matched=true`；无 `mismatch` | ☐ |
| 3 | **Trade Count** | `oms_orders` 行数（`data/soak_testnet_v2/sigforge.db`） | 较昨日不异常回退；记录累计 | ☐ |
| 4 | **Fill Count** | `execution_fills` 行数 | 与成功成交一致；记录累计 | ☐ |
| 5 | **live_alpha Count** | `evaluation_entries WHERE kind='live_alpha'` | 仅 valid Native sample；记录累计 | ☐ |
| 6 | **Runtime Health** | soak 进程 / 代理 / API 可达性 | Binance Demo 可查仓位；无持续超时风暴 | ☐ |
| 7 | **Emergency Status** | Context / audit / kill_switch | Emergency **CLEAR**；无未解释 HALTED | ☐ |
| 8 | **Capital Limit Status** | thin limits / equity | 未突破 `capital_thin_limits`；无 bypass | ☐ |
| 9 | **Provenance Layering (P0-F)** | `scripts/p0_demo_e2e.py --require-provenance`（决策链证据） | soak force-open 样本**只**证明 Execution Kernel；决策链证据必须 `decision_source=decision_chain` 且 `force_open=false`；force-open 样本不得计为 alpha/决策证据 | ☐ |

> P0-F 分层：`wp08f-f5-force-open` soak 样本只证明执行稳定性；真实决策链证据来自 `p0_demo_e2e`（dry-run、`--require-provenance`），两者严格分离。

### Recovery 命令（复制用）

```powershell
sig-forge admin native-recovery `
  --config-dir config/soak_demo `
  --data-dir data/soak_testnet_v2 `
  --all-symbols `
  --json
```

报告路径：`data/soak_testnet_v2/ops/recovery-report-*.json`

### 只读计数（可选）

```powershell
python -c "import sqlite3; c=sqlite3.connect('data/soak_testnet_v2/sigforge.db'); print('oms', c.execute('select count(*) from oms_orders').fetchone()[0]); print('fills', c.execute('select count(*) from execution_fills').fetchone()[0]); e=sqlite3.connect('data/soak_testnet_v2/sigforge_evaluation.db'); print('live_alpha', e.execute(\"select count(*) from evaluation_entries where kind='live_alpha'\").fetchone()[0])"
```

---

## B. Restart 相关（仅当日有重启时）

| # | 检查项 | PASS 标准 | 结果 |
|---|--------|-----------|------|
| R1 | **Restart PASS** | 重启后未 recovery 时 `opens_blocked=true` / `init_required`（Fail-Closed 仍在） | ☐ |
| R2 | Recovery 后可交易 | `native-recovery` PASS 后再 `--confirm`；无 RiskGuard bypass | ☐ |
| R3 | 链路恢复 | trade → fill → live_alpha 至少 1 笔成功（若当日计划交易） | ☐ |

计划内 Restart Drill 见 [native-soak-restart-drill.md](./native-soak-restart-drill.md)。

---

## C. 日检记录模板

| 日期 | Soak Day# | Recovery | Position Match | oms_orders | fills | live_alpha | Runtime | Emergency | Capital | Restart? | 备注 / Incident ID |
|------|-----------|----------|----------------|------------|-------|------------|---------|-----------|---------|----------|-------------------|
| 2026-07-22 | 0 | PASS | PASS | 3 | 3 | 3 | OK | CLEAR | OK | Mini Soak | Day0 baseline |
| 2026-07-23 | 1 | PASS | PASS | 3 | 3 | 3 | OK | CLEAR | WARNING | Auto daily_check | Capital exposure≈613 > thin 200; INC-20260723-01 |
| 2026-07-24 | 2 | | | | | | | | | | |
| 2026-07-25 | 3 | | | | | | | | | Drill | |
| 2026-07-26 | 4 | | | | | | | | | | |
| 2026-07-27 | 5 | | | | | | | | | | |
| 2026-07-28 | 6 | | | | | | | | | | |
| 2026-07-29 | 7 | | | | | | | | | Drill | |
| 2026-07-30 | 8 | | | | | | | | | | |
| 2026-07-31 | 9 | | | | | | | | | | |
| 2026-08-01 | 10 | | | | | | | | | | |
| 2026-08-02 | 11 | | | | | | | | | | |
| 2026-08-03 | 12 | | | | | | | | | Drill | |
| 2026-08-04 | 13 | | | | | | | | | | |
| 2026-08-05 | 14 | | | | | | | | | Day14 Review | |

## C2. Soak Cycle #2 日检记录（Day0 = 2026-08-08，WP-08F F-5）

| 日期 | Soak Day# | Recovery | Position Match | oms_orders | fills | live_alpha | Runtime | Emergency | Capital | Restart? | 备注 / Incident ID |
|------|-----------|----------|----------------|------------|-------|------------|---------|-----------|---------|----------|-------------------|
| 2026-08-08 | 0 | PASS | PASS | 42 | 42 | 21 | OK | CLEAR | OK | Cycle #2 Day0 | Day0 baseline（8000 soak_testnet_v2） |
| 2026-08-09 | 1 | | | | | | | | | | |
| 2026-08-10 | 2 | | | | | | | | | | 当前日期 |
| 2026-08-11 | 3 | | | | | | | | | Drill RD-1 | |
| 2026-08-12 | 4 | | | | | | | | | | |
| 2026-08-13 | 5 | | | | | | | | | | |
| 2026-08-14 | 6 | | | | | | | | | | |
| 2026-08-15 | 7 | | | | | | | | | Drill RD-2 | |
| 2026-08-16 | 8 | | | | | | | | | | |
| 2026-08-17 | 9 | | | | | | | | | | |
| 2026-08-18 | 10 | | | | | | | | | | |
| 2026-08-19 | 11 | | | | | | | | | | |
| 2026-08-20 | 12 | | | | | | | | | Drill RD-3 | |
| 2026-08-21 | 13 | | | | | | | | | | |
| 2026-08-22 | 14 | | | | | | | | | Day14 Review | |

> 历史 Cycle #1（Day0 2026-07-22）记录保留在上方 C 表，不改写。

---

## D. FAIL 处理（不改架构）

| 症状 | 动作 |
|------|------|
| Recovery `BLOCKED` / mismatch | **禁止**改 OMS；核对 venue futures `positionAmt`；人工平掉孤儿仓后重跑 recovery；记 Incident |
| Recovery `ERROR` / venue fetch fail | 保持 `opens_blocked`；查网络/API；修通后再 recovery；记 Incident |
| Emergency Active | 只允许 CLOSE/REDUCE/RECOVERY；禁 OPEN/ADD/REVERSE/PROMOTION |
| live-preflight LLM key | 检查 `.env` 的 `LLM_API_KEY` 与进程是否 `bootstrap_env` |
| 交易失败但非 Critical | 记 Incident；不降门禁、不关 `recovery_v0` |

异常一律写入 [native-soak-incident-log.md](./native-soak-incident-log.md)。
