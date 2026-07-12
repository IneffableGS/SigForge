# SigForge JSON Agent / Tool 实用化增强设计

**日期:** 2026-07-12  
**状态:** 已实现
**前置:** 内部 MCP Tool Registry + JSON Agent（`2026-07-11-mcp-agent-json-design.md`）；Rule 预取 + `tool_trace`；五线 ①–④ 已完成  
**用户确认:** 目标 C（工具 + 席位 + 可读）+ 表面 C（报告 + CLI）+ 工具组 D（管线摘要 + DataHub 封装）+ 席位打磨 B（中等）+ 落地路线方案 2

---

## 1. 背景与动机

一期已落地：内部 Tool Registry、四个只读 builtin、三个 JSON 席位并行进合议、rule 按需调工具并写 `tool_trace`。

相对「能跑」，实用化缺口是：

- 工具面窄：席位难对齐 L2 forecast / scenario / gate 与衍生品/链上封装
- 席位证据与缺数行为不统一
- `tool_trace` 存在但报告/CLI 可读性不足

目标：在 **不替换硬编码 Council、不做对外 MCP、不注册下单工具** 的前提下，补齐只读工具、打磨三席、让 `tool_trace` 在报告与 CLI 双可读。

**非目标：** 强制 LLM 席位上线、Debate/PM 权重算法重构、paper/ops 工具、对外 stdio MCP Server、AGPL 代码移植。

### 成功标准

1. `sig-forge tools list` 可见 ≥9 个只读工具（原 4 + 新 5）
2. 开启 `json_seats` 的 analyze 报告能看到每席工具摘要；`--show-tools` 可打印同等信息
3. funding / onchain 缺数时席位仍产出合法 `AnalystReport`，trace 标明失败或 empty；失败不当证据
4. 现有 JSON agent / tool / orchestrator 相关测试保持绿色

---

## 2. 架构

```mermaid
flowchart LR
  subgraph Tools["只读 ToolRegistry"]
    Old[现有 4 工具]
    Ctx[forecast / scenario / gate 摘要]
    DH[funding / onchain 封装]
  end

  subgraph Seats["JSON 席位 x3"]
    TF[trend_follower]
    FC[funding_carry]
    OC[onchain_flow]
  end

  subgraph Obs["可观测"]
    Trace[tool_trace 契约]
    Report[分析报告摘要段]
    CLI[tools list / agent seats]
  end

  Old --> Seats
  Ctx --> Seats
  DH --> Seats
  Seats --> Trace
  Trace --> Report
  Trace --> CLI
  Tools --> CLI
```

| 层 | 落法 |
|----|------|
| 工具 | 管线摘要从 `ToolContext` 已有对象读；DataHub 封装少写裸 topic |
| 席位 | 声明新 tools；统一缺数/失败证据模板；权重微调 |
| 溯源 | 统一 `tool_trace` 字段；报告短段 + CLI |
| 边界 | 无 LLM 强制上线、无 Debate 重构、无 paper/ops 工具、无对外 MCP |

---

## 3. 模块落点

| 组件 | 路径 |
|------|------|
| ToolContext / ToolDef | `src/sigforge/intelligence/tools/types.py` |
| 内置工具注册 | `.../tools/builtins.py` |
| Rule 预取 / 证据 / tool_trace | `layer4_decision/json_agents/rule_engine.py` |
| Agent JSON | `config/agents/*.json` |
| 报告汇总 / 渲染 | `layer4_decision/reports/builder.py`、`renderer.py`、`schema.py` |
| Analyze CLI | `cli/analysis.py`（`--show-tools`） |
| 新 CLI | `cli/tools.py`、`cli/agent.py`（子命令挂到 `main`；若 `agent` 冲突则改用 `council seats`） |
| 接线 | Orchestrator / factory 构造 `ToolContext` 时注入 `scenario`、`gate` |

---

## 4. 新增只读工具

| name | 数据来源 | 行为 |
|------|----------|------|
| `get_forecast_summary` | `ToolContext.forecast` | trend / confidence / horizon；无则 `{empty: true}` |
| `get_scenario_summary` | `ToolContext.scenario`（新增可选字段） | 关键情景字段摘要；无则 empty |
| `get_alpha_gate_summary` | `ToolContext.gate`（新增可选字段） | allowed / reason / edge；无则 empty |
| `datahub_get_funding` | hub / snapshot 衍生品字段 | 封装 funding / OI 等，少写裸 topic |
| `datahub_get_onchain` | hub 链上字段 | 封装 netflow / whale 等 |

约定：

- 全部 `AuthLevel.none`
- 入参以空 object 为主（符号等可从 ctx 推断）；Schema 校验失败 → `ToolResult(ok=False)`
- **不**触发完整 re-analyze / 全量 snapshot 重建
- 大 payload 截断；`tool_trace.summary` ≤ 80 字符

`ToolContext` 扩展可选字段：`scenario: Any | None`、`gate: Any | None`（命名实现时与现有 `AlphaGateResult` / scenario 类型对齐）。

Gate 时序：若 gate 在 council 之后才计算，席位运行时 `gate` 可为空 → 工具返回 empty（允许）；报告只展示席位实际调用过的 trace，不强制席位依赖 gate。

---

## 5. 席位打磨

| 席位 | 工具变化 | 评分 / 证据 |
|------|----------|-------------|
| `trend_follower` | + `get_forecast_summary`；可选 + `get_scenario_summary` | forecast 分量优先用工具摘要；权重微调 |
| `funding_carry` | + `datahub_get_funding`；可选 + `get_forecast_summary` | 缺 funding → evidence 注明 missing，分量 0 |
| `onchain_flow` | + `datahub_get_onchain`；保留 `get_research_summary` | 缺 onchain → 同上 |

`get_alpha_gate_summary`：**本期注册并纳入 `tools list`，三席默认不声明**（gate 常在 council 之后才有值）；供后续 LLM / 显式声明使用，避免空调用噪音。

统一规则：

- 工具失败 ≠ 证据；不得把错误串当看多/看空依据
- evidence 使用短模板：`ok` / `missing` / `error:…`
- 现有「缺 ohlcv 才调 snapshot、compute_indicators 总是调」行为保持

---

## 6. `tool_trace` 契约

每条记录：

```json
{
  "name": "get_forecast_summary",
  "ok": true,
  "latency_ms": 12,
  "error": null,
  "summary": "trend=up conf=0.72"
}
```

- `summary` 可选，人读，≤80 字符
- **禁止**完整 OHLCV / 大 JSON payload
- 写入 `AnalystReport.metadata.tool_trace`

报告：扩展 `AgentSummary`，增加可选字段 `tool_trace_summary: str = ""`（每席一行，由 builder 从该席 `metadata.tool_trace` 压缩）；renderer 在委员会/席位区块展示。  
Analyze：`--show-tools` 打印同等摘要；JSON 输出模式携带同一结构。

---

## 7. CLI

```text
sig-forge tools list
sig-forge agent seats
```

| 命令 | 行为 |
|------|------|
| `tools list` | 打印 Registry：name / auth_level / description |
| `agent seats` | 读 `council.json_seats` + agent JSON：id / enabled / engine / tools |

若 `agent` 命名与现有冲突，实现时可改为 `council seats`，语义不变。

两命令均为只读元数据，**不**跑 analyze。

---

## 8. 数据流

```
Analyze / Council
  → 构造 ToolContext（hub, snapshot, forecast, research, scenario?, gate?）
  → JsonAgentRunner → rule ensure_inputs 调声明工具
  → AnalystReport.metadata.tool_trace[]
  → Report builder 汇总 JSON 席位工具短摘要
  → Renderer + analyze --show-tools
```

`tools list` / `agent seats`：配置 + Registry 元数据 only。

---

## 9. 错误处理

| 情况 | 行为 |
|------|------|
| ctx 缺 forecast / scenario / gate | `ok=True, data={empty: true}`（对齐 `get_research_summary`） |
| hub 不可用 / topic 失败 | `ok=False, error=...`；分量 0 + evidence |
| Schema 失败 | 现有 Registry 行为 |
| 席位整体异常 | skip + 日志；硬编码 Council 继续 |
| CLI 缺 config / 坏 JSON | 非 0 退出 + 清晰错误 |

---

## 10. 测试计划

1. 新工具：有 ctx / empty / hub 失败
2. 三席：声明新 tools 后 `tool_trace` 含预期 `name` + `summary`
3. 缺数模板：无 funding 时 evidence 含 missing、不 crash
4. 报告 renderer：含 JSON 席位工具短段
5. CLI：`tools list` / `agent seats` 冒烟
6. 回归：`test_tool_builtins`、`test_json_agent_*`、orchestrator seats 相关

---

## 11. 实现分期

| 步 | 内容 |
|----|------|
| 1 | ToolContext 扩展 + 5 个新工具 + 单测 |
| 2 | 三席 JSON + rule 缺数/证据模板 + `tool_trace.summary` |
| 3 | 报告 builder/renderer + `--show-tools` |
| 4 | CLI `tools list` / `agent seats` + README/规格状态 |

---

## 12. 风险与边界

- 新工具改变席位分数分布 → 可用单席 `enabled: false` 做 A/B
- `tool_trace` 禁止大 payload，避免报告膨胀
- Gate 在 council 后计算时，席位侧 gate 摘要常为 empty——文档标明属已知允许差异
- 已知允许差异：席位运行时 `gate` 为空（council 之后才有值）；`get_alpha_gate_summary` 已注册并出现在 `tools list`，但三席默认不声明该工具
- 不与 L3 plugin 目录混用；零 Fincept AGPL 代码移植

---

## 13. 与五线关系

① 纸交易 UX、② OpsGate、③ L1 数据加深、④ Workflow 真值对照已完成。本规格为 **⑤**。
