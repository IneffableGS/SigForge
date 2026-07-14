# SigForge Data Gate / 开仓数据质量门禁设计（方案 2）

**日期:** 2026-07-14  
**状态:** 待实现  
**前置:** L1 `assess_data_quality` 单分加权；`layer_health` 单阈 + forbidden statuses；用户已确认模式分层与 degrade 策略  
**用户确认:** 范围 C（paper/testnet/live 分层）+ 降级 B（paper 警告；testnet 缩仓可开；live 禁开）+ 路径 B（analyze 可降级出建议；仅 trade 开仓强制）+ 架构方案 2（双层分 + 硬规则）

---

## 1. 背景与目标

现状：`quality.py` 用 11 块权重算出单一 `score`（0–100），`layer_health.min_data_quality_score`（常 70/80）一刀切。问题：

- 「现货/vision K 线兜底 + funding 451」与「主源永续齐全」可能落在同一分数带，无法表达可信差异
- `optional_data_fields` 可吞掉 OI 失败，开仓门禁语义不清
- 常驻 `watch`/`analyze` 与 `trade` 共用过严/过松的同一失败模式
- preflight 曾与配置阈值冲突（已另修配置地板）；运行时仍缺结构化 verdict

**目标：** 引入 **Data Gate**：Core Integrity + Context Richness 双层分，硬规则输出 `allow|degrade|block`，按模式与路径应用；开仓可缩仓/降置信；分析可持续给建议。

**非目标：** 修复网络 451 本身；重写 ops-gate / alpha 样本门槛；方案 3 纯规则 DSL；改 Freqtrade 策略代码。

### 成功标准

1. Snapshot 评估产出 `core_score`、`context_score`、`legacy_score`、blocks、source_tier
2. `OpenDataVerdict` 含 `verdict`、`reasons`、`size_mult`、`confidence_cap`、`mode`、`path`
3. 矩阵行为符合 §4：451+funding 失败 → testnet degrade、live block；spot fallback → 同；双失败 → testnet/live block
4. analyze/watch：`degrade` 仍出多空建议并标注；trade 开仓尊重 verdict
5. 平仓类 intent 不应用开仓硬规则
6. 旧 `data_quality.score` 兼容为 `legacy_score`；相关单测与回归绿

---

## 2. 架构

```mermaid
flowchart LR
  snap[MarketSnapshot] --> assess[assess_data_quality_v2]
  assess --> core[CoreIntegrity]
  assess --> ctx[ContextRichness]
  assess --> facts[Facts_451_fallback]
  core --> gate[evaluate_data_gate]
  ctx --> gate
  facts --> gate
  gate --> verdict[OpenDataVerdict]
  verdict --> analyzePath[analyze_watch]
  verdict --> tradePath[trade_open_only]
```

| 组件 | 职责 |
|------|------|
| `quality.py`（扩展） | 块状态、Core/Context 权重分、`ohlcv_source_tier`、`legacy_score` |
| `application/data_gate.py`（新建） | 硬规则 + 模式底线 → verdict 与执行系数 |
| `layer_health.py` / `decision_pipeline.py` | L1 调用 data_gate；区分 `path=analyze|trade_open` |
| trade / L5 | `block` 拒开仓；`degrade` 写入 intent metadata；平仓跳过 |
| 报告 / brief / UI | 展示 core/ctx/verdict/reasons |

**与 OpsGate 正交：** OpsGate 管样本/soak/gap；Data Gate 管本笔行情可信。Live 正常开仓需两者都放行（另加既有 preflight 静态项）。

**与 preflight：** preflight 只做无 snapshot 的静态体检；**不**用 Core 运行时分冒充通过。

---

## 3. Verdict 语义

| Verdict | 含义 | analyze / watch | trade 新开仓 |
|---------|------|-----------------|--------------|
| `allow` | 主路径可信 | 正常建议 | 正常开仓 |
| `degrade` | 打折可用 | **仍出**建议并标注降级 | paper：警告可开；testnet：缩仓+置信上限可开；**live：视为不可开仓（同 block）** |
| `block` | 致命 | 可出「数据不可用」类提示，禁止伪装高置信 | 全模式禁开新仓 |

平仓 / stop_loss / take_profit：**不跑开仓硬规则**。

原因码（枚举，实现时固定）：

- `CORE_BELOW_FLOOR`
- `HTTP_451_OR_GEO`
- `FUNDING_FETCH_FAILED`
- `OI_FETCH_FAILED`
- `FUNDING_AND_OI_FAILED`
- `OHLCV_SPOT_FALLBACK`
- `OHLCV_EMPTY`
- `PLACEHOLDER_DATA`
- `CONTEXT_THIN`

---

## 4. 计分

### 4.1 字段状态分（沿用并统一）

| 状态 | 分 |
|------|-----|
| available | 100 |
| partial | 75 |
| fallback | 65 |
| stale | 50 |
| missing | 35 |
| fetch_failed | 25 |
| placeholder | 20 |

### 4.2 Core Integrity（开仓可信，权重归一）

| 项 | 权重 |
|----|------|
| ohlcv | 40% |
| funding | 25% |
| open_interest | 20% |
| ohlcv_source_tier | 15% |

`ohlcv_source_tier`（按 source id / 链路判定，不与 ohlcv 状态分混用同一字段）：

| 档位 | 分 |
|------|-----|
| 主网永续官方 klines | 100 |
| 其他交易所永续兜底 | 75 |
| 现货 / vision 镜像兜底 | 45 |
| static / 未知 | 20 |

Core = 加权平均上述四项（ohlcv/funding/OI 用状态分；tier 用档位分）。

### 4.3 Context Richness（辅证厚度）

| 项 | 权重 |
|----|------|
| orderbook | 25% |
| orderflow | 20% |
| derivatives | 15% |
| onchain | 15% |
| news | 10% |
| social | 5% |
| defi | 5% |
| macro | 5% |

Context 过低单独产生 `CONTEXT_THIN`，倾向 degrade，**不可单独把 live 判为 allow**。

### 4.4 兼容分

```
legacy_score = round(0.7 * core_score + 0.3 * context_score)
```

`metadata.data_quality.score` = `legacy_score`。门禁**不以** legacy 单独硬切。

### 4.5 模式 Core 底线（trade 开仓）

| 模式 | Core 最低 | Context 建议线（低于则 CONTEXT_THIN） |
|------|-----------|--------------------------------------|
| paper | 55 | 40 |
| testnet | 70 | 50 |
| live | 85 | 60 |

**合理运营解读：**

- Core ≥ 85：适合严肃开仓（live 目标）
- Core 70–84：仅 testnet degrade soak
- Core &lt; 70：不适再当作可靠开仓信号

---

## 5. 硬规则与判定顺序

顺序：

1. 硬规则（可直接 block 或强制 degrade）
2. Core vs 模式底线 → allow / degrade / block
3. Context 过薄 → 最多把 allow 降为 degrade

### 5.1 硬规则表

| ID | 条件 | paper | testnet 开仓 | live 开仓 | analyze |
|----|------|-------|--------------|-----------|---------|
| `PLACEHOLDER_DATA` | required 字段 placeholder | block | block | block | 禁止高置信措辞 |
| `OHLCV_EMPTY` | 无 K 线或 &lt; min_bars | block | block | block | 不可用 |
| `HTTP_451_OR_GEO` | 451/geo 且 funding 或 OI 失败 | degrade | degrade | **block** | 可建议，强制低置信 |
| `FUNDING_AND_OI_FAILED` | 二者皆 fetch_failed | degrade | **block** | **block** | 仅价格技术提示 |
| `FUNDING_FAILED` | 仅 funding 失败（无 451 叠加时） | paper_warn | degrade | **block** | 可建议 |
| `OI_FAILED` | 仅 OI 失败 | paper_warn | degrade（轻） | **block**（live 开仓） | 可建议 |
| `OHLCV_SPOT_FALLBACK` | 现货/vision K 线 | paper_warn | degrade | **block** | 标注非永续 K |
| `CORE_BELOW_FLOOR` | Core < 模式底线 | paper_warn | block | block | 分析+警告 |
| `CONTEXT_THIN` | Context < 建议线 | ignore | degrade | **block**（live 开仓） | 降置信展示 |

表中 **`paper_warn`** = verdict 仍为 `allow`，但 `reasons` 必填并在报告中展示（不缩仓）。**`ignore`** = 不改变 verdict。live 上凡表列为 degrade 或 block 的开仓路径，最终均不得新开仓（与 §3 一致）。

`optional_data_fields` **不再静默吞掉**开仓相关失败；OI 等失败走本表档位。

多条命中：verdict 取最严（block > degrade > allow）；执行系数取最严。

---

## 6. degrade 执行系数（仅 trade 开仓）

写入 intent / approval metadata：

| 触发 | size_mult | confidence_cap |
|------|-----------|----------------|
| `OHLCV_SPOT_FALLBACK` | 0.5 | min(决策, 0.55) |
| `HTTP_451_OR_GEO` 或单边 funding 失败 | 0.5 | 0.50 |
| 仅 `OI_FAILED` | 0.75 | 0.60 |
| 仅 `CONTEXT_THIN` 且 Core 够 | 0.75 | 0.65 |
| 多条 | min(size_mult), min(cap) | |

`allow`：`size_mult=1.0`，不改 cap。  
`block`：不建开仓审批、不写开仓 bridge intent。  
live + `degrade`：按 §3 等同禁开新仓。

可观测示例：

```text
data_gate: verdict=degrade core=72 ctx=58
reasons=[OHLCV_SPOT_FALLBACK, FUNDING_FAILED]
size_mult=0.5 confidence_cap=0.50 mode=testnet path=trade_open
```

---

## 7. 配置

在 `config/sigforge.yaml` 增加 `data_gate`（defaults 写进 settings）：

```yaml
data_gate:
  enabled: true
  legacy_blend: [0.7, 0.3]   # core, context
  floors:
    paper:   { core: 55, context: 40 }
    testnet: { core: 70, context: 50 }
    live:    { core: 85, context: 60 }
  degrade:
    spot_fallback: { size_mult: 0.5, confidence_cap: 0.55 }
    geo_or_funding: { size_mult: 0.5, confidence_cap: 0.50 }
    oi_only: { size_mult: 0.75, confidence_cap: 0.60 }
    context_thin: { size_mult: 0.75, confidence_cap: 0.65 }
```

迁移：`layer_health.min_data_quality_score` 在过渡期可映射告警到 testnet core floor；门禁以 `data_gate` 为准。`ops_gate.force_open` 不绕过 Data Gate 的 live `block`（可选后续加显式 `data_gate.force_open`，**本轮不做**）。

---

## 8. 文件地图

| 文件 | 动作 |
|------|------|
| `src/sigforge/layer1_data/quality.py` | 扩展双层分与 source_tier |
| `src/sigforge/application/data_gate.py` | 新建 verdict 引擎 |
| `src/sigforge/core/config/settings.py` | `DataGateSettings` |
| `config/sigforge.yaml` | `data_gate` 默认 |
| `src/sigforge/application/layer_health.py` | L1 接入 |
| `src/sigforge/application/decision_pipeline.py` / trade | path 分流 |
| `src/sigforge/layer4_decision/reports/*` | 展示 |
| `tests/test_data_quality*.py` / `tests/test_data_gate.py` | 新建/扩展 |

---

## 9. 测试计划

1. 权重与 `legacy_score` 合成单测  
2. 矩阵：451+funding × {paper,testnet,live} × {analyze,trade_open}  
3. spot fallback → testnet degrade `size_mult=0.5`；live block  
4. funding+OI 双失败 → testnet/live block  
5. Context 低、Core 高 → testnet degrade，非误 block  
6. 平仓绕过开仓硬规则  
7. 旧调用方仍可读 `score`

---

## 10. 实现顺序（摘要）

1. 扩展 quality 双层分（行为可测、门禁未切）  
2. 实现 `data_gate.evaluate` + 配置  
3. 接入 analyze vs trade_open  
4. degrade 写 intent metadata + 报告字段  
5. 回归与 docs/ops 一句交叉引用  

详细任务拆解在用户批准本 spec 后由 `writing-plans` 产出。
