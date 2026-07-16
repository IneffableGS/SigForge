# Full Analysis Trace 设计（State-frozen 研究复现）

**日期:** 2026-07-16  
**状态:** 计划已就绪 / 实现中（见 `docs/superpowers/plans/2026-07-16-full-analysis-trace.md`）  
**用户确认:** 方案 2（双层模型）；优先级 D>A>C；Replay=B；存储=C；入口 CLI>UI；数值过程=A+B  
**前置:** 现有 `EventBus` + `SQLiteEventStore` + `GET /trace/{id}/replay`；`ChatClient` / `ToolRegistry`；L1–L4 编排  
**非目标:** UI MVP、what-if 重跑、OTel、神经网络内部逐步状态、独立 Planning 子系统、胖 payload 写入 EventStore

---

## 1. 目标与成功标准

为单次 L1→L4 分析提供可导出、可只读回放的 **Analysis Trace**，支持研究复现（第一优先级）、Debug（第二）、日后 UI 时间线（第三）。

| 优先级 | 能力 | 成功标准 |
|--------|------|----------|
| D | 研究复现（State-frozen） | hot（或冷库 bundle 仍在）的 `trace_id`：`export` + `replay` 还原 LLM 全文、Tool I/O、关键决策；过程中**零**外部 LLM/交易所调用 |
| A | Debug | `show --full` / export 包可定位 L1 degrade、tool 失败、debate 轮次、最终决策依据 |
| C | 可视化预备 | 同一 Span+Artifact 模型可供日后 UI 消费；无需第三套存储 |

**Replay 不是** `replay-backtest`（历史行情滚动重算），也不是默认重跑 L2–L4 代码路径。

---

## 2. 约束与决策记录

| 维度 | 决策 |
|------|------|
| 主目标 | D 研究复现 > A Debug > C 可视化 |
| Replay | **B State-frozen**：回放已记录中间态，不重调外部 API |
| 存储 | **C 热冷分层**：近期全量；过期摘要+决策+bundle |
| 入口 | **CLI 第一**，UI 时间线第二（二期） |
| 计算过程 | **C**：可解释数值步骤（calc）+ LLM 推理全文 |
| 架构 | **方案 2**：EventBus 瘦里程碑 + Analysis Trace 胖制品 |

---

## 3. 架构边界

### 3.1 双层职责

| 层 | 职责 | 权威性 |
|----|------|--------|
| EventBus + EventStore | 跨层瘦里程碑：`MARKET_DATA` / `FORECAST` / `RESEARCH` / `DEBATE` / … | 「发生过哪些层事件」的审计索引 |
| Analysis Trace Store | Span 树 + Artifact（LLM 全文、Tool I/O、数值步骤、snapshot） | **State-frozen 复现的唯一权威源** |

- `trace_id` 两边相同。
- Replay / Export / UI **优先读 Trace Store**。
- 现有 `GET /trace/{id}/replay` **保留为 EventStore lean timeline**；文档标明语义，避免与 Analysis Trace replay 混淆。
- API 侧完整制品使用更长路径（如 `/analysis-trace/{id}`），与事件里程碑区分。
- **禁止**把 LLM 全文、完整 Tool payload 写入 EventStore。

### 3.2 运行时关系

```text
analyze(trace_id)
  → bind TraceContext + TraceRecorder
  → L1…L4（写 spans / artifacts）
  → 同时 bus.publish(瘦里程碑)   # 不依赖 Trace 成功
  → recorder.finalize(decision_summary)
```

Trace 写入失败：日志 + metrics，analyze **不失败**；该 trace `status=partial`。

---

## 4. 数据模型

### 4.1 对象

```text
AnalysisTrace
  trace_id, symbol, profile, started_at, ended_at, status
  config_fingerprint, 版本摘要（code/model）
  decision_summary（冷库也保留）
  storage_tier: hot | cold
  archive_path（cold 时）

Span
  span_id, parent_span_id, trace_id
  kind: layer | phase | agent | llm | tool | calc | degrade
  name, status, started_at, ended_at
  attrs（小字典）
  artifact_refs[]

Artifact
  artifact_id, media_type, sha256, size, path_or_blob_key
  tier_policy: hot_only | promote_to_cold | summarize_on_cold
  truncated: bool
```

### 4.2 Span Kind 映射

| Kind | 覆盖 |
|------|------|
| `layer` / `phase` | L1→L4；L4 内 analysts → debate → risk → pm → supervisor（代替尚未存在的独立 Planning） |
| `degrade` | L1 降级 / fallback / 缺源 |
| `llm` | prompt + completion 全文（artifact）；attrs：model / provider / tokens / latency |
| `tool` | args + result 完整 I/O（artifact）；报告侧压缩 `tool_trace` 不变 |
| `calc` | 结构化数值步骤（指标、ensemble、regime、rule score）；有步骤数上限 |
| `agent` | seat/agent 报告、debate 轮次、consensus、final decision |

重模型（Kronos / TimesFM / Chronos 等）：只记输入摘要 + 输出 + 版本/耗时；**不**承诺神经网络内部逐步重放。

### 4.3 热路径布局

- 索引：SQLite，路径固定为 `data/analysis_traces.db`
- 文件：`data/traces/<trace_id>/`（artifacts；spans 以 DB 为准，export 时写出 `spans.jsonl`）
- 冷包：`data/traces/archive/<trace_id>.bundle`

---

## 5. Recorder 与埋点

### 5.1 组件

- `TraceContext`（contextvars）：`trace_id`、`root_span_id`、`recorder`
- `TraceRecorder`：`start_span` / `end_span` / `set_attrs` / `put_artifact` / `finalize`
- `NullRecorder`：关闭或测试时无操作

入口（`AnalyzeService` / `decision_pipeline`）在 `new_trace_id()` 后 bind；下游不强制改函数签名传 recorder。

### 5.2 写入点

| 位置 | 内容 |
|------|------|
| L1 `MarketDataHub` | `layer:l1`；source/kind 子 span；fallback → `degrade`；snapshot artifact（可截断 bars，attrs 记 `bars_kept`） |
| L2 `ForecastEngine` | `layer:l2`；model 子 span；ensemble/regime → `calc` |
| L3 / L3.5 | `layer:l3` / `l3.5`；LLM 经 ChatClient 自动记录 |
| L4 Orchestrator | `phase:*`；agent 报告 artifact；debate 每轮；`finalize` 写入 decision/intent 摘要 |
| **`ChatClient.chat`** | 统一 `llm` span + 全文 artifact（**唯一 LLM 全文入口**） |
| **`ToolRegistry.call`** | 统一 `tool` span + 完整 I/O artifact |

原则：横切收敛到 LLM/Tool 两网关 + 各层边界 span。

### 5.3 配置（示意）

```yaml
observability:
  analysis_trace:
    enabled: true
    hot_retention_days: 14
    capture:
      llm_full_text: true
      tool_io: true
      calc_steps: true
    limits:
      max_artifact_bytes: 2_000_000
      max_calc_steps_per_span: 200
```

---

## 6. CLI、GC、Replay

### 6.1 CLI（第一入口）

| 命令 | 行为 |
|------|------|
| `sig-forge trace list` | 列表；可滤 symbol / tier / 时间 |
| `sig-forge trace show <id>` | span 树摘要；`--full` / `--layer` |
| `sig-forge trace export <id>` | 自包含研究包：`manifest.json` + `spans.jsonl` + `artifacts/` |
| `sig-forge trace replay <id>` | State-frozen 只读回放；`--format json\|md`；零外部调用 |
| `sig-forge trace gc` | 热→冷；`--dry-run` |

`analyze` 结束输出保持/强调 `trace_id`，便于立刻 `trace show`。

### 6.2 Replay 语义

**是：** 按 span 时间序（同刻按 `span_id`）展开；加载冻结 artifact；展示与 `decision_summary` 一致的结论视图。

**不是：** 重跑 L2–L4；调用 LLM/交易所；等同 `replay-backtest`。

冷库：自动 hydrate bundle；bundle 缺失 → 明确错误（仍可摘要 `show`）。`hot_only` 已 GC → span 标 `artifact_missing`，不 fail 整次 replay。

### 6.3 热冷 GC

1. 超过 `hot_retention_days` → 打 `trace.bundle`（spans + `promote_to_cold` artifacts）
2. 热库保留 AnalysisTrace 行 + `decision_summary` + `archive_path`
3. 删除热目录大文件；`hot_only`（如逐步 calc）按策略丢弃或只留统计

### 6.4 API / UI（二期倾向）

| 表面 | 角色 |
|------|------|
| `GET /trace/{id}/replay` | EventStore lean timeline（兼容保留） |
| `GET /analysis-trace/{id}` 等 | Span 树 + artifact 元数据；供 UI |
| UI | 只消费 Analysis Trace；MVP 可不做 |

---

## 7. 错误处理

| 场景 | 行为 |
|------|------|
| Recorder 写失败 | 日志 + metrics；analyze 成功；`status=partial` |
| artifact 超限 | 截断 + `truncated=true` |
| 网关记录失败 | 不影响主调用；span `record_error` |
| Event 与 Trace 不一致 | 以 Trace 为准；CLI 可提示两边计数 |

---

## 8. 测试策略

1. 单元：Recorder span 树、artifact hash、NullRecorder
2. 网关：mock ChatClient / ToolRegistry → `llm`/`tool` + 全文/I/O
3. 集成：analyze（fake hub + rule）→ export → replay 还原 decision 与关键 spans
4. GC：hot → gc → 瘦身 + hydrate + list 摘要仍在
5. 回归：现有 `bus.replay` / `GET /trace/{id}/replay` 不变

---

## 9. MVP 范围

### 做（一期）

- TraceContext + Recorder + SQLite 索引 + 文件系统 artifacts
- L1 degrade、L2–L4 phase、ChatClient、ToolRegistry 埋点
- calc：rule score、ensemble/regime 等可解释步骤（有上限）
- LLM 全文 + Tool 完整 I/O
- CLI：`list` / `show` / `export` / `replay` / `gc`
- 热冷 retention 配置

### 不做（非目标 / 二期）

- UI 时间线
- Trace 上 what-if 重跑（混合模式 A）
- OTel、分布式可靠队列
- Kronos/TimesFM 等内部逐步状态
- 独立 Planning 子系统
- 胖 payload 迁入 EventStore

---

## 10. 审批

| 项 | 确认 |
|----|------|
| 方案 2 双层模型 | 2026-07-16 |
| 优先级 D>A>C；Replay B；存储 C；CLI>UI；数值 C | 2026-07-16 |
| 设计 §1–§4 | 2026-07-16 |
| 本文 spec | 2026-07-16 用户确认 |
| Implementation plan | 2026-07-16 已写入 |
