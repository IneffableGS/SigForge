# P0 每日检查清单 — 从现在到 gate_ready

**目标路径：** 稳定单实例 FT + cron → 持续 soak → `gate_ready: true` → 再评估主网小额灰度。

**一键日检（推荐）：**

```powershell
powershell -ExecutionPolicy Bypass -File scripts/daily_gate_check.ps1
```

**快照存档：** `data/ops/daily-check-YYYY-MM-DD.json`

---

## 阶段 A — 基础设施（每天，约 3 分钟）

| # | 检查项 | 命令 / 脚本 | 通过标准 |
|---|--------|-------------|----------|
| A1 | FT **仅 1 个**实例 | `freqtrade_ensure_single.ps1` 或 `daily_gate_check` | 仅 1 个 `freqtrade_testnet_trade.py`；无独立 `freqtrade.exe` 重复栈 |
| A2 | Heartbeat 新鲜 | 读 `data/freqtrade_heartbeat.json` | age **< 120s**；`source=SigForgeSignalStrategy`；`pid` 与 FT 进程一致 |
| A3 | Serve 健康 | `curl http://127.0.0.1:8000/health` | `status: ok` |
| A4 | Bridge 路径正确 | `sf admin freqtrade-health` | `bridge_path=data\sigforge_signals.db`；**不存在**活跃误路径 `data/data/...` |
| A5 | Cron FillIngest | 任务计划 `SigForge-FillIngest` | Ready；上次结果 0；每 10 分钟 |
| A6 | Testnet API | `python scripts/validate_testnet.py` | exit 0（每周或变更 key 后必跑） |

**失败处理：**

- 多 FT → `powershell -File scripts/freqtrade_ensure_single.ps1 -Fix`
- Heartbeat 过期 → 重启 FT（`testnet_stack_start.ps1` 或手动 `freqtrade_testnet_trade.py trade ...`）
- 误路径库 → `powershell -File scripts/cleanup_wrong_signal_db_path.ps1`
- Cron 缺失 → `powershell -File scripts/register_fill_ingest_task.ps1`

---

## 阶段 B — Alpha 进度（每天，约 2 分钟）

| # | 检查项 | 命令 | 通过标准 |
|---|--------|------|----------|
| B1 | Fill 回灌 | `sf admin fill-ingest --json` | 无报错；有新 fill 时 `ingested > 0` |
| B2 | 样本量 | `alpha-report --json` → `sample_progress.live_count` | 较昨日 **不下降**（勿清 ledger） |
| B3 | Soak 跨度 | `soak_days` / `soak_days_target` | 随末笔样本推进；目标 **14 天** |
| B4 | Gate | `gate_ready` | `false` 正常直至 **50 笔 + soak_ready** |
| B5 | Bridge 积压 | `freqtrade-health` → `pending_count` | **0** 或 <120s 内被消费 |
| B6 | Native fallback | audit / `daily_gate_check` | 无未解释 `should_fallback=true` 持续挡开仓 |

**记录一行（ spreadsheet / 飞书）：**

| 日期 | live_count | soak_days | gate_ready | ingested | pending | ft_pid | heartbeat_ok | 备注 |

---

## 阶段 C — 产生样本（按需，非每天必做）

| # | 动作 | 何时 | 命令 |
|---|------|------|------|
| C1 | 手动 trade | L4 出 intent 且 layer_health 通过 | demo 环境：`python scripts/native_soak_trade.py ETH/USDT --confirm`（classic testnet 已退役） |
| C2 | Watch 扫描 | serve 已开、`alerts.run_on_serve` | 自动；或 `sf watch --once` |
| C3 | 清 stale cache | L1 质量分 <80 且 cache stale | 删 `data/sigforge_market_cache.db` 后 **只跑 1 次** trade |

> 弱信号 `hold` 是设计行为，不是故障。样本靠 **持续运行 + 偶发强信号**，勿为凑数降阈值。

---

## 阶段 D — 每周抽检（`weekly_sanity_check.ps1`）

| # | 检查项 | 通过标准 |
|---|--------|----------|
| D1 | `execution-gap` | p50 **< 15 bps**（可品种微调） |
| D2 | `excess_alpha_bps` | 滚动 30 天 > 0 或有改进计划 |
| D3 | `decay` | 未触发 halt（默认 -0.05） |
| D4 | `freqtrade-backtest` | 方向与 alpha-report 一致 |
| D5 | `forecast-walkforward BTC/USDT` | hit_rate 可接受 |

---

## 阶段 E — gate_ready 后（Go/No-Go → 主网灰度）

**全部满足 §4.1–4.2（见 [live-alpha-runbook.md](live-alpha-runbook.md)）后再做：**

| # | 步骤 | 说明 |
|---|------|------|
| E1 | Go 决策会 | `gate_ready=true` + execution-gap + excess_alpha |
| E2 | Live 配置 | 独立主网 API Key + IP 白名单；`live_capital_max_usdt` 硬顶 |
| E3 | 灰度规模 | 100–500 USDT 级；仍 `execution.backend=freqtrade` |
| E4 | 监控 | 每日 `daily_gate_check` + 飞书 `alpha-report --push-feishu` |
| E5 | Fallback 策略 | 保持 `native_fallback.allow_open=false` 直至 live soak 稳定 |

**No-Go：** `gate_ready=false`、gap 不可解释、或 excess_alpha 持续为负 — 延长 testnet，暂停新功能开发。

---

## 里程碑预期

| 里程碑 | 条件 | 典型耗时 |
|--------|------|----------|
| M1 链路稳定 | A1–A6 连续 3 天全绿 | 已达成（P0 修复已 push） |
| M2 样本积累 | `live_count ≥ 10` | 取决于信号频率 |
| M3 Soak 达标 | `soak_days ≥ 14` | 首笔 live_alpha 起 ≥14 天 |
| M4 Gate | `gate_ready: true` | **50 笔 + M3** |
| M5 主网灰度 | §E 完成 | Gate 通过后 |

---

## 相关脚本

| 脚本 | 用途 |
|------|------|
| `daily_gate_check.ps1` | 日检汇总 + JSON 存档 |
| `testnet_stack_status.ps1` | 快速 gate 差距 |
| `freqtrade_ensure_single.ps1` | 单实例 FT |
| `cleanup_wrong_signal_db_path.ps1` | 清理误路径 bridge DB |
| `register_fill_ingest_task.ps1` | 注册 10 分钟 fill-ingest |
| `register_daily_alpha_task.ps1` | 注册每日 08:00 alpha 报告 |
