# Rule 引擎工具预取 + tool_trace（MCP JSON Agent 补丁）

**日期:** 2026-07-11  
**状态:** 待用户审阅  
**前置:** `2026-07-11-mcp-agent-json-design.md`（已实现）；终审 Important：rule 路径 `del tools` 未调用 JSON `tools`  
**用户确认:** 行为 B（缺什么才调取数工具；`compute_indicators` 总是调）+ 落地方案 1（预取层）

---

## 1. 目标

让 rule 引擎遵守 Agent JSON 的 `tools` / `required_data_kinds`，并在 `AnalystReport.metadata.tool_trace` 留下摘要，补齐内部 MCP 语义。

**非目标:** 改 LLM 引擎、新增 builtin、对外 MCP、替换硬编码 L4。

---

## 2. 行为

`rule_engine.run` 改为 **async**。开头 `ensure_inputs(definition, ctx, tools)`：

| 条件 | 动作 |
|------|------|
| 工作 snapshot 缺 ohlcv，且 `datahub_get_snapshot` ∈ tools | `await tools.call(...)`，用返回更新工作 snapshot |
| `compute_indicators` ∈ tools | **总是** call（传入工作 ohlcv）；评分用返回指标 |
| funding / onchain 等字段缺失，且声明了可用取数工具 | call；否则跳过该分量 |
| 工具失败 | trace 记 `ok=False`；该分量按缺数据处理，不 crash |

每次调用追加：

```json
{"name": "compute_indicators", "ok": true, "latency_ms": 1.2}
```

或失败时带 `error`（截断字符串）。**禁止**把完整 payload 写入 trace。

`AnalystReport.metadata` 含：`engine: "rule"`、`tool_trace: [...]`。

评分逻辑保持现有加权与 `_score_to_bias`；仅数据来源改为「工具结果优先」。

---

## 3. 接线

- `JsonAgentRunner`：`await run_rule_engine(...)`
- `llm` fallback 到 rule 时同样带 `tool_trace`
- 不改 Orchestrator 其它逻辑

---

## 4. 测试

1. 有 ohlcv 的 snapshot：`compute_indicators` 出现在 `tool_trace` 且 `ok`；**无** `datahub_get_snapshot`
2. 空 ohlcv + FakeHub：出现 `datahub_get_snapshot` 且后续能评分或中性可解释
3. 工具失败：报告仍返回；trace 含失败条目
4. 现有 `test_json_agent_rule` / orchestrator / tool 测试全绿

---

## 5. 成功标准

与用户确认的设计一致：缺则取、指标总调、trace 摘要、测试绿。

---

## 6. 审批

| 项 | 确认 |
|----|------|
| 行为 B + 方案 1 | 2026-07-11 |
| 短设计正文 | 可以 |
