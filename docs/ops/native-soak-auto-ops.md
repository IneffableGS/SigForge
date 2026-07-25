# Native Soak Auto Ops Pack

**Status:** ENABLED (ops automation)  
**Code Freeze:** unchanged — no trading core modifications  
**Pack root:** `notification/` · `tools/ops/` · `scripts/ops/` · `docs/ops/`

将 14d Soak 从人工巡检升级为自动运营观察：每日自动 Recovery、指标采集、日报、飞书/邮件通知；仅异常时人工介入。

---

## 1. 组件

| 路径 | 职责 |
|------|------|
| `notification/` | 独立通知（飞书 Webhook + SMTP），不依赖 Pipeline/OMS |
| `tools/ops/` | Metrics / Incident / Health / Report 渲染（只读 DB + recovery JSON） |
| `scripts/ops/daily_check.py` | 每日：native-recovery → metrics → verdict → 日报 → 通知 |
| `scripts/ops/restart_drill.py` | Day3/7/12：recovery + confirm trade → Drill Report → 通知 |
| `scripts/ops/day14_report.py` | Day14 Operational Review 报告生成器 |
| `scripts/ops/register_windows_tasks.ps1` | 注册 Windows 计划任务（推荐） |
| `scripts/ops/run_scheduler.py` | 可选 APScheduler 常驻（需 `pip install apscheduler`） |

---

## 2. 环境变量（`.env`）

```text
# Feishu application bot（优先）
FEISHU_APP_ID=
FEISHU_APP_SECRET=
FEISHU_CHAT_ID=
# FEISHU_RECEIVE_ID=          # 可选；默认用 FEISHU_CHAT_ID
# FEISHU_RECEIVE_ID_TYPE=chat_id

# 可选：Webhook 回退（仅当 application bot 未配置时）
SOAK_FEISHU_WEBHOOK=
LARK_WEBHOOK_URL=
FEISHU_WEBHOOK_URL=

# SMTP（可选）
SOAK_SMTP_HOST=smtp.qq.com
SOAK_SMTP_PORT=465
SOAK_SMTP_SSL=true
SOAK_SMTP_USER=
SOAK_SMTP_PASSWORD=
SOAK_SMTP_FROM=
SOAK_SMTP_TO=

# PASS 日报是否推送（默认 true）
SOAK_NOTIFY_ON_PASS=true
```

通知优先级：**Feishu application bot** → Webhook 回退 → SMTP。

---

## 3. 手动试跑

```powershell
# 加载 .env 后日检（含 recovery + 日报）
python scripts/ops/daily_check.py

# 不推送通知
python scripts/ops/daily_check.py --no-notify

# Restart Drill（会真实下 testnet 单；演练日再用）
python scripts/ops/restart_drill.py --no-notify

# Day14 草稿报告
python scripts/ops/day14_report.py --force
```

产物：

- `data/soak_testnet/ops/daily/daily-report-YYYY-MM-DD.{json,md}`
- `data/soak_testnet/ops/metrics/metrics.jsonl`
- `data/soak_testnet/ops/drills/restart-drill-*.json`
- Incident 自动追加：`docs/ops/native-soak-incident-log.md`

---

## 4. 注册自动调度（Windows）

```powershell
powershell -ExecutionPolicy Bypass -File scripts/ops/register_windows_tasks.ps1
Get-ScheduledTask -TaskName 'SigForge-NativeSoak*'
```

| Task | 时间（本地） | 动作 |
|------|--------------|------|
| `SigForge-NativeSoak-Daily` | 每天 **09:30** | `run_daily.ps1` → daily_check |
| `SigForge-NativeSoak-DailyWatchdog` | 每天 **10:15** | 若当日 `daily-report` 缺失则补跑并推送 |
| `SigForge-NativeSoak-Drill-Day3` | 2026-07-25 **09:45** | restart_drill |
| `SigForge-NativeSoak-Drill-Day7` | 2026-07-29 **09:45** | restart_drill |
| `SigForge-NativeSoak-Drill-Day12` | 2026-08-03 **09:45** | restart_drill |

机器时区请设为 **China Standard Time**，与 Soak Day0 本地时钟一致。

任务已加固：`WakeToRun`、休眠后 `StartWhenAvailable` 补跑、失败重试 3×/5min、`Hidden`/`NonInteractive`。  
**Soak 期间请保持 AC 供电并关闭睡眠 / Modern Standby**——笔记本 Connected Standby 是日报漏推的最常见根因。

---

## 5. Daily Verdict

| Verdict | 含义 |
|---------|------|
| PASS | Recovery PASS + position match + health OK |
| WARNING | 健康告警等（**不含** soak/testnet 对 live thin limit 的超标） |
| INCIDENT | 已写 Incident Log |
| BLOCKED | Recovery BLOCKED / mismatch |

### Capital / exposure（重要）

- yaml `capital_thin_limits.max_total_exposure_usdt`（如 200）面向 **Small Capital LIVE**；RiskGuard **仅在 `mode == LIVE` 时强制**。
- Soak/testnet 敞口超过该值属 **测试阶段正常现象**（例如 Mini Soak 加仓）。
- Auto Ops：记为 `capital_status=INFO` + `capital_note`，**不** WARNING、**不**自动建 Incident。
- **禁止**为消除该 INFO 而改 RiskGuard 或在 Freeze 内抬高交易侧限制。

### Soak Dashboard（只读）

```powershell
python scripts/ops/generate_dashboard.py
```

产物：`data/soak_testnet/ops/dashboard.{json,md,html}`（日检也会自动刷新）。不连接交易流程。

### Health Score（0–100）

日检自动计算并写入 `data/soak_testnet/ops/health-score.json`。

从 **100** 起扣分：

| 条件 | 扣分 |
|------|------|
| Recovery FAIL | -40 |
| Position mismatch | -30 |
| Emergency | -30 |
| Runtime ERROR | -20 |
| Incident（本轮） | 每个 -2（最多 -10） |
| Restart Drill FAIL | -20 |

- Status：`GREEN` (≥90) / `YELLOW` (70–89) / `RED` (<70)
- Human Action：`NO` / `CHECK` / `ACTION REQUIRED`（推送直接给出，无需自行判断）

飞书使用 **Interactive Card**（应用机器人）：

- 标题：`Native Testnet Soak Daily Report`（加粗 Header）
- 副标题：`Soak Day X / 14` + Code Freeze 区间
- 八段固定结构：总体状态 → Recovery → 仓位成交 → 运行统计 → 资金 → 下一阶段 → 建议 → 报告路径
- 两列 Key-Value + 中文说明；无 Emoji
- 颜色：PASS/GREEN/NO/CLEAR 绿；WARNING/CHECK 橙；ERROR/YES 红；INFO 蓝
- 仅改展示层（`tools/ops/report_render.py`），不改交易 / Scheduler / Metrics / Recovery 逻辑

### Day14 聚合

```powershell
python scripts/ops/day14_report.py --force   # 草稿
```

只统计：uptime / recovery pass rate / position match rate / fill success rate / incident count / restart drill results → `ops/day14-aggregate.json`。

通知标题示例：

- `Native Soak Day2 · GREEN`
- `[Native Soak 事件] Day2 · RED · BLOCKED`

---

## 6. 禁止事项（仍然有效）

- 不修改 Recovery / OMS / RiskGuard / Pipeline / Promotion / Adapter
- Day14 前禁止：自动策略交易 / Alpha 优化 / 新功能 / 架构调整 / Promotion / Live
- Drill FAIL → 记 Incident + 运营处置，**不**为通过而改交易架构
- 目标：证明 Native Trading Infrastructure 可稳定运行 14 天（观察能力增强，不是交易功能增强）

---

## 7. Day14

```powershell
python scripts/ops/day14_report.py
```

输出 GO / CONDITIONAL GO / NO-GO 与证据路径；解除 Freeze / 是否 Live 仍须人工 Operational Review。
