# SigForge Live Alpha / 执行保真运营闭环设计（方案 2）

**日期:** 2026-07-11  
**状态:** 待用户审阅规格文件  
**前置:** P0 Live Alpha 主链路与 runbook 已落地；纸交易 UX（paper_alpha）已落地  
**用户确认:** 范围 B（自动 Go/No-Go）+ 报告与软拦截 B + 每日飞书摘要 B + 统一 `OpsGate` 模块方案 2

---

## 1. 背景与目标

Live 路径已可跑通：

`AlphaGate → SignalBridge → Freqtrade → fill-ingest → live_alpha / execution_gap → alpha-report`

运营缺口：

- `gate_ready` **只**看样本数 + soak，未纳入 gap / excess / decay
- 日检/周检偏人工；飞书多为样本进度，缺完整 Go/No-Go 摘要
- 不达标时仍可能对 live/testnet **新开仓**（无统一软拦截）

**目标：** 以统一 `OpsGate` 模块产出可测的 Go/No-Go；CLI/日检/飞书共用；live/testnet 新开仓默认软拦截（可 `force_open` 覆盖）。

**非目标：** Web 运营台 / `/alpha/ops-status` UI、paper↔live 对照、改 FT 策略代码、paper 模式开仓拦截。

### 成功标准

1. `sig-forge admin ops-gate` 输出五项检查 + `verdict: go|no_go`
2. 合成数据下：样本不足 / gap 超阈 → `no_go`；达标合成 → `go`
3. `verdict=no_go` 且 `force_open=false` 时，testnet/live **开仓**被拒；paper 与平仓不拦
4. 每日飞书摘要含 verdict 与关键数字（经 daily-alpha / 日检路径）
5. 现有 fill-ingest / alpha-report / sample_progress 回归仍绿

---

## 2. 架构

```mermaid
flowchart TB
  Ledger["EvaluationLedger\nlive_alpha / execution_gap"]
  Bridge["SignalBridge / FT health"]
  Decay["AlphaDecayMonitor"]
  Gate["OpsGate.evaluate()"]
  CLI["admin ops-gate\ndaily-alpha / 日检"]
  Feishu["飞书每日摘要"]
  Soft["软拦截\nlive/testnet 新开仓"]

  Ledger --> Gate
  Bridge --> Gate
  Decay --> Gate
  Gate --> CLI
  Gate --> Feishu
  Gate --> Soft
```

| 概念 | 落法 |
|------|------|
| `OpsGateResult` | 五项 checks + 总 `verdict` + `reason` |
| 配置 | `alpha.ops_gate.*` + 现有 `min_live_samples` / `soak_days_target` / decay |
| CLI | `admin ops-gate [--json] [--push]` |
| 软拦截 | live/testnet 开仓前查 verdict；`force_open` 可覆盖 |
| 飞书 | 每日摘要（无论绿红） |

---

## 3. 组件与配置

### 模块落点

| 组件 | 路径 | 职责 |
|------|------|------|
| `evaluate_ops_gate` / `OpsGateResult` | `layer7_evolution/alpha/ops_gate.py` | 判定单源 |
| 设置 | `AlphaSettings.ops_gate`（`OpsGateSettings`） | 阈值与软拦截 |
| CLI | `cli/admin.py` | `ops-gate` 子命令 |
| 日检 / daily | `scripts/p0_daily_check.ps1`、`daily-alpha` | 复用同一结果 + 飞书 |
| 软拦截 | `AlphaGate` 和/或 Pipeline / TradeService | 开仓门闩 |
| Doctor | `admin doctor` 可选摘要 | 运维一眼可见 |

复用：`sample_progress`、`build_execution_gap_report`、ledger excess、`AlphaDecayMonitor`、`freqtrade-health`。

### 配置

```yaml
alpha:
  min_live_samples: 50
  soak_days_target: 14
  decay_halt_threshold: -0.05
  ops_gate:
    enabled: true
    gap_p50_max_bps: 15
    excess_min_bps: 0
    excess_window_days: 30
    soft_block_modes: [testnet, live]
    force_open: false
    require_ft_health: true
    result_cache_sec: 60
```

默认阈值对齐 `docs/ops/p0-live-alpha-runbook.md`。

### 五项检查

| 键 | Go 条件（默认） |
|----|----------------|
| `samples` | `live_count ≥ min_live_samples` |
| `soak` | `soak_days ≥ soak_days_target` |
| `gap_p50` | p50 `< gap_p50_max_bps`；无样本 → `inconclusive` |
| `excess` | 滚动窗口 `excess_alpha_bps` 均值 `> excess_min_bps`；无数据 → `inconclusive` |
| `decay` | 未触发 halt；无监控 → `inconclusive` |

`verdict=go` **仅当**所有启用硬项均为 `pass`（`inconclusive`/`fail` → `no_go`）。  
`force_open` **只**影响拦截，不改写 `verdict`。  
若 `require_ft_health`：FT/bridge 不健康 → 额外 fail（可并入 checks 或独立 `ft_health` 键；实现时选一种并在结果中暴露）。

### 软拦截

- **拦：** `ops_gate.enabled` 且 mode ∈ `soft_block_modes` 且 intent 为开仓类（open / increase 等）且 `verdict=no_go` 且 `!force_open`
- **不拦：** paper；平仓/减仓/force_reduce；`enabled=false`
- **覆盖：** `force_open: true`（配置）；可选 CLI 一次性 flag（若易接）
- **可观测：** 拒绝原因含失败项；可选 ledger/audit `ops_gate_block`

### 飞书

每日摘要：`verdict` + 五项状态 + live_count / soak / gap_p50 / excess 数字。  
挂在现有 `daily-alpha` 或日检推送路径；失败不掩盖 CLI exit code。

---

## 4. 数据流与错误

### 判定

```
inputs → evaluate_ops_gate → OpsGateResult
  → ops-gate CLI / daily-alpha / 日检 JSON → 飞书
```

### 软拦截

```
开仓请求 (testnet|live)
  → 缓存内 evaluate（result_cache_sec）
  → block 或放行 → 现有 AlphaGate / Pipeline
```

### 错误

| 情况 | 行为 |
|------|------|
| 空 ledger | `no_go` |
| 无 gap 样本 | gap `inconclusive` → `no_go` |
| FT health 不可用且要求 | fail → `no_go` |
| 飞书失败 | 日志警告；CLI 退出码仍反映 verdict |
| `enabled=false` | 不软拦截；CLI 可报 `disabled` |

---

## 5. 测试计划

1. 样本不足 → `no_go`；达标合成 → `go`
2. gap p50 超阈 → `no_go`
3. soft_block：testnet 开仓拒；`force_open` 放行；paper 不拦
4. 平仓不拦
5. fill-ingest / alpha-report / sample_progress 回归

---

## 6. 实现分期

| 步 | 内容 |
|----|------|
| 1 | `OpsGateSettings` + `ops_gate.py` + 单元测试 |
| 2 | `admin ops-gate` + daily-alpha/日检 + 飞书摘要 |
| 3 | 软拦截 + force_open |
| 4 | doctor 摘要 + runbook 交叉引用；规格标已实现 |

---

## 7. 风险

- 样本少时长期 `no_go` 会拦 testnet 开仓 → soak 早期需 `force_open` 或暂关 `enabled`（文档写明）
- excess / decay 统计口径需与 report 一致，避免「报表绿、门禁红」
- 日检 PS1 与 Python 双入口必须以同一模块为准，防漂移

---

## 8. 五线位置

本规格为五线之 **②**。① 纸交易 UX 已完成。其后：③ L1 Crypto 数据加深、④ Workflow 真值对照、⑤ JSON Agent/Tool 增强。

---

## 9. 审批记录

| 项 | 确认 |
|----|------|
| 范围 B + 软拦截 B + 每日飞书 B | 用户 |
| 方案 2 OpsGate 模块 | 用户 |
| §1 架构 | 可以 |
| §2 组件 / 配置 / 挂点 | 可以 |
| §3 数据流 / 错误 / 测试 / 分期 | 可以 |
