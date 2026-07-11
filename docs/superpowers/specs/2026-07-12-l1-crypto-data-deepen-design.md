# SigForge L1 Crypto 数据加深设计（方案 2：A→B→C）

**日期:** 2026-07-12  
**状态:** 已实现  
**前置:** DataHub / DerivativesStack / free onchain / DefiLlama 已落地；五线 ①纸交易 ②OpsGate 已完成  
**用户确认:** 范围 A+B+C；顺序 A→B→C；无 Key 也要有降级信号（B）；方案 2（分层加深，不做 Factor Lab 门禁）

---

## 1. 背景与目标

L1 已有 11 个 DataKind 与 DataHub Producer。相对高价值 crypto 输入仍有空洞：

| 缺口 | 现状 |
|------|------|
| 清算 | Coinglass 需 Key；无 Key 时清算多为 null（仅有 LS 比等） |
| ETF 流 | L4 消费 `etf_flow_24h_usd`，生产仍可能走 **Static** 假数据 |
| 稳定币 | Llama 有 mcap / 7d%；缺更短窗「流」代理 |
| Netflow | CryptoQuant 需 Key；否则代理弱 / 易 null |

**目标：** 在现有字段契约上按 **A 清算 → B ETF/稳定币 → C netflow** 加深；有 Key 用真源，无 Key 用降级信号并标记 `degraded`。

**非目标：** 新建大型 DataKind 体系、Factor Lab walkforward 合入门禁（原方案 3）、期权 IV、多所清算全量、改 AnalyzeService 主控流。

### 成功标准

1. **A：** 无 Coinglass Key 时 `liquidation_heatmap_bias`（或等价定位信号）仍可用；有 Key（mock）时 `liquidation_*` 有值  
2. **B：** 生产路径 `etf_flow_24h_usd` 不再默认 Static 随机；稳定币短窗/代理字段可测  
3. **C：** 无 CryptoQuant 时 netflow 代理 + `degraded`；有 Key（mock）时 source 标明真源  
4. Hub / DerivativesStack / onchain merge 回归绿  
5. L4 既有字段仍可解析  

---

## 2. 架构

```mermaid
flowchart TB
  subgraph PhaseA["期 A 清算"]
    CG[Coinglass]
    FB1[Binance LS / 启发式]
    Der[derivatives liquidations]
  end
  subgraph PhaseB["期 B 资金流"]
    ETF[ETF 真源]
    ST[稳定币短窗/代理]
    Der2[etf_flow_24h_usd]
    Defi[defi stable metrics]
  end
  subgraph PhaseC["期 C netflow"]
    CQ[CryptoQuant]
    FB3[mempool/etherscan/derived]
    On[onchain + quality]
  end
  Hub[DataHub + TTL]
  L24[L2/L4 消费者]

  CG --> Der
  FB1 --> Der
  ETF --> Der2
  ST --> Defi
  CQ --> On
  FB3 --> On
  Der --> Hub
  Der2 --> Hub
  Defi --> Hub
  On --> Hub
  Hub --> L24
```

| 原则 | 落法 |
|------|------|
| 有 Key | 真源覆盖 |
| 无 Key | 降级 + `status/degraded` + source 可观测 |
| 分期合入 | 实现 A→B→C 三批；一份规格 |
| 复用 | `SourceProducer`、`DerivativesStack`、onchain merge、DefiLlama |

---

## 3. 三期字段契约与降级

统一：payload 含 `source`、`status`（`ok|partial|degraded|fetch_failed`）；`metadata.sources` 可追踪。

### 期 A — 清算 / 衍生品定位

| 字段 | 有 Coinglass | 无 Key |
|------|--------------|--------|
| `liquidation_24h_usd` / long / short | Coinglass | 尽力公开；否则 null |
| `liquidation_heatmap_bias` | 清算拆分或 API | `derive_liquidation_heatmap_bias` + Binance LS（已有链路强化） |
| `long_short_ratio` / taker | CG 或 Binance | Binance 公开 |

重点：无 Key 也有可用 **定位信号**；有 Key 真清算覆盖；L4/Factor 可读。

### 期 B — ETF + 稳定币

| 字段 | 目标 | 降级 |
|------|------|------|
| `etf_flow_24h_usd` | 单一可维护公开源（实现时选定） | 非 Static 的规则代理 + `degraded`；**生产禁用 Static 随机** |
| `stablecoin_mcap_usd` / `change_7d_pct` | DefiLlama（保持） | 保持 |
| 短窗代理（如 `stablecoin_change_24h_pct` 或 `stablecoin_flow_proxy`） | Llama 历史/折算 | 7d→日均代理 + `degraded` |

重点：替换生产 Static ETF。

### 期 C — Netflow 质量

| 字段 | 有 CryptoQuant | 无 Key |
|------|----------------|--------|
| `exchange_netflow_proxy` 等 | 真净流 | mempool 手续费压力 / whale 有符号代理 + `degraded`；无方向信号时 `unavailable` |

重点：少全 null；消费者可区分真/代理。

### 配置示意

```yaml
data_providers:
  derivatives_extra_enabled: true
  coinglass_enabled: true
  defi_enabled: true
  etf_flow:
    enabled: true
    provider: auto   # 禁止默认 static
  # onchain providers 保持；prefer cryptoquant when keyed
```

---

## 4. 数据流与错误

```
DataQuery → Source(s) / merge → cache → Snapshot 字段
  → metadata.sources[kind]
  → L2/L4 只读
```

| 情况 | 行为 |
|------|------|
| 真源失败 | 降级链；partial/degraded |
| 全失败 | 字段 null + errors；不崩 snapshot |
| Static ETF | 生产默认关 |
| 缺 Key | 非配置致命错误；降级 + 日志 |

---

## 5. 测试计划

1. A：无 Key → bias 可用；mock Key → liquidation_*  
2. B：etf 非 static；稳定币字段回归 + 短窗代理  
3. C：无 CQ → proxy+degraded；mock CQ → 真源标记  
4. DerivativesStack / onchain / Hub 回归  
5. L4 schema 字段兼容  

---

## 6. 实现分期

| 步 | 内容 |
|----|------|
| 1 | 期 A 清算降级强化 + 测试 |
| 2 | 期 B ETF 真源 + 稳定币短窗 |
| 3 | 期 C netflow 质量 |
| 4 | yaml/doctor 可观测 + 规格已实现 |

每期可独立合并。

---

## 7. 风险

- ETF 公开源可能改版/封爬 → provider 可切换 + 强 degraded 降级  
- 降级信号勿伪装成高精度真源 → 必须打标  
- 三期范围大 → 严格按 A→B→C 合入，避免一 PR 塞满  

---

## 8. 五线位置

① 纸交易 UX、② OpsGate 已完成。本规格为 **③**。其后：④ Workflow 真值对照、⑤ JSON Agent/Tool 增强。

---

## 9. 审批记录

| 项 | 确认 |
|----|------|
| A+B+C；顺序 A→B→C；降级策略 B | 用户 |
| 方案 2（非 Factor 门禁） | 用户 |
| §1 架构 | 可以 |
| §2 字段 / 降级 | 可以 |
| §3 数据流 / 测试 / 分期 | 可以 |
