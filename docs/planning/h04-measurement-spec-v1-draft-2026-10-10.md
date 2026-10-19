# H04 Volatility Breakout — Measurement Specification v1 (DRAFT)

> **Type:** Measurement specification DRAFT（DESIGN 模式产物）
> **Date (UTC):** 2026-10-10
> **Status:** **DRAFT — NOT APPROVED**（非正式合同，非权威决策）
> **Verified at HEAD:** `139eef6ea6acc46680540503c587b11ab99b99c9`（branch `master`）
> **Scope:** 仅设计草稿。不修改生产代码、正式合同或冻结历史；不执行 CCXT
> 采集；不创建 Dataset/ResearchRun/Evidence/Claim；不触发任何交易执行。
> **Precedence:** 本文件不改变任何既有合同；推荐方案在获批前一律不是语义。

## 0. 状态标记

- `EVIDENCE-BACKED`：已在本 HEAD 通过源码/合同/工件直接核验的事实。
- `RECOMMENDED-PROPOSAL`：结构上有既有先例支撑的推荐方案，未获批。
- `HUMAN-DECISION-REQUIRED`：必须由人类批准后才能进入实现的关键选择。
- `UNRESOLVED`：当前证据不足以给出推荐，需先补证据或由人类裁决。

## 1. 证据基线（全部 EVIDENCE-BACKED）

1. **H04 注册**（`src/sigforge/layer7_evolution/alpha/hypothesis_registry.py:91`）：
   `hypothesis_id=H04`，name="Volatility Breakout"，source=
   `volatility_breakout`，expected_direction=`long`，effective_regime=
   `high_volatility`，falsifiable_ic_range=`(-0.02, 0.02)`，
   invalidation="IC negative in high_volatility regime for 200+ samples"。
2. **H04 requirement**（`config/research/requirements.jsonl` 第 2 行，
   `req-h04-direct-v1`，declared_at 2026-10-09，registry-owner / Human Gate
   Q2 / Slice B review）：venue-public ordered **4h klines**、
   `required_closed_candles=true`、`required_provider=ccxt_ohlcv`、
   `required_seal=SEALED_REQUIRED`、`required_byte_identity=
   BYTE_IDENTITY_REQUIRED`、`required_ordering=MONOTONIC_REQUIRED`、
   `gaps_tolerated=false`、`required_provenance=true`、
   `required_replay_semantics=true`；`research_unit_ref=H04-direct-no-unit`。
   注意：该行属于当前工作区既有 tracked modification（未提交 WIP）。
3. **H03 v1 冻结合同**（`docs/governance/2026-09-29-h03-v1-contract-freeze.md`，
   FROZEN）：EVENT 语义、signal_ts/label_ts/entry_ts 三独立、
   entry-based forward（禁止 signal-bar-close 起算）、horizon 仅为测量窗、
   LONG/SHORT 独立考察且禁止合并、regime label 必须 PIT-safe 且
   label(ts)=f(data[:ts])、不足数据 NO LABEL 严格无 fallback、
   旧 artifacts HISTORICAL ONLY、生产边界零引用。
4. **Regime 机制**：
   - `RegimeEngineV3`（`src/sigforge/layer2_forecast/regime_engine_v3.py`）：
     `high_vol = sigmoid(200 * (vol - 0.035))`，vol 来自
     `compute_indicators`，为 market-state nowcast 评分。
   - `label_regime_from_bars`（`src/sigforge/layer7_evolution/alpha/regime_label.py:132`）
     是纯 PIT 包装（caller 必须传入 ends-at-ts 窗口）。
   - H03 修正案先例：测量期 regime 标签不直接用引擎 nowcast，而是
     专用严格 PIT 谓词（`pit_momentum_trending`，lookback+1 不足返回
     None，无 fallback）。
5. **4h closed-candle 机制**（`scripts/phase13_accumulate.py`）：
   `TIMEFRAME="4h"`、`closed_bar_cutoff`→`end_cutoff_ms`（最后一个完整
   闭合 4h bar 边界）、gap 只记录不修补、latest ts 不得超过 closed cutoff。
6. **测量管线与成本语义**：`_edge_stats` / `compute_measured_edge`
   （`src/sigforge/layer7_evolution/alpha/evidence_pipeline.py:294/326`）；
   `PRODUCTION_CONSERVATIVE_TCA_BPS = 17.0`（CONSERVATIVE_MODEL，非
   truth；`src/sigforge/application/cost_semantics.py`）。
7. **H03 实测工件结构先例**（`docs/research/H03-SOL-1H-V1/first-run/`）：
   dataset(bars.jsonl+manifest)/replay_manifest/measurement/observations/
   directional_claim/{long,short}/measurement+qualification/evidence/
   alpha_evidence+evidence_identity/registry/hypothesis_mappings/research_runs。
8. **H03 历史结果**：INSUFFICIENT，net ≈ -11.719 bps，HISTORICAL ONLY，
   受保护不可重跑或改口径。H04 起点不继承任何 H03 参数或资格。

## 2. 研究问题（RECOMMENDED-PROPOSAL，措辞待人类批准）

在预先定义的 high_volatility regime 中，4h closed candles 上的波动率扩张
事件是否预示后续可测量、方向一致、可复现的定向突破收益？LONG 与 SHORT
独立考察（若人类批准双向）。

非目标（沿用 H03 v1 边界，EVIDENCE-BACKED 先例）：production strategy、
execution proof、profitability guarantee、certification proof、production
authorization、TradeIntent、OMS、订单。

## 3. 波动率定义、估计窗口与参数

- **估计量** `RECOMMENDED-PROPOSAL`：滚动窗口 W 内 4h close-to-close
  log/simple 收益的标准差（`vol[t] = std(returns[t-W+1 .. t])`），全部仅用
  `data[:t]`（PIT）。理由：可复现、可校验、与既有 indicators 语义兼容；
  不采纳 RegimeEngineV3 的 sigmoid nowcast 作为测量期定义。
- **扩张事件谓词** `RECOMMENDED-PROPOSAL`：`vol[t] >= k * vol_ref[t]`，
  其中 `vol_ref[t]` 为再往前一个更长的 PIT 参考窗中位数（避免单点尖峰）。
- **W、参考窗长度、k 的具体数值**：`HUMAN-DECISION-REQUIRED`。
  H03 的任何参数（如 25 bar / 0.02 阈值）不复制为 H04 定义。
- **数据不足**：不足 W+1 个 closes → 该 ts 无 vol 值，事件不产生，
  NO LABEL，禁止 clamp/fallback（H03 修正案先例，EVIDENCE-BACKED）。

## 4. 突破事件定义与方向判定

`RECOMMENDED-PROPOSAL`：

```text
expansion(t) = vol[t] >= k * vol_ref[t]            (PIT, §3)
range_hi(t)  = max(high[t-N+1 .. t-1])             (PIT 窗口，不含 t)
range_lo(t)  = min(low[t-N+1 .. t-1])
LONG event   = expansion(t) AND close[t] > range_hi(t)
SHORT event  = expansion(t) AND close[t] < range_lo(t)
```

- N（突破回看窗）与是否需要 t-1 预确认：`HUMAN-DECISION-REQUIRED`。
- LONG/SHORT 独立事件集、独立测量、独立 evidence 身份；禁止合并或
  符号翻转替代（H03 v1 先例，EVIDENCE-BACKED）。同一 bar 只允许进入
  一个方向子集（上式结构上互斥）；若人类选择其他事件定义，互斥性
  必须显式裁决：`HUMAN-DECISION-REQUIRED`。
- 注册项 `expected_direction=long` 仅为 registry 上下文；H03 先例中
  "Human BOTH prevails"。H04 方向范围（仅 LONG vs LONG+SHORT）：
  `HUMAN-DECISION-REQUIRED`。

## 5. event index / signal_ts / label_ts / entry_ts / forward / horizon

沿用 H03 v1 结构语义（结构 EVIDENCE-BACKED；参数 RECOMMENDED）：

- **event index**：满足 §4 事件谓词的 4h bar 索引 t（event semantics，
  非 state；state 标签历史不可复用——H03 先例）。
- **signal_ts** = 事件 bar 的 open-ms（OHLCV 约定，H03 同款）。
- **label_ts** = 同一 cutoff，label(ts) = f(data[:ts])；regime、vol、
  突破窗全部不得使用未来数据。
- **entry_ts** = signal bar 之后的第一个可用 4h bar；forward 自 entry_ts
  起算，禁止含 signal bar 内收益（H03 v1 冻结语义，EVIDENCE-BACKED）。
- **horizon** = H 个 4h bars 的测量窗。H 具体值
  `HUMAN-DECISION-REQUIRED`（建议区间 3–12 bars 供评估，仅为提案）。
  horizon ≠ production holding period ≠ 持仓期 ≠ 交易建议。
- **OOS 样本** = 事件样本按预冻结训练/OOS 边界划分后落在 OOS 窗内的
  事件，每个样本携带 (ts, direction, signal, label, forward_return,
  regime)（对齐既有 OOS 点语义，EVIDENCE-BACKED 结构）。

## 6. 4h closed-candle 要求数据合同（EVIDENCE-BACKED，来自 req-h04-direct-v1）

- 只允许 venue-public 有序 4h klines，closed-candle 政策：任何未完整
  闭合的 bar 不得进入 dataset；采集时 latest ts ≤ closed_bar_cutoff。
- provider 钉死 `ccxt_ohlcv`；synthetic/static 源 fail closed。
- sealed + manifest 必需；byte identity 必需；monotonic ordering 必需；
  gaps **不容忍**：发现 gap 即失败，禁止修补/插值（与 phase13
  "gaps are recorded, never patched" 语义一致）。
- provenance + replay semantics 必需。
- dataset_ref 约定沿用既有字符串格式，H04 需使用反映 4h 的新 ref
  （具体 symbol/venue/窗口由人类批准后写入，见 §10 D1）。

## 7. Regime 语义（H04 intent = high_volatility）

- **事实**：registry effective_regime=`high_volatility`；引擎阈值
  0.035 与 sigmoid nowcast 是 market-state 评分，不是测量期标签定义。
- `RECOMMENDED-PROPOSAL`：与 H03 修正案同构——为 H04 定义一个通用严格
  PIT `high_volatility` 谓词（参数化 lookback/threshold），直接消费 §3
  的 vol 估计量：`high_vol(t) iff vol[t] > θ`；不足 W+1 closes →
  NO LABEL；测量期标签源禁止使用 `RegimeEngineV3.assess`。
- **θ 的值、regime 切片时机**（事件定义内含 vs 事件资格过滤）：
  `HUMAN-DECISION-REQUIRED`。
- 若 vol 估计量与 regime 谓词共用量纲，需在预注册中显式声明两者关系，
  防止循环定义：`UNRESOLVED`（草案层面无法替人类固定）。

## 8. 训练 / OOS 边界与数据泄漏风险

- **边界** `RECOMMENDED-PROPOSAL`：显式 `[start, end)` 日期窗；OOS 窗
  严格位于训练窗之后；所有参数（W、N、k、θ、H、方向范围、阈值）在
  OOS 测量前冻结（LOCK/pre-registration 先例，H03-SOL-1H-V1 结构
  EVIDENCE-BACKED）。具体日期与划分：`HUMAN-DECISION-REQUIRED`。
- **已识别泄漏风险**（每条都必须在实现验证中覆盖）：
  1. vol/regime/突破窗使用未来 candle（PIT 违例）；
  2. forward 起点含 signal bar 内收益（entry 语义违例）；
  3. 在 OOS 上选择或调整参数（多重比较泄漏）；
  4. horizon 重叠导致的自相关低估 se（H04 4h 事件稀疏，重叠概率低于
     1h，但必须显式检查而非假设）；
  5. gap 修补或静默填充（违反 gaps_tolerated=false）；
  6. regime 标签未来回填（annotate 机制明确禁止 fallback，EVIDENCE-BACKED）。

## 9. 测量输出、失败条件与证据可追溯性

- **输出结构** `RECOMMENDED-PROPOSAL`（对齐 H03 工件结构，§1.7）：
  按 LONG/SHORT 独立输出 measurement（OOS 观测 + edge 统计）、
  qualification、evidence + evidence_identity；dataset/replay/registry/
  research_run 工件同构。edge 统计沿用 `_edge_stats`（mean-cost，
  CI=edge±1.96se）→ `compute_measured_edge`。
- **成本模型**：研究测量沿用 `PRODUCTION_CONSERVATIVE_TCA_BPS=17.0`
  （CONSERVATIVE_MODEL，非 truth）。4h 交易频率下 17 bps 是否仍为
  正确保守口径：`HUMAN-DECISION-REQUIRED`（不得静默沿用）。
- **失败条件**（fail-closed，先例 EVIDENCE-BACKED）：
  - 数据 gap / byte identity / monotonic / seal 校验失败 → 整个测量失败，
    不产出 Evidence；
  - 不足估计窗 → 无事件/无标签，绝不 clamp；
  - OOS 有效样本数低于预注册下限 → `INSUFFICIENT`，不降门槛；
  - 结果不足时诚实输出 `INSUFFICIENT`，禁止合成 PASS。
- **样本量下限的具体值**：registry invalidation 提到 200+ samples，但
  H03 先例明确 registry invalidation_condition 不得机械复制，须在研究
  单元预注册中独立决定：`HUMAN-DECISION-REQUIRED`。

## 10. 最小人类决策清单

| # | 决策 | 状态 |
|---|------|------|
| D1 | 资产/symbol/venue/market、窗口日期（req-h04-direct-v1 未钉死 symbol） | HUMAN-DECISION-REQUIRED |
| D2 | vol 估计量参数：W、参考窗、k（§3） | HUMAN-DECISION-REQUIRED |
| D3 | 突破定义：N、预确认规则、方向范围 LONG vs LONG+SHORT（§4） | HUMAN-DECISION-REQUIRED |
| D4 | horizon H bars（§5） | HUMAN-DECISION-REQUIRED |
| D5 | high_volatility 谓词 θ 与 regime 切片时机（§7） | HUMAN-DECISION-REQUIRED |
| D6 | 研究身份路径：沿用 H03-SOL 先例创建新合法 research unit（推荐，如 `H04-<SYM>-4H-V1`）vs 现行 requirement 的 `H04-direct-no-unit` 引用 | HUMAN-DECISION-REQUIRED（存在未裁决张力，见下） |
| D7 | 17 bps 成本口径在 4h 上的适用性（§9） | HUMAN-DECISION-REQUIRED |
| D8 | 每方向最小样本量与失败阈值（进预注册，非本草案） | HUMAN-DECISION-REQUIRED |
| D9 | Gate 1 启动授权（见 §11） | HUMAN-DECISION-REQUIRED |

**D6 张力说明**：req-h04-direct-v1 使用 `research_unit_ref=H04-direct-no-unit`；
H03-SOL-1H-V1 预注册明确将 `H03-direct-no-unit` 列为 forbidden 并采用
"新合法 Unit + 新 Requirement" 路线。该禁令文本是 H03 特定的；admission
contract 本身未全局禁止 direct-no-unit（已核验，无匹配）。H04 应走哪条
身份路径是语义决策，本草案不得替人类裁定，标记 `UNRESOLVED` 待 D6。

## 11. Gate 1 / Gate 2 边界

- **Gate 1（measurement 实现与离线验证，需 D9 批准后启动）**：
  - 范围：实现 §3–§7、§9 的通用 H04 测量能力（通用谓词/事件/OOS 语义，
    禁 H04-specific patch 于通用机制），定向测试（PIT 无泄漏、entry
    语义、fail-closed、方向独立性、样本语义），调用方与合同核验。
  - 明确禁止：外部 CCXT 采集、Dataset manifest 生成、ResearchRun、
    Evidence/Claim/Qualification 创建、任何生产路径触碰。
  - 出口判据：实现 + 定向测试绿 + diff 审查；不产生任何研究资格。
- **Gate 2（隔离 CCXT 研究运行，另行单独批准，不因 Gate 1 自动获得）**：
  - 范围：真实 venue API 采集 4h closed candles（sealed/byte-identity/
    monotonic/gap fail-closed），按获批 research unit 执行一次 ResearchRun
    至测量与 Evidence。
  - 前置：D1–D8 全部落定、数据与窗口就绪、人类批准。
  - 两个 Gate 的终点都止于 Research 主线；均不授予 production
    authorization、TradeIntent、下单权限。

## 12. 本草案溯源

```text
CREATED_AT_HEAD = 139eef6ea6acc46680540503c587b11ab99b99c9 (master)
ARTIFACT = docs/planning/h04-measurement-spec-v1-draft-2026-10-10.md
CODE DIFF = none
CONTRACT DIFF = none
FROZEN HISTORY = untouched
RESEARCH RUNS = none created
DATA COLLECTION = none executed
NEXT GATE = HUMAN DECISIONS D1–D9, then Gate 1 authorization
```

本文件为 DRAFT：所有 `RECOMMENDED-PROPOSAL` 在人类批准前不构成任何
合同语义；`HUMAN-DECISION-REQUIRED` / `UNRESOLVED` 项不得被实现隐式
固定。
