# SigForge P1 立刻做加深版（1–7）设计

**日期:** 2026-07-12  
**状态:** 已实现（2026-07-12）  
**用户确认:** 深度 **C（加深版）** — 含运营闭环，不只薄 MVP  
**范围:** Council 动态再加权、Factor GP→IC、L2 Regime/ML、多 LLM/Ollama、paper↔live gap、监管/社交 Producer、文档收口  
**非目标:** 多面板 Web Dock、Workflow Node Editor、对外 MCP Server、DataHub WS 长推、JSON 替换硬编码 L4、Obscura/Offline RL/GNN、TradFi、AGPL 代码移植

---

## 1. 目标与成功标准

| # | 能力 | 成功标准（加深版） |
|---|------|-------------------|
| 1 | Council 动态再加权 | OUTCOME 达 `optimizer_min_trades` 后**可自动写** `sigforge_regime_weights.yaml`；含 json_seats 键位；E2E 测试；`admin weights-status` 可见当前/建议 |
| 2 | Factor GP→IC | `factor mine --ingest` 将 PASS 表达式写入 panel + `factor_ic`；leaderboard/report 可见；合成数据测试绿 |
| 3 | L2 Regime/ML | `forecast train-bootstrap`（或等价）产出 artifact；`forecast compare-heuristic` 报告 ML vs heuristic；主币 walkforward 路径可复现 |
| 4 | 多 LLM + Ollama | 统一 `create_chat_client`；`llm.provider: openai\|anthropic\|ollama` + `OPENAI_BASE_URL`；全部聊天调用点走工厂 |
| 5 | paper↔live gap | `paper compare-live`（或 `admin paper-live-gap`）按 symbol 输出 α/gap/n 对照；paper fill 写可比 `execution_gap` |
| 6 | Producer 加深 | 监管 RSS → `regulatory_tag` 元数据；≥1 真实社交源（CryptoPanic 或等价免费 API）合入 SOCIAL；doctor 可探活 |
| 7 | 文档收口 | 相关 specs 状态改为已实现；evolution/factor 路线图去掉「后续实现」误导句；验收勾选更新 |

---

## 2. 架构总览

```mermaid
flowchart TB
  subgraph L7 [L7 Evolution]
    OUT[OUTCOME / live_alpha]
    Ev[TradeEvaluator]
    Opt[RegimeWeightOptimizer]
    Yaml[sigforge_regime_weights.yaml]
    Gap[paper_live_gap report]
  end

  subgraph L4 [L4 Council]
    PM[PortfolioManager refresh_weights]
  end

  subgraph L2 [L2 Forecast / Factor]
    GP[mine_gp_factors]
    Ing[ingest_mined_factors]
    Panel[FactorPanelStore]
    Boot[train bootstrap]
    ML[ml-direction]
    Heur[heuristic]
  end

  subgraph LLM [LLM Factory]
    Fac[create_chat_client]
    OAI[OpenAI]
    Ant[Anthropic]
    Oll[Ollama via base_url]
  end

  subgraph L1 [L1 DataHub]
    Reg[regulatory tagged NEWS]
    Soc[FearGreed + CryptoPanic SOCIAL]
  end

  OUT --> Ev --> Opt --> Yaml --> PM
  GP --> Ing --> Panel
  Boot --> ML
  Fac --> OAI
  Fac --> Ant
  Fac --> Oll
  Reg --> L1
  Soc --> L1
  OUT --> Gap
```

---

## 3. 分项设计

### 3.1 Council 动态再加权

**现状:** OUTCOME → `EvolutionService` → `propose_update`；默认 `optimizer_dry_run: true` 只发 ALERT；PM 每轮 `refresh_weights()` 已读 yaml；权重键仅 `technical|flow|macro|sentiment`。

**加深行为:**

1. 配置：
   - `evolution.optimizer_dry_run` 默认改为 **`false`**（加深版运营闭环）；保留 yaml 可改回 true
   - 新增 `evolution.optimizer_auto_apply: true`（与 dry_run 正交：dry_run 优先；auto_apply=false 时即便 dry_run=false 也只 ALERT，需 `admin alpha-optimize --apply`）
   - **安全默认裁决：** 为降低意外写盘，落地时用 `optimizer_dry_run: false` + `optimizer_auto_apply: true` **仅当** `optimizer_min_trades` 默认提高到 **10**；文档强调 testnet 先观察
2. 权重表扩展：为每个 `council.json_seats` id 在各 regime 下补默认权重（与现有席位等权或略低），optimizer 归因键与 `agent_votes` 对齐
3. CLI：`sig-forge admin weights-status [--regime]` — 打印当前 yaml 权重 + 最近一次 patch（若有）
4. 测试：合成 OUTCOME 序列 → dry_run=false → yaml 变更 → PM.refresh_weights 反映新值

**非目标:** Debate 表决改加权；用全局 signal hit_rate 替代 agent attribution。

### 3.2 Factor GP → IC 桥

**现状:** `mine_gp_factors` + CLI 打印 PASS/FAIL；不写 panel / `factor_ic`。

**加深行为:**

1. 新增 `ingest_mined_factors(store, results, …)`：对 `passed_gate` 按时间戳重算表达式 → `upsert_factors`；factor_id 形如 `gp_<hash8>`
2. 元数据：`data/factor_mined_catalog.json`（或 store 旁表）记录 expression / ic_mean / ingested_at
3. CLI：`factor mine --ingest`（加深版：**默认开启 ingest**；`--no-ingest` 仅研究打印）；ingest 后对 PASS 调 `compute_ic_from_store` + `save_ic`
4. `factor leaderboard` / report 能列出 `gp_*`（不必进静态 `FACTOR_SETS`；动态 id 从 panel/catalog 发现）
5. 测试：注入 `MinedFactorResult(passed=True)` → ingest → IC sample_n>0

### 3.3 L2 Regime / ML 强化

**现状:** RegimeRouter + `ml-direction`（需 artifact）；无 artifact 时静默弱；与 heuristic 无正式对照命令。

**加深行为:**

1. CLI：`sig-forge forecast train-bootstrap --symbol BTC/USDT [--horizon 12]` — 用 Hub/本地 OHLCV 训练并写 artifact 到既有 `artifact_dir`
2. CLI：`sig-forge forecast compare-heuristic --symbol …` — 同窗 walkforward：heuristic vs ml-direction 的方向准确率 / IC 摘要
3. 配置：`forecast.require_ml_artifact: false` 保持；新增报告字段 `ml_status: ready|missing_artifact`
4. 文档：主币复现步骤写入 README / ops 短节
5. 测试：mock 特征+小分类器写临时 artifact → compare 输出含两模型指标

**非目标:** 重训 Kronos/TimesFM；改 Regime 标签体系。

### 3.4 多 LLM Provider + Ollama

**现状:** 多处硬编码 `AsyncOpenAI`；`.env.example` 有 `OPENAI_BASE_URL` 但未读。

**加深行为:**

1. 新模块 `src/sigforge/intelligence/llm_client.py`：
   - `LLMSettings`: `provider: openai|anthropic|ollama`，`model`，`base_url`，`api_key_env`
   - `create_chat_client(settings) →` 统一薄封装（`chat(messages) → str`）
   - ollama：`base_url` 默认 `http://127.0.0.1:11434/v1`，api_key 可用 `"ollama"` 占位
2. 接线：`llm_engine`、`debate_llm`、`hypothesis`、`scenario`、`news_llm`、`plugins/llm.py`（OpenAI 路径）、`crypto_sentiment` 等走工厂；Anthropic 路径保留在 factory 内
3. yaml：

```yaml
llm:
  provider: openai   # openai | anthropic | ollama
  model: gpt-4o-mini
  base_url: ""       # ollama: http://127.0.0.1:11434/v1
```

4. 测试：mock httpx/openai；ollama provider 构造 client 时 base_url 正确；无 key 时 ollama 仍可构造

### 3.5 paper ↔ live 成对 gap

**现状:** `paper_alpha` / `live_alpha` / `execution_gap` 分轨；无对照命令。

**加深行为:**

1. `build_paper_live_gap_report(ledger, *, window, symbol?)`：
   - 按 symbol 聚合：paper/live 的 mean `excess_alpha_bps`（或 pnl）、`execution_gap` p50、样本 n
   - delta = paper − live（注明符号约定）
2. CLI：`sig-forge paper compare-live [--symbol] [--window 30d] [--json]`
3. paper fill-ingest 路径：若有 `expected_price`，写入与 live 同结构的 `execution_gap`（engine=`paper`）
4. 测试：ledger 注入两侧行 → 报告字段齐全

### 3.6 监管标签 + 社交 Producer

**现状:** Fed/SEC/CFTC 已在 `news_feeds`；SOCIAL 仅 Fear&Greed。

**加深行为:**

1. **Regulatory:** `RssNewsSource`（或后处理）按 feed URL/标题规则打 `regulatory_tag: sec|cftc|fed|other` 与 `impact_hint: high|medium|low` 进 metadata；snapshot/news_intelligence 可消费
2. **Social:** 新增 `CryptoPanicSource`（免费 public API，无 key 降级 empty + degraded）；合入 SOCIAL merge（与 FGI 并存：`cryptopanic_bull_bear` 或 headlines count）
3. `doctor` / news-feed-check 覆盖新源探活
4. 测试：mock HTTP → tag / social payload

**非目标:** Twitter/Reddit 官方爬虫、Santiment 付费。

### 3.7 文档收口

- `2026-07-11-news-weight-gemini-grounding-design.md` → 状态已实现，验收勾选
- Factor Lab / evolution roadmap：去掉「factor mine 后续实现」；标注 GP ingest / weights auto-apply
- 本规格完成后 → 状态改为已实现
- README：补充 `paper compare-live`、`factor mine`、`llm.provider: ollama`、`forecast train-bootstrap`、`admin weights-status`

---

## 4. 配置变更摘要

| Key | 变更 |
|-----|------|
| `evolution.optimizer_dry_run` | 默认 `false` |
| `evolution.optimizer_auto_apply` | 新增，默认 `true` |
| `evolution.optimizer_min_trades` | 默认提高到 `10` |
| `llm.provider` / `llm.base_url` / `llm.model` | 新增块 |
| `social.cryptopanic_enabled` | 新增，默认 `true`（失败 degraded） |
| `factor_lab.mine_ingest_default` | 新增，默认 `true` |

---

## 5. 风险与门禁

| 风险 | 缓解 |
|------|------|
| 自动写权重污染生产 | min_trades=10；可 dry_run；yaml 备份（optimizer 已有 backup） |
| GP `eval` 表达式 | 已限制 builtins；ingest 仅接受 mine 产出白名单算子 |
| Ollama 不可达 | 明确错误，fallback 现有 rule/heuristic，不静默空跑交易 |
| CryptoPanic 限流 | TTL + degraded；doctor 提示 |
| 训练 bootstrap 耗时 | CLI 显式命令，不进 analyze 默认路径 |

---

## 6. 实施顺序

1. 文档小改可并行末尾做  
2. **1 权重** → **5 paper-live**（同属 L7 反馈）  
3. **2 Factor ingest**  
4. **3 ML bootstrap/compare**  
5. **4 LLM factory**（触点多，单独提交）  
6. **6 Producer**  
7. **7 文档收口**

每项独立可测、可提交；不全或无则分 PR/提交，不绑单一大爆炸。

---

## 7. 待用户确认

请确认本加深版设计是否按此落地。确认后将写入实施 plan 并开始编码。
