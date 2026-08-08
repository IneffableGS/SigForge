# P0 实盘闭环 — 最小运营 Runbook

> **⚠️ DEPRECATED for promotion（升档已弃用）.**
> Freqtrade 路径**不再**作为升档主路径。Native Shadow / Testnet / Small-Capital Live 升档请以
> [`docs/ops/native-shadow-testnet-live-runbook.md`](native-shadow-testnet-live-runbook.md) 为唯一手册。
> 本文仅保留为 Freqtrade testnet 参考（`ft_shadow_alpha`，不写升档 `live_alpha`、不过 ops_gate）。

**目标：** 在 testnet 上跑通「信号 → Freqtrade 成交 → fill 回灌 → alpha 报表 → 执行 gap → Go/No-Go」，**暂不做** Factor Lab 新功能扩展。

**前置文档：** [Freqtrade 集成](../freqtrade/setup.md) · [Factor 流水线（P1，可选）](factor-pipeline-cron.md) · [Crypto 路线图 §2 P0](../superpowers/specs/2026-06-25-crypto-only-roadmap.md)

---

## 0. 范围与分工

| 组件 | 职责 |
|------|------|
| SigForge | L1–L4 分析、SignalBridge 写 intent、fill-ingest、alpha-report |
| Freqtrade | testnet 撮合、写 fill_events |
| 云 VPS / 本机常驻 | `serve` + FT + cron |

**本 runbook 不包含：** 因子研究扩展、组合 factor_panel 回测验收、live 小资金上线（Go 通过后再做）。

---

## 1. 一次性环境就绪（第 1–2 天）

### 1.1 密钥与依赖

```powershell
copy .env.example .env
# 填入：BINANCE_API_KEY / BINANCE_API_SECRET（testnet）
# 可选：SIGFORGE_API_KEY、FEISHU_*（样本进度推送）
pip install -e ".[api,news,prediction]"
pip install freqtrade
```

### 1.2 配置 diff（相对当前默认 `config/sigforge.yaml`）

P0 testnet **必须改** 的项：

| 键 | 本地默认 | P0 testnet 目标 |
|----|----------|-----------------|
| `testnet` | `true` | `true`（保持） |
| `execution.backend` | `paper` | **`freqtrade`** |
| `execution.freqtrade.enabled` | `true` | `true` |
| `execution.freqtrade.config_path` | `sigforge_live.json` | **`freqtrade/user_data/config/sigforge_testnet.json`** |
| `execution.freqtrade.process` | `managed` | `external`（Docker/手动 FT 时）或 `managed` |
| `execution.native_fallback.allow_open` | `false` | **`false`（保持，仅减仓）** |
| `alpha.enabled` | `true` | `true` |
| `alpha.min_live_samples` | `50` | `50` |
| `alpha.soak_days_target` | `14` | `14` |
| `alerts.run_on_serve` | `true` | `true` |

**云上建议放宽**（避免 layer_health 阻断 analyze，见 `config/sigforge.cloud.yaml`）：

| 键 | 说明 |
|----|------|
| `layer_health.min_data_quality_score` | `60–70` |
| `layer_health.require_scenario_when_enabled` | `false` |
| `layer_health.require_memory_operational` | `false` |
| `forecast.kronos.enabled` / `timesfm.enabled` | `false` |

完整云上模板：[`config/sigforge.cloud.yaml`](../../config/sigforge.cloud.yaml)  
用法：备份 `config/sigforge.yaml` 后，将 cloud 文件中的段落合并进主配置，或上云机器直接用 cloud 版替换（需保留你本地的 `symbols` / `news_feeds` 等个性化段）。

### 1.3 Freqtrade testnet 配置

**API Key 必须来自 [Binance Demo Trading](https://demo.binance.com/en/my/settings/api-management)**
（classic testnet 已退役/fail-closed；Demo key 只对 demo-fapi.binance.com 有效）。

```powershell
python scripts/p0_validate_testnet.py --env demo   # 校验 Demo key（默认已是 demo）
```

1. 编辑 `freqtrade/user_data/config/sigforge_testnet.json` — 模板留空 key；运行 `scripts/p0_sync_ft_keys.py` 生成 **gitignored** 的 `sigforge_testnet.local.json`
2. 若 FT 报 DNS / 451 / 连主网：先跑 `powershell -File scripts/p0_fix_ft_network.ps1`
3. 确认 bridge 与 SigForge 一致：`data/sigforge_signals.db`

```powershell
sig-forge admin freqtrade-start --env demo   # freqtrade 非主执行路径；demo 用 native serve-trading
# testnet 使用 scripts/p0_ft_trade.py 包装（跳过 flaky leverageBracket API）
python scripts/p0_copy_leverage_tiers.py   # 首次或升级 freqtrade 后
python scripts/p0_ft_trade.py trade --userdir freqtrade/user_data --config ...
```

### 1.4 启动栈

**一键初始化（单机）：**

```powershell
pip install freqtrade
powershell -File scripts/p0_init.ps1      # 同步 .env → FT testnet、初始化 bridge
powershell -File scripts/p0_status.ps1    # 差距清单 + gate_ready
```

**本机常驻：**

```powershell
# 若报 10048 端口占用，说明 serve 已在跑，直接打开 http://127.0.0.1:8000/ui/
powershell -File scripts/p0_serve.ps1
# 或换端口：sig-forge serve --host 127.0.0.1 --port 8001
```

**Docker：**

```powershell
docker compose --profile freqtrade up -d --build
docker compose --profile freqtrade ps
```

验证：

```powershell
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/ui/
sig-forge admin freqtrade-health
```

---

## 2. 定时任务（cron / Task Scheduler）

P0 **最小** 只需两条链：**高频 fill-ingest** + **每日 alpha 看板**。Factor 流水线见 [factor-pipeline-cron.md](factor-pipeline-cron.md)（P0 阶段可关或改为每周）。

### 2.1 每 5–15 分钟 — fill-ingest

```powershell
powershell -File scripts/p0_cron_fill_ingest.ps1
```

```bash
# Linux cron — 每 10 分钟
*/10 * * * * cd /opt/SigForge && bash scripts/p0_cron_fill_ingest.sh >> /var/log/sigforge-fill-ingest.log 2>&1
```

**Windows 任务计划程序：** 触发器「每 10 分钟」，操作 `powershell -File D:\SigForge\scripts\p0_cron_fill_ingest.ps1`，起始于仓库根目录。

### 2.2 每日 — alpha-report + 样本进度

```powershell
powershell -File scripts/p0_daily_alpha.ps1
# 含 --push-feishu（需 .env 飞书配置）
```

```bash
0 8 * * * cd /opt/SigForge && bash scripts/p0_daily_alpha.sh >> /var/log/sigforge-alpha-daily.log 2>&1
```

### 2.3 每周 — 执行与预测抽检

```powershell
powershell -File scripts/p0_weekly_check.ps1
```

含：`execution-gap`、`freqtrade-health`、`forecast-walkforward BTC/USDT`（约 5–15 分钟）。

---

## 3. 日常检查（gate_ready 之前每天）

**完整清单：** [p0-daily-gate-checklist.md](p0-daily-gate-checklist.md)

```powershell
powershell -File scripts/p0_daily_check.ps1   # 推荐：汇总 + data/ops/daily-check-*.json
powershell -File scripts/p0_status.ps1      # 快速 gate 差距
```

无 cron 时手动：

```powershell
sig-forge admin fill-ingest
sig-forge admin alpha-report
```

查看统一 Go/No-Go 门禁（样本、soak、execution gap、excess alpha、decay/FT health）：

```powershell
sig-forge admin ops-gate
sig-forge admin ops-gate --json
```

`no_go` 会让 `scripts/p0_daily_check.ps1` 失败；早期 soak 如需有意开 testnet/live 新仓，可临时设置 `alpha.ops_gate.force_open: true`，但 verdict 仍保持 `no_go` 供飞书和 doctor 观察。

查看样本门槛：

```powershell
sig-forge admin alpha-report --json
# 关注 payload.sample_progress.gate_ready
```

远程（需 `SIGFORGE_API_KEY`）：

```powershell
curl -H "Authorization: Bearer $env:SIGFORGE_API_KEY" http://<host>:8000/alpha/report
curl -H "Authorization: Bearer $env:SIGFORGE_API_KEY" http://<host>:8000/alpha/execution-gap
```

---

## 4. 验收清单（Go/No-Go）

### 4.1 P0-1 Live Alpha 样本与运营

| # | 检查项 | 命令 / 字段 | 通过标准 |
|---|--------|-------------|----------|
| 1 | Alpha 模块开启 | `alpha.enabled: true` | 是 |
| 2 | FT 后端 | `execution.backend: freqtrade` | 是 |
| 3 | fill 回灌 | cron + `fill-ingest` | 无长期报错；ledger 有 `live_alpha` |
| 4 | 样本量 | `alpha-report --json` → `sample_progress.live_count` | **≥ 50** |
| 5 | soak | `sample_progress.soak_days` vs `soak_days_target` | **≥ 14** 且 `soak_ready: true` |
| 6 | 总门槛 | `sample_progress.gate_ready` | **`true`** |
| 7 | 超额收益 | `excess_alpha_bps`（相对 `benchmark`） | 滚动 30 天 **> 0**（或可归因改进计划） |
| 8 | 衰减 | `decay` vs `decay_halt_threshold` | 未触发 halt（默认 -0.05） |
| 9 | 执行损耗 | `admin execution-gap` | p50 **< 15 bps**（按品种可调） |

> **soak 说明：** `soak_days` = 首笔与末笔 `live_alpha` 的时间跨度（天），不是「部署日历天」。要达标需**持续**产生样本，勿长期停机。

### 4.2 P0-2 执行保真度

| # | 检查项 | 命令 | 通过标准 |
|---|--------|------|----------|
| 1 | Bridge 健康 | `admin freqtrade-health` | `ok=true`，`pending_count` 无长期堆积 |
| 2 | 积压 | bridge pending 年龄 | 连续 **14 天** 无积压 > `max_pending_age_sec`（120s） |
| 3 | Fallback | audit / 日志 | 无未解释 fallback；若有，`allow_open=false` 且无 unauthorized 开仓 |
| 4 | FT 回测对照 | `admin freqtrade-backtest` | Sharpe/回撤方向与 `alpha-report` **一致**（数值可偏差） |

### 4.3 运营基础设施（P1-5 最小子集）

| # | 检查项 | 通过标准 |
|---|--------|----------|
| 1 | 重启恢复 | `docker compose --profile freqtrade restart` 后服务自恢复 |
| 2 | 数据持久化 | `./data`、`./config` 挂载不丢 ledger |
| 3 | 告警 | 飞书收到每日样本卡片或 watch 告警 |
| 4 | 远程可读 | 本机可访问云机 `/alpha/report`、`/alpha/execution-gap` |

---

## 5. 记录模板（建议 spreadsheet / 飞书多维表格）

每日一行：

| 日期 | live_count | gate_ready | excess_alpha_bps | decay | gap_p50_bps | ft_health_ok | 备注 |
|------|------------|------------|------------------|-------|-------------|--------------|------|

每周附加：`freqtrade-backtest` 摘要、`forecast-walkforward BTC/USDT` hit_rate。

---

## 6. 故障排查

| 现象 | 可能原因 | 处理 |
|------|----------|------|
| `live_count` 长期为 0 | backend 仍为 paper；FT 未跑；无成交 | 改 `freqtrade`；确认 FT 进程；手动 `trade --confirm` 产生 intent |
| fill-ingest 无新条目 | bridge 路径不一致 | 对齐 `execution.freqtrade.signal_bridge` 与 FT 配置 |
| `execution-gap` 为空 | intent 无 expected_price | 检查 analyze/trade 是否写入 bridge metadata |
| `freqtrade-health` 失败 | bridge 不存在 / FT 未写心跳 | 检查 `./data/sigforge_signals.db` 权限与挂载 |
| FT `Could not load markets` / DNS | aiodns 或网络 | 网络/代理排障；Freqtrade 已非主执行路径（demo 用 native `serve-trading --env demo`） |
| FT 连 `api.binance.com` 主网 | ccxt 默认拉 spot/sapi | 模板已设 `fetchMarkets: [linear]`、`fetchCurrencies: false`；重跑 `p0_sync_ft_keys.py` |
| `layer_health` 阻断 | 云上资源不足 | 使用 `sigforge.cloud.yaml` 放宽项 |
| `gate_ready` 样本够但 soak 不够 | 样本时间跨度 < 14 天 | 继续跑 testnet，勿清空 ledger |

### Data Gate vs Ops Gate（正交）

两者互不替代，live 正常开仓需**同时**放行（另加 preflight 静态项）。

| 门禁 | 管什么 | 怎么看 |
|------|--------|--------|
| **Data Gate** | 本笔行情可信性（K 线/funding/OI、451、spot fallback 等 **bar integrity**） | analyze 报告 **`数据门禁:`** 行；`snapshot.metadata["data_gate"]` |
| **Ops Gate** | 运营样本门槛（live 样本量、soak 天数、execution gap、alpha 衰减等 **sample soak**） | `sig-forge admin ops-gate` / `alpha-report --json` → `gate_ready` |

**排查提示：** Ops Gate `go` 只说明历史样本与执行链路达标，不代表当前这笔 analyze 的数据源可信；反之 Data Gate `degrade`/`block` 不会改写 `live_count` 或 soak 统计。若「样本够了但开仓被拦」，先看 Data Gate 的 `reasons`；若「analyze 正常但 ops-gate no_go」，查样本/soak/gap 而非 L1 质量分。

---

## 7. Go / No-Go 决策

**Go（可考虑 live 小资金）：**

- §4.1 表 4–9 全部通过
- §4.2 表 1–4 通过
- 将 `live_capital_max_usdt` 设硬顶，**仍用独立 live API Key + IP 白名单**

**No-Go：**

- `gate_ready=false` 或 `excess_alpha_bps` 持续为负且无改进路径
- execution-gap p50 不可解释
- 延长 testnet，**暂停** Factor Lab 新功能；仅保留 §2 cron

---

## 8. 与 Factor Lab 的边界

| 阶段 | 做 | 不做 |
|------|-----|------|
| P0 soak | §2 cron、`alpha-report`、可选 `daily_factor_pipeline` 第 5–6 步 | 新因子族、IC 热力图 UI 迭代 |
| P0 通过后 | 恢复 [factor-pipeline-cron.md](factor-pipeline-cron.md) 全流水线 | — |
| 组合回测验收 | `factor portfolio-backtest` 作研究对照 | 替代 P0 live_alpha 门槛 |

---

## 9. 相关命令速查

```powershell
sig-forge admin fill-ingest
sig-forge admin alpha-report
sig-forge admin alpha-report --json
sig-forge admin alpha-report --push-feishu
sig-forge admin execution-gap
sig-forge admin execution-gap --json
sig-forge admin freqtrade-health
sig-forge admin freqtrade-backtest
sig-forge admin freqtrade-start --env demo   # freqtrade 非主执行路径；demo 用 native serve-trading
docker compose --profile freqtrade logs -f freqtrade
```

