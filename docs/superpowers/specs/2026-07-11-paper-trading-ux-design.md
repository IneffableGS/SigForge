# SigForge 纸交易一等公民 UX 设计（方案 2）

**日期:** 2026-07-11  
**状态:** 待用户审阅规格文件  
**前置:** Workflow YAML DAG、Live Alpha 闭环（SignalBridge / fill-ingest / alpha-report）已落地  
**用户确认:** 全链路 FakeExchange（C）+ Workflow/`trade --paper`/CLI timeline·pnl（C）+ 默认可自动确认可配人审（C）+ 统一意图契约方案 2

---

## 1. 背景与目标

Live 路径已产品化：`TradeIntent` → AlphaGate → SignalBridge(freqtrade) → FT → fill-ingest → `live_alpha`。

纸面路径仍分裂：

- `trade --paper` 走 FakeExchange / Repository，**不**写 `paper_alpha`
- `workflow` 的 `bridge_paper` **只**写 JSON artifact
- `EngineTarget.SHADOW` / ledger `paper_alpha` 槽位存在但几乎无写入

**目标：** 纸面与 live **共用意图契约**（SignalBridge + fill-ingest + ledger），执行后端用 FakeExchange；CLI 可复盘时间线与 PnL。

**非目标：** Web 完整交易台、`research_alpha`、paper↔live 成对 gap、改 AnalyzeService 主路径、`bridge_paper` 支持 live。

### 成功标准

1. `workflow run analyze`（`bridge_paper.mode=paper`）产生 bridge intent + paper fill + ledger `paper_alpha`
2. `mode=shadow` 仅 intent（status/target=shadow）+ artifact，无 fill / 无 paper_alpha
3. `sig-forge paper timeline` / `paper pnl` 能读到上述数据
4. `trade --paper` 与 workflow 写入同一套 bridge/ledger 语义
5. 现有 freqtrade → `live_alpha` 回归仍绿

---

## 2. 架构

```mermaid
flowchart LR
  subgraph Sources["信号来源"]
    W["workflow bridge_paper"]
    T["trade --paper"]
  end

  subgraph Gate["门控"]
    AG["AlphaGate"]
    AP["Approval 可选"]
  end

  subgraph Bridge["SignalBridge"]
    I["signal_intents\npaper / shadow"]
    F["fill_events\nengine=paper"]
  end

  FE["FakeExchange"]
  FI["FillIngestService"]
  L["EvaluationLedger\npaper_alpha"]
  CLI["paper timeline / pnl\nalpha-report"]

  W --> AG
  T --> AG
  AG --> AP
  AP -->|默认 auto| Bridge
  I -->|mode=paper| FE
  FE --> F
  I -->|mode=shadow| I
  F --> FI --> L --> CLI
```

| 模式 | 行为 |
|------|------|
| **shadow** | `insert_intent(engine_target=shadow, status=shadow)` + JSON artifact；不 FakeExchange |
| **paper** | intent →（可选人审）→ FakeExchange → `fill_events(engine=paper)` → ingest → `paper_alpha` + artifact |
| **live** | `bridge_paper` 拒绝 |

原则：不改 AnalyzeService 控制流；`trade --paper` 与 workflow 共用 Pipeline/Bridge 旁路。

---

## 3. 组件与 API

| 组件 | 路径 | 职责 |
|------|------|------|
| 引擎常量 | `layer5_execution/bridge/schema.py` | 新增 `EngineTarget.PAPER`、`FillEngine.PAPER`；保留 `SHADOW` |
| Bridge | `bridge/store.py` | 支持 paper/shadow intent 与 paper fills 列表 |
| Pipeline 旁路 | `pipeline.py`（及必要助手） | `engine_target=paper` → FakeExchange，不进 FT |
| Fill ingest | `fill_ingest.py` + `factory` | `engine=paper` → `kind=paper_alpha`；允许非仅 freqtrade 构建 ingest 服务 |
| `bridge_paper` | `workflow/nodes/bridge_paper.py` | shadow/paper 语义分化；拒 live；保留 artifact |
| Paper CLI | `cli/paper.py` + `cli/main.py` | `paper timeline` / `paper pnl` |
| 设置 | `ExecutionSettings` 或嵌套 `paper` | `auto_confirm: bool = True` |

### CLI

```text
sig-forge paper timeline [--trace-id ...] [--symbol ...] [--limit N] [--json]
sig-forge paper pnl [--symbol ...] [--window 30d] [--json]
```

- `timeline`：gate → intent → fill → ledger `paper_alpha`（按 trace/symbol）
- `pnl`：汇总 paper 层（ledger 优先；可附 Repository 摘要）
- `admin alpha-report`：有数据后自然显示 paper 层，不改报告 schema

### `bridge_paper` params

```yaml
params:
  mode: paper           # shadow | paper
  auto_confirm: true    # false：只留待确认 intent，不撮合
```

`trade --paper`：默认跟随 `execution`/`paper.auto_confirm`；`--confirm` 强制人审。

---

## 4. 数据流

### A. workflow `mode=paper`

1. council 产出 `ctx.intent`（`publish_intent=False`）
2. alpha_gate；reject + `on_reject=stop` → 不跑 bridge
3. `insert_intent(engine_target=paper, …)`
4. `auto_confirm` → FakeExchange 成交 → `fill_events(engine=paper)`
5. FillIngest → `EvaluationLedger.append(kind=paper_alpha, …)`
6. 写 `data/workflow_artifacts/{trace}_{ts}_paper.json`

### B. `trade --paper`

与 A 相同契约：Pipeline 纸面路径写入 bridge + FakeExchange + ingest。

### C. `mode=shadow`

仅 shadow intent + artifact；无 fill、无 `paper_alpha`。

---

## 5. 错误处理

| 情况 | 行为 |
|------|------|
| `mode=live` | 节点/校验失败 |
| 无 intent | bridge `skipped`（不无故 fail_fast） |
| FakeExchange 拒单 | `fill.success=false` 仍可 ingest |
| ingest 找不到 intent | 沿用现逻辑：mark ingested + skipped |
| `auto_confirm=false` | timeline 显示 pending；pnl 不含未成交 |

---

## 6. 测试计划

1. paper：intent + fill + `paper_alpha` ≥ 1
2. shadow：有 intent，无 fill / 无 paper_alpha
3. live mode 拒绝
4. `auto_confirm=false` → 无 fill
5. `paper timeline` / `paper pnl` 冒烟
6. freqtrade fill-ingest → `live_alpha` 回归

---

## 7. 实现分期

| 步 | 内容 |
|----|------|
| 1 | schema + Bridge/Pipeline paper 旁路 + FakeExchange→fill |
| 2 | fill-ingest → `paper_alpha`；factory 放宽 |
| 3 | `bridge_paper` 语义 + analyze.yaml / 文档 |
| 4 | `trade --paper` 对齐 + `paper` CLI |
| 5 | 测试 + README/ops 短说明 |

---

## 8. 风险

- Paper 与 live 共用 Bridge DB：必须用 `engine` / `engine_target` 严格区分，避免 FT worker 误消费 paper intent（paper/shadow **不得**以 `pending`+`freqtrade` 出现）
- FakeExchange 价格需带 `expected_price`（snapshot last）以便后续 gap 指标一致
- 双写 artifact + bridge：artifact 仅审计，权威在 Bridge/ledger

---

## 9. 后续五线中的位置

本规格仅为五线之 **①**。其后独立规格：② Live Alpha 运营闭环、③ L1 Crypto 数据加深、④ Workflow 真值对照、⑤ JSON Agent/Tool 增强。

---

## 10. 审批记录

| 项 | 确认 |
|----|------|
| MVP = FakeExchange 全链路 + CLI timeline/pnl + 可配人审 | 用户 |
| 方案 2 统一意图契约 | 用户 |
| §1 架构 | 可以 |
| §2 组件 / API | 可以 |
| §3 数据流 / 错误 / 测试 / 分期 | 可以 |
