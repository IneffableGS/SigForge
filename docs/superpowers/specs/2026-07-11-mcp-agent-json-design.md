# SigForge 内部 MCP Tool Registry + JSON Agent 设计

**日期:** 2026-07-11  
**状态:** 已实现（2026-07-11）  
**前置:** FinceptTerminal 对比结论；DataHub 已实现（`2026-07-11-datahub-design.md`）；CLI UX / L3 插件（`2026-07-11-cli-ux-agent-plugin-design.md`）  
**用户确认:** 方案 C（内部工具 + JSON Agent，不做对外 MCP Server）+ 共存 B（硬编码 Council 并行）+ 引擎 C（默认 rule，可选 llm）+ 落地路线方案 2

---

## 1. 背景与动机

FinceptTerminal 的可借鉴点包括：**带 Schema/鉴权的工具层**，以及 **JSON 描述的分析框架席位**（权重、`output_schema`、工具列表）。

SigForge 现状：

- L4 Council 分析师为硬编码类（`TechnicalAgent` 等），稳、快、已接入 Alpha 管线
- L3 已有 `CognitionPlugin` 配置化（研究层，非合议席位）
- **无** MCP / 统一 Tool Registry
- DataHub 已提供 topic 级读写，适合作为只读工具后端

目标：在 **不替换现有 L4 硬编码席位** 的前提下，增加：

1. 内部 MCP 形 **Tool Registry**（Schema + AuthLevel + dispatch）
2. **JSON Agent** 并行席位（2–3 个加密框架），经工具取数后产出 `AnalystReport` 并入合议
3. **双引擎**：默认 `rule`；可选 `llm`（无 key / 失败则 fallback）

**非目标：** 对外 stdio MCP Server、A2A swarm、替换删除现有分析师、一期注册下单工具、与 L3 插件目录混用。

### 成功标准

1. ≥3 个 JSON Agent 可经配置启停，产出合法 `AnalystReport`
2. 工具调用失败有结构化错误，不静默当证据
3. `engine: llm` 无 API key 时按 `llm.fallback`（默认 `rule`）或 `skip`
4. 现有 L4 测试保持绿色；analyze 合议可见新席位报告

---

## 2. 架构

```mermaid
flowchart TB
  subgraph Existing["现有 L4（不动）"]
    Tech[Technical / Flow / Macro / Sentiment]
    Deb[Debate + Risk + PM]
  end

  subgraph New["新增"]
    JSON[config/agents/*.json]
    Runner[JsonAgentRunner<br/>rule | llm]
    Tools[ToolRegistry]
    DH[DataHub]
  end

  JSON --> Runner
  Runner -->|tools| Tools
  Tools --> DH
  Tech -->|AnalystReport| Deb
  Runner -->|AnalystReport| Deb
```

| 概念 | 落法 |
|------|------|
| Tool | `ToolDef`：name、JSON Schema、`auth_level`、handler |
| AuthLevel | `none` / `authenticated`（预留）/ `explicit_confirm`（一期无下单工具） |
| Agent JSON | `config/agents/{id}.json` |
| Runner | rule 权重公式；llm 有限轮 tool-call → 强制 `AnalystReport` |
| 合议 | 硬编码 reports 之后 `extend` JSON 席位报告 |
| 对外 MCP | 不做；ToolDef 形状预留同构导出 |

---

## 3. 模块落点

| 组件 | 路径 |
|------|------|
| Tool 类型 / Registry | `src/sigforge/intelligence/tools/` |
| 内置工具 | `.../tools/builtins.py` |
| Agent loader | `src/sigforge/layer4_decision/json_agents/loader.py` |
| Runner | `.../json_agents/runner.py` |
| 接线 | `layer4_decision/orchestrator.py` + `core/config/settings.py` |
| 定义文件 | `config/agents/*.json` |
| 开关 | `config/sigforge.yaml` → `council.json_seats` / `json_agents_dir` |

---

## 4. 首期工具（只读）

| name | 作用 | Auth |
|------|------|------|
| `datahub_get_topic` | 按 topic 取/刷新 payload | none |
| `datahub_get_snapshot` | SnapshotQuery → 截断后的 snapshot 视图 | none |
| `compute_indicators` | OHLCV → MA/RSI 等 | none |
| `get_research_summary` | 注入的 Research 摘要 | none |

约定：

- 入参 Schema 校验失败 → `ToolResult(ok=False, error=...)`
- handler 异常包装为失败结果，不裸抛给调用方（llm 循环可感知）
- **不注册** `place_order` / trade

---

## 5. Agent JSON 形状

```json
{
  "id": "trend_follower",
  "name": "Trend Follower",
  "engine": "rule",
  "enabled": true,
  "tools": ["datahub_get_snapshot", "compute_indicators"],
  "required_data_kinds": ["ohlcv"],
  "scoring_weights": {
    "ma_trend": 0.5,
    "rsi": 0.3,
    "forecast_align": 0.2
  },
  "output_schema": "AnalystReport",
  "instructions": "Crypto trend framework: favor aligned MA20/MA50 and forecast.trend.",
  "llm": {
    "provider": "openai",
    "model": "gpt-4o-mini",
    "max_tool_rounds": 3,
    "fallback": "rule"
  }
}
```

首期三个定义：

1. `trend_follower.json` — `engine: rule`
2. `funding_carry.json` — `engine: rule`
3. `onchain_flow.json` — `engine: rule`（可开关为 `llm` 作 demo）

---

## 6. 配置与合议接线

```yaml
council:
  json_seats:
    - trend_follower
    - funding_carry
    - onchain_flow
  json_agents_dir: agents   # 相对 config/
```

`DecisionOrchestrator.analyze`：硬编码四席形成 `reports` 后：

```
for seat_id in settings.council.json_seats:
    report = await JsonAgentRunner.run(seat_id, ctx)
    # 失败默认 skip + 日志（不塞脏票）
    if report:
        reports.append(report)
# 随后 detect_regime / debate / risk / PM 不变
```

运行时上下文 `ctx`：`hub`、`snapshot`、`forecast`、`research`、`scenario`、`symbol`、`trace_id`。

与 L3：`CognitionPlugin` 仍只服务研究层；JSON Agent 不直接实例化 L3 插件，可通过 `get_research_summary` 读已有 Research。

---

## 7. 数据流

### 7.1 Rule

Load definition → 按 tools / required kinds 取数（优先 ctx.snapshot）→ `scoring_weights` 聚合 → `AnalystReport(metadata.engine="rule")`。

### 7.2 LLM

注入 instructions + 允许 tools → ≤ `max_tool_rounds` tool-call → 强制 JSON → 校验为 `AnalystReport`；失败则 `fallback`。

### 7.3 Tool

`call_tool` → Schema → AuthLevel（一期仅 none）→ handler → `ToolResult`；可选写入 `metadata.tool_trace`（仅摘要：name、ok、latency、截断 args）。

---

## 8. 错误处理

| 情况 | 行为 |
|------|------|
| 未知 seat / 坏 JSON 文件 | warn；该席 skip |
| 工具 Schema / handler 失败 | `ToolResult` 失败；rule 当缺证据 |
| LLM 无 key / 超时 / 坏输出 | `fallback: rule`（默认）或 `skip` |
| 席位整体异常 | skip + 日志；硬编码 Council 继续 |

---

## 9. 测试计划

1. ToolRegistry：成功、Schema 拒绝、未知工具
2. rule runner：固定 snapshot 下 `trend_follower` bias 可断言
3. llm runner：mock 客户端；无 key → fallback rule
4. Orchestrator：开启 `json_seats` 时 reports 含新 agent_id；关闭时与今日一致
5. 回归：现有 L4 / analyze 相关测试全绿

---

## 10. 实现分期

| 步 | 内容 |
|----|------|
| 1 | ToolDef + Registry + 4 个只读 builtin |
| 2 | loader + rule runner + 3 个 agent JSON |
| 3 | settings + Orchestrator `json_seats` 接线 |
| 4 | llm 引擎 + fallback（mock 测） |
| 5 | provenance/`engine`/`tool_trace` 摘要 + 文档 |

---

## 11. 风险与边界

- 新席位改变 Debate/PM 输入分布 → 可用单席 `enabled: false` 做 A/B
- `tool_trace` 禁止存完整大 payload
- 不与 L3 plugin manifest 共用目录
- AGPL Fincept 仅作模式参考，零代码移植

---

## 12. 审批记录

| 章节 | 用户确认 |
|------|----------|
| 主目标 C / 共存 B / 引擎 C / 路线方案 2 | 2026-07-11 |
| §1 架构 | 可以 |
| §2 工具 / JSON / 合议接线 | 可以 |
| §3 数据流 / 错误 / 测试 / 分期 | 可以 |
