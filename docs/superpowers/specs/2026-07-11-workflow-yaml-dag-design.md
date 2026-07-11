# SigForge 工作流 YAML DAG 设计（方案 B）

**日期:** 2026-07-11  
**状态:** 待用户审阅  
**前置:** Fincept 吸收路线「工作流 DAG」；DataHub / MCP JSON Agent 已落地  
**用户确认:** 通用引擎 B（`workflow run` 与 analyze 双轨）+ 节点集 C（含 scenario / alpha_gate / bridge_paper）+ 真 DAG 方案 2

---

## 1. 背景与目标

`AnalyzeService` 将 L1→L4 写死在代码中。本期新增 **WorkflowEngine**：用 YAML 描述节点 DAG，经 `sig-forge workflow run` 执行。

**方案 B（双轨）：**

- 日常继续 `analyze` / `trade`（不改硬编码主路径）
- 新增 `workflow run` 做编排实验与对照
- 验证稳定后再考虑让 analyze 迁到默认 YAML（本期不做）

**非目标：** Web Node Editor、任意脚本节点、live 下单、替换 AnalyzeService。

### 成功标准

1. `workflow list` 列出 `analyze`
2. `workflow run analyze --symbol BTC/USDT` 跑完 DAG 并打印节点状态
3. YAML 关闭 `scenario` 时该节点 `skipped`，council 仍可执行
4. 现有 analyze 行为/测试不变

---

## 2. 架构

```mermaid
flowchart TB
  CLI["workflow run / list / validate"]
  Eng[WorkflowEngine]
  Reg[NodeRegistry]
  Ctx[WorkflowContext]
  App[SigForgeApp engines]

  CLI --> Eng
  Eng --> Reg
  Eng --> Ctx
  Reg --> App
  Analyze[AnalyzeService] -.->|并行不动| Daily[日常 analyze/trade]
```

| 概念 | 落法 |
|------|------|
| YAML | `config/workflows/{name}.yaml` |
| Engine | 校验 DAG → 拓扑分层 → 同层可并行 |
| Context | 共享 snapshot/forecast/research/scenario/decision/gate/bridge |
| Node | 注册表 type → async handler |
| bridge_paper | 仅 shadow/paper，禁止 live |

---

## 3. 模块落点

| 组件 | 路径 |
|------|------|
| schema / loader | `src/sigforge/workflow/schema.py`, `loader.py` |
| engine | `src/sigforge/workflow/engine.py` |
| registry | `src/sigforge/workflow/registry.py` |
| nodes | `src/sigforge/workflow/nodes/` |
| CLI | `src/sigforge/cli/workflow.py` |
| 默认图 | `config/workflows/analyze.yaml` |
| 设置 | `workflow.dir`（相对 config/，默认 `workflows`） |

---

## 4. YAML schema

```yaml
name: analyze
version: 1
description: Dual-track mirror of AnalyzeService (no live execution)
inputs:
  symbol: BTC/USDT
  timeframe: 1h
nodes:
  fetch_snapshot:
    type: fetch_snapshot
    params: { ohlcv_limit: 100 }
  forecast:
    type: forecast
    needs: [fetch_snapshot]
  scenario:
    type: scenario
    needs: [fetch_snapshot]
    enabled: true
  research:
    type: research
    needs: [fetch_snapshot]
  council:
    type: council
    needs: [forecast, research, scenario]
  alpha_gate:
    type: alpha_gate
    needs: [council]
    params: { on_reject: stop }   # stop | continue
  bridge_paper:
    type: bridge_paper
    needs: [alpha_gate]
    params: { mode: shadow }      # shadow | paper only
```

规则：

- `needs` 必须引用已声明节点；禁止环
- `enabled: false` → `skipped`；不阻塞下游（下游对缺失输入自行降级或失败）
- 未知 `type` → 加载失败

---

## 5. WorkflowContext

| 字段 | 写入 |
|------|------|
| symbol, timeframe, trace_id | 引擎 / CLI 覆盖 |
| snapshot | fetch_snapshot |
| forecast | forecast |
| scenario | scenario |
| research | research |
| decision_state, intent | council |
| gate_result | alpha_gate |
| bridge_ref | bridge_paper |
| node_results | 每节点 {status, latency_ms, error?} |

---

## 6. 节点契约（一期）

| type | 行为 | 备注 |
|------|------|------|
| fetch_snapshot | Hub.get_snapshot | |
| forecast | ForecastEngine | |
| scenario | ScenarioEngine | 可 disabled |
| research | ResearchEngine | |
| council | DecisionOrchestrator.analyze | **publish_intent=False** |
| alpha_gate | AlphaGate | on_reject stop/continue |
| bridge_paper | 写 shadow/paper 信号或 artifact | 拒绝 live |

运行时经 `WorkflowRuntime` 注入 `SigForgeApp` 内已有引擎。

---

## 7. CLI

```text
sig-forge workflow list
sig-forge workflow validate <name>
sig-forge workflow run <name> [--symbol ...] [--timeframe ...] [--dry-run] [--json]
```

- `dry-run`：只解析与拓扑，不调外部 API
- 人类模式打印每节点 ok/skip/fail
- 不进入「三主命令」文案；属实验/编排入口

---

## 8. 执行语义与错误

1. 加载 → 校验 → 拓扑层执行（默认同层 gather）
2. 默认 **fail_fast**：required 节点失败则停止下游
3. alpha_gate 拒绝 + `on_reject: stop` → 不跑 bridge_paper
4. bridge_paper `mode` ∉ {shadow, paper} → 拒绝
5. 产出 `WorkflowResult`

| 错误 | 行为 |
|------|------|
| 坏 YAML / 环 / 未知 type | 启动前失败 |
| 节点异常 | failed + fail_fast 停 |
| skip 依赖 | 下游继续 |

---

## 9. 测试计划

1. 加载 analyze.yaml，拓扑序正确  
2. scenario disabled → skipped，council 仍跑（mock）  
3. 环检测失败  
4. bridge mode=live 拒绝  
5. fail_fast：上游 fail 则 bridge 不跑  
6. analyze 现有测试仍绿  

---

## 10. 实现分期

| 步 | 内容 |
|----|------|
| 1 | schema/loader/engine + list/validate CLI |
| 2 | fetch / forecast / research / council 节点 |
| 3 | scenario + alpha_gate + bridge_paper |
| 4 | 默认 analyze.yaml + run 接线 App |
| 5 | 文档：双轨说明与对照用法 |

---

## 11. 风险

- workflow 与 AnalyzeService 结果可能不完全一致（进度/doctor 等）→ 文档标明「对照用，非替换」
- council 禁止默认发布 live intent

---

## 12. 审批记录

| 项 | 确认 |
|----|------|
| 方案 B + 节点 C + 真 DAG 方案 2 | 用户 |
| §1 架构 | 可以 |
| §2 YAML / 节点 / CLI | 可以（含「k恶意」按可以理解） |
| §3 执行 / 测试 / 分期 | 可以 |
