# CLI-first UX 编排 + L3 插件小步（ValueCell A+B）

**日期:** 2026-07-11  
**状态:** 已批准并实现（2026-07-11）  
**来源:** [ValueCell](https://github.com/ValueCell-ai/valuecell) 借鉴分析；用户确认 CLI 操作为主、浏览器只看图/Alpha；落地 **A+B 组合小步**  
**前置:** `2026-06-22-sigforge-strategy-v2.md`、`2026-06-25-alpha-os-dual-engine-design.md`、`2026-06-25-crypto-only-roadmap.md`、`2026-07-05-evolution-roadmap-design.md`、`2026-06-24-trading-dashboard-alerts-design.md`

---

## 1. 背景与目标

ValueCell 的核心编排是 **triage → plan(+HITL) → execute(A2A) → stream**。SigForge 已是 **Crypto Alpha OS**（L0–L7 + Freqtrade），不应整仓移植其 SPA/A2A/多市场平台。

**本规格只借三种编排思想，并以 CLI 为操作中枢：**

| ValueCell 思想 | SigForge 落地（本规格） |
|----------------|-------------------------|
| Super Agent 分流 | 新 CLI `ask`（轻量只读）+ 明确与 `analyze`/`brief` 边界 |
| 流式进度 | 复用已有 `AnalyzeService.progress`，接到 `analyze`/`trade` 终端 |
| HITL | 终端包装现有 L5 `ApprovalManager`（唯一真相），非另建审批系统 |
| Agent Card + YAML 插件 | **扩展** 已有 `CognitionPlugin` + 激活 `research.plugins` Settings |

**用户约束（已确认）：**

- 终端操作为主  
- 浏览器只看图 / Alpha 面板（只读看板）  
- 开发前必须写清 **代码冲突** 与 **设计思想冲突**（见 §3）

---

## 2. 产品边界

### 2.1 做（A+B 小步）

**A — CLI UX 编排**

1. `sig-forge ask "<自然语言>"` — 轻量只读问答（不跑满血 L2–L4，不触发交易）  
2. `analyze` / `trade` 默认在人类可读模式下打印 L1→L4 阶段进度（复用 `_step`）  
3. `trade` 在需要审批且非 `--confirm` / 非 auto_confirm 时，提供可选终端 `y/N`（包装 `trade-confirm`），超时与 L5 一致  

**B — L3 插件协议小步**

1. 接通 `config` 中 `research.plugins`（对齐 `sigforge_m2.example.yaml` 遗留键）  
2. `factory` 按列表 `ResearchEngine.register(...)`，不再写死仅 `HybridCognitionStack`（可保留 hybrid 为默认列表项）  
3. 可选旁路 **Plugin Manifest**（YAML 元数据：id / 摘要 / 成本档），**不**作为远程发现或 A2A 协议  

**示范插件（小步交付物）：** 一个可开关的 `scheduled_news_digest`（或等价 id）——基于现有 RSS + `NewsIntelligence`，产出 `PartialResearch` 或独立 CLI `admin news-digest`；首版优先 **CLI 可跑 + yaml 可开关**，不强绑 watch 调度。

### 2.2 不做（非目标）

| 非目标 | 原因 |
|--------|------|
| ValueCell 式 A2A / 分布式 swarm | 与演进路线图「中心化 orchestrator」冲突 |
| SPA / Tauri / 聊天工作台产品化 | 与 CLI-first 冲突 |
| Web 作为第二交易控制面增强 | 用户要求浏览器只读；现有按钮仅保留兼容，本规格不新增 |
| 用聊天替代 L4 Council | 合议保持结构化；`ask` 只读解释 |
| 多所 OMS / 策略 Compose UI（原方案 C） | 推后；不在本规格 |
| 另起 `BaseResearchPlugin` 平行协议 | 与现有 `CognitionPlugin` 双轨 |
| TradFi / A 股研究 Agent | crypto-only |

### 2.3 交互面职责（修订相对 2026-06-24）

| 面 | 职责（本规格后） |
|----|------------------|
| **CLI** | 分析、问答、交易提案/确认、运维、插件开关验证 |
| **Web `/ui`** | K 线、Alpha、因子图 — **只读**；现有 paper 下单/确认视为遗留兼容，不扩展 |
| **飞书** | 告警卡片；不承担 HITL 权威 |

> 注：`2026-06-24-trading-dashboard-alerts-design.md` 曾以 Web 为主交互。本规格 **显式修订**：操作中枢改为 CLI；Web 降为看板。告警/watch 行为不变。

---

## 3. 冲突分析（开发前门禁）

### 3.1 设计思想冲突

| 主题 | ValueCell / 朴素借鉴 | SigForge 既有思想 | 本规格裁决 |
|------|----------------------|-------------------|------------|
| 编排中心 | 对话 + Planner + 远程 Agent | 固定流水线 L1→L4，中心化 Orchestrator | **保留流水线**；仅在入口加轻量分流 |
| Agent 形态 | 独立进程 + A2A | Council ≤6、结构化投票 | **禁止 swarm**；L3 仅插件产出 `Research` |
| 成功标准 | Agent 社区 / 多市场覆盖 | live α、execution_gap、AlphaGate | **不引入**与 α 无关的 Agent 产品 KPI |
| HITL | Planner 澄清检查点 | L5 `ApprovalManager` + `approval_id` | **唯一真相仍是 L5**；CLI 只是前台 |
| 配置 | Provider/Agent 多层 YAML | `.env` + `sigforge.yaml` + `integrations.yaml` | 插件配置进 `sigforge.yaml`；密钥仍 `.env` |
| UX | 重前端流式 | CLI + 静态看板 | **CLI 流式**；不做 SSE 产品化（可后续另开规格） |

### 3.2 代码冲突与化解

#### C1 — `ask` vs `brief` vs `analyze --brief`

| 现状 | 风险 |
|------|------|
| 已有 `sig-forge brief`（多币简报，内部仍 `AnalyzeService.analyze`） | 三套「短答」成本模型分叉 |
| `analyze --brief` **只压缩输出**，分析仍跑满 | 用户误以为省算力 |

**裁决：**

| 命令 | 成本 | 输出 | 交易 |
|------|------|------|------|
| `ask` | **低**：读缓存/snapshot 摘要/已有 report 片段；可选极小 LLM；**默认不跑 L2 训练推理满配、不跑 L3.5** | 短文本 | 禁止 |
| `analyze --brief` | 满血分析，短输出 | 一行结论 | 禁止 |
| `brief` | 多币，内部 analyze（可后续挂 `watch_fast` profile） | 多币简报 | 禁止 |

`ask` **不得**静默升级为 `analyze`。若意图明显是深度分析，打印建议：`提示: 使用 sig-forge analyze <SYMBOL>`。

#### C2 — 流式进度 vs stdout 契约

| 现状 | 风险 |
|------|------|
| `AnalyzeService.analyze(..., progress=)` 已存在；CLI `analyze`/`trade` **未接线** | 易另造一套进度 |
| `watch --trace` 已用 `watch_progress.make_progress` | 重复实现 |
| `--json` / `--brief` 期望干净 stdout | 阶段行污染管道 |

**裁决：**

- 复用 `make_progress` + `AnalyzeService.progress`  
- **默认：** 人类模式（无 `--json`）打印阶段到 **stdout**  
- **`--json`：** 进度到 **stderr**，或完全静默（实现选一，推荐 stderr）  
- **`--brief`：** 不打印阶段（保持单行 stdout）  
- **`--quiet`：** 无进度（若尚无 flag，可复用或新增；与 watch `--quiet` 语义对齐）  
- 本规格 **不** 新增 Web SSE

#### C3 — 终端 HITL vs 现有审批双通道

| 现状 | 风险 |
|------|------|
| L5 一律需审批；`trade --confirm` 立即 confirm | 交互 HITL 与 flag 冲突 |
| `execution.auto_confirm_modes` 默认含 `paper` | paper 路径 **走不到** 终端确认 → 假阴性 |
| Web `btn-confirm` + CLI `trade-confirm` 共享 SQLite pending | 双端竞态；一方成功另一方失败 |
| 无 `input()` 式 trade 确认（仅 `symbol_picker`） | 新交互模式需与脚本/CI 兼容 |

**裁决：**

1. **权威状态机不变：** `ApprovalManager` + `approval_id` + 超时（约 90s）  
2. 终端 `y/N` **仅当**同时满足：  
   - 需要审批且尚未 confirm  
   - **未**传 `--confirm`  
   - mode **不在** `auto_confirm_modes`  
   - stdin 为 TTY，且 **未** `--json`  
3. `y` → 调用与 `trade-confirm` 相同路径；`N` → reject  
4. 竞态：先到先得；失败时打印明确错误（已确认/已过期）  
5. **本规格不改** Web 按钮；文档注明「操作请用 CLI」；后续可另开「Web 交易按钮只读/隐藏」规格  
6. **不在** `ask` 内做任何审批

#### C4 — L3 插件：命名 / 工厂硬接线 / 死配置

| 现状 | 风险 |
|------|------|
| 协议名 `CognitionPlugin`（Protocol） | 再引入 `BaseResearchPlugin` = 双轨 |
| `factory` 只 `register(HybridCognitionStack())` | yaml 无效 |
| `sigforge_m2.example.yaml` 有 `research.plugins`，`SigForgeSettings` **无字段** | 配置被静默丢弃 |
| `HybridCognitionStack` 内部已 blend sentiment+LLM | 引擎级多插件 merge 与 hybrid 内嵌语义重叠 |
| 全栈无 Agent Card；飞书 `card_builder` 是告警卡 | 勿混用「card」概念 |

**裁决：**

1. **沿用** `CognitionPlugin`；禁止平行 Base 类（可用 Protocol 别名文档说明）  
2. 新增 `ResearchSettings`（或等价）接入 `SigForgeSettings`：  
   ```yaml
   research:
     plugins: [hybrid]   # 默认保持现状行为
     # 或 [crypto_sentiment, llm] 等已实现 id
   ```  
3. `factory` 按 id 注册已知插件表；未知 id → 启动/doctor 报错  
4. 默认 `plugins: [hybrid]` **行为与今天等价**（回归门禁）  
5. Manifest（可选）：`config/research_plugins/*.yaml` 或内嵌 dict — **仅文档/doctor 展示**，不驱动远程调用  
6. L4 **不**直接发现插件；仍只消费合并后的 `Research`

#### C5 — 与 Alpha OS / Freqtrade 边界

| 风险 | 裁决 |
|------|------|
| UX 层绕过 AlphaGate / Policy Shell | **禁止**；`ask` 无执行；`trade` 仍走完整 L5 |
| 进度/插件改动破坏 fill-ingest / SignalBridge | 不改 bridge schema；不改 intent 契约 |
| 把 ValueCell 内置交易所路由塞进 Native | **禁止**；执行仍 FT 主 + Native fallback |

#### C6 — 与 2026-06-24 Web 主交互规格

| 冲突 | 裁决 |
|------|------|
| 旧规格「Web 为主交互」 | 本规格 **修订** 为 CLI 操作中枢 + Web 看板（§2.3） |
| Web 仍有 paper trade/confirm | 遗留兼容；本规格不增强；文档降级推荐 |

---

## 4. 架构设计

```mermaid
flowchart TB
  subgraph CLI["CLI 操作中枢"]
    ASK[ask]
    AN[analyze]
    TR[trade]
    TC[trade-confirm / TTY y/N]
  end

  subgraph Brain["既有大脑 — 不变契约"]
    AS[AnalyzeService + progress]
    RE[ResearchEngine + CognitionPlugin]
    L4[DecisionOrchestrator]
    L5[ApprovalManager + Pipeline]
    FT[Freqtrade / Native]
  end

  subgraph Web["Web 只读看板"]
    CH[Charts]
    AL[Alpha Panel]
  end

  ASK -->|只读轻量| L1cache[L1 cache / 摘要]
  AN -->|progress 接线| AS
  AS --> RE --> L4
  TR --> AS
  TR --> L5
  TC --> L5
  L5 --> FT
  CH --> API[FastAPI 只读]
  AL --> API
```

### 4.1 A：`ask` 行为草案

**输入：** 自然语言字符串；可选 `--symbol BTC/USDT`。

**允许的工具面（首版尽量小）：**

- 解析 mention 的 symbol（或 `--symbol`）  
- 读 market cache / 最近一次 analyze 落盘摘要（若有）  
- 可选：headline 列表 + 规则情绪分（无 LLM 或极小 prompt）  
- **禁止：** 下单、改配置、触发 FT、跑 L3.5 满配仿真  

**输出：** Markdown/纯文本短答 + 若需深度分析则一行 CLI 建议。

**实现落点建议：** `application/ask_service.py` + `cli/analysis.py` 注册子命令；**不要**塞进 `DecisionOrchestrator`。

### 4.2 A：进度接线

| 入口 | progress |
|------|----------|
| `analyze`（非 brief/json quiet） | `make_progress(True)` → `AnalyzeService.analyze(..., progress=)` |
| `trade` 分析段 | 同上 |
| `watch --trace` | 保持现有 |
| API `/analyze` | 本规格不改（仍整包 JSON） |

### 4.3 A：终端 HITL 包装

```
trade 提案 → pending(approval_id)
  → 若应交互: print 摘要; input y/N
  → y: confirm_and_execute(approval_id)
  → N: reject
  → 非 TTY / --json / --confirm / auto_confirm: 行为与今日一致
```

### 4.4 B：插件注册表

**已知 id → 类（示例）：**

| plugin_id | 类 | 备注 |
|-----------|-----|------|
| `hybrid` | `HybridCognitionStack` | 默认；兼容现状 |
| `crypto_sentiment` | `CryptoSentimentPlugin` | |
| `rule_based` | `RuleBasedCognitionPlugin` | |
| `llm` | `LLMCognitionPlugin` | 需密钥 |
| `news_digest`（新） | 示范插件 | 小步；可先 CLI 验证再进引擎列表 |

**合并语义：** 继续用 `ResearchEngine._merge`；若列表含 `hybrid` 且同时含其子插件，**doctor 警告重复**（首版可直接 forbid 组合）。

### 4.5 B：示范 `news_digest`

- **输入：** `snapshot.news` + 可选 `metadata["news_intelligence"]`  
- **输出：** `PartialResearch`（summary/events/sentiment）或 CLI-only 文本（首版允许二选一，优先能 `register` 进引擎）  
- **调度：** 首版 `sig-forge admin news-digest [--symbol]`；**不**强制改 watch 周期（避免与 lite/full 扫描逻辑纠缠）

---

## 5. 配置变更

```yaml
# config/sigforge.yaml（新增；默认保持今日行为）
research:
  plugins:
    - hybrid

# 可选：ask 相关（若需要）
ask:
  enable_llm: false          # 默认规则/缓存优先
  max_context_chars: 4000
```

- `SigForgeSettings` 增加对应字段；loader 必须消费（消除 m2 死配置）  
- 密钥不进 yaml（沿用三分法）

---

## 6. 测试与验收

### 6.1 回归门禁（冲突相关）

- [ ] 默认 `research.plugins: [hybrid]` 下，`analyze BTC/USDT --json` 关键结构与改前兼容（关键字段存在）  
- [ ] `analyze --json` 时 stdout 可被 `json.loads`（进度不在 stdout）  
- [ ] `analyze --brief` 仍为单行主导输出  
- [ ] `trade --paper` 在默认 `auto_confirm_modes` 下行为与今日一致（仍自动确认）  
- [ ] `trade --confirm` 非交互、不 `input()`  
- [ ] SignalBridge / intent 字段无变更  

### 6.2 新能力验收

- [ ] `sig-forge ask "BTC funding 怎样"` 不产生 pending approval、不写 FT 信号  
- [ ] `analyze` 人类模式可见 L1/L2/L3/L4 阶段行  
- [ ] 非 paper（或移出 auto_confirm）且 TTY 下 `trade` 可 `y/N` 完成与 `trade-confirm` 等价路径  
- [ ] `research.plugins` 改为显式列表后工厂注册生效；错误 id 失败可见  
- [ ] `admin news-digest`（或插件 id）可跑通 RSS→摘要  

### 6.3 文档

- [ ] README / CLI help：标明 `ask` vs `analyze --brief` vs `brief`  
- [ ] 注明 Web 为看板；交易确认推荐 CLI  

---

## 7. 实现顺序（小步）

1. **冲突护栏：** Settings `research` + factory 默认 `[hybrid]` + 回归测试  
2. **进度接线：** `analyze`/`trade` → `progress`（尊重 json/brief）  
3. **`ask` v0：** 无 LLM 或可选，只读  
4. **终端 HITL 包装：** 严格按 §3.2 C3 条件  
5. **示范插件 `news_digest` + admin 命令**  
6. **文档修订**（含相对 2026-06-24 的交互面变更说明）

**不在本批次：** Web SSE、隐藏 Web 交易按钮、方案 C 策略工作台、多 LLM Provider YAML 大重构。

---

## 8. 规格自检

| 检查项 | 结果 |
|--------|------|
| 无「TBD 实现时再定」的关键裁决 | 关键冲突均有裁决（C1–C6） |
| 与中心化 orchestrator / crypto-only / FT 主执行 | 一致，明确禁止项 |
| 与现有 `CognitionPlugin` / `ApprovalManager` / `progress` | 扩展而非替换 |
| `ask` 是否可能误触交易 | 规格禁止 |
| stdout 契约 | json/brief 已隔离 |
| 范围是否膨胀到方案 C / A2A | 否 |

---

## 9. 开放问题（不影响开工，实现时可默认）

1. `ask` 首版是否完全禁用 LLM（`ask.enable_llm: false`）— **建议默认 false**  
2. 非 TTY 的 `trade` pending：是否打印更醒目的 `trade-confirm <id>` 提示 — **建议是**  
3. Web 交易按钮是否在后续规格中隐藏 — **本规格不做**

---

**请审阅本规格。** 批准后按 §7 写实现计划（`docs/superpowers/plans/`）再改代码。
