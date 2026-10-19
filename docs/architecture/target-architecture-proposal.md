# SigForge 目标系统架构设计方案 (Target Architecture Proposal)
> PROVENANCE: imported from origin/master (commit 4932b6b) on 2026-10-20 as reference material per approved integration plan. Local implementation remains authoritative; the remote TS/Bun server stack described here was NOT adopted.


> **设计基准**：基于 2026-10-18 全局架构审查事实  
> **指导思想**：真实性优先、可解释性优先、治理边界不可越过、分层单向依赖、增量平滑演进  
> **设计目标**：构建端到端可验证的“行情摄取 → 因子挖掘 → 模型预测 → 独立 Symbol 决策 → 严格政策门控 → OMS 执行 → 真实执行账本”闭环系统。

---

## 目录

1. [当前架构 vs 目标架构全景图](#1-当前架构-vs-目标架构全景图)
2. [分层职责划分与权威状态来源（Single Source of Truth）](#2-分层职责划分与权威状态来源single-source-of-truth)
3. [核心接口与数据契约统一规范（Spine Contracts）](#3-核心接口与数据契约统一规范spine-contracts)
4. [模型、策略与治理的清晰边界](#4-模型策略与治理的清晰边界)
5. [Binance 全市场候选池与精确数据链架构](#5-binance-全市场候选池与精确数据链架构)
6. [Binance 精度防护引擎（Decimal Precision Engine）](#6-binance-精度防护引擎decimal-precision-engine)
7. [统一通知系统架构（Email & 飞书机器人）](#7-统一通知系统架构email--飞书机器人)
8. [前端高密度全新信息架构（5 大专业工作台）](#8-前端高密度全新信息架构5-大专业工作台)
9. [平滑增量迁移策略与回滚机制](#9-平滑增量迁移策略与回滚机制)

---

## 1. 当前架构 vs 目标架构全景图

### 1.1 当前架构（As-Is）缺陷拓扑

```mermaid
graph TD
    subgraph Frontend["前端 (React SPA)"]
        UI_Tabs["9 个平铺 Tab (信息分散割裂)"]
        Context["SigForgeContext (庞大状态单例)"]
        Mock_Cognition["runAnalysis() 伪流水线 (setTimeout + Math.random)"]
        Mock_Council["Decision Council (固定加权求和)"]
        Fake_Data["DEFAULT_SNAPSHOTS (静默伪造假数据)"]
        UI_Order["Direct Order Button"]
    end

    subgraph Backend_Services["后端领域服务 (Node.js)"]
        ResearchSvc["ResearchService (静态三币种)"]
        GovSvc["GovernanceService (C07/C08/D8 内存门禁)"]
        SimSvc["SimulationService (受控模拟)"]
        LedgerSvc["PersistentLedgerService (.sigforge-wal.log)"]
        BinanceSvc["BinanceService (REST 直连 fapi)"]
    end

    subgraph Exchange["Binance Futures"]
        FAPI["fapi.binance.com"]
    end

    %% 严重架构缺陷流
    UI_Order -->|"/api/binance/order (致命绕过!)"| BinanceSvc
    BinanceSvc -->|硬编码精度提交| FAPI
    GovSvc -.->|"真实门禁被孤立 (仅测试调用)"| SimSvc
    Context --> Mock_Cognition
    Mock_Cognition --> Mock_Council
```

**As-Is 架构核心缺陷**：
1. 真实执行路径绕过治理面；
2. 认知面（L1–L4）缺乏后端真实实现，依赖前端随机数；
3. 缺失 Binance `exchangeInfo` 元数据，订单步长与精度硬编码；
4. 前端状态与后端账本双轨运行，数据不一致。

---

### 1.2 目标架构（To-Be）设计拓扑

```mermaid
graph TD
    subgraph DataPlane["1. 数据平面 (Data & Market Ingestion Plane)"]
        BncMeta["BinanceMetadataRegistry\n(全市场 exchangeInfo, 动态过滤器)"]
        RestPoller["REST Snapshot Feed\n(Klines, Funding, OI, 24h Ticker)"]
        WSFeed["WebSocket Stream Manager\n(Depth, BBO, Aggregate Trades, 断线重连)"]
        DataSanitizer["Data Quality & PIT Guard\n(时序对齐, 零未来函数, 新鲜度探针)"]
    end

    subgraph CognitionPlane["2. 认知与预测平面 (Cognition Plane)"]
        L1_FactorEngine["L1 Feature & Factor Lab\n(86 微观因子, 资金流, CVD, 现货合约基差)"]
        L2_Predictor["L2 Foundation Forecast Engine\n(Kronos TSFM / Chronos-Bolt / 统计基线)"]
        L3_Scenario["L3 Market Regime Classifier\n(Trending, Ranging, High Vol, Event Risk)"]
        L4_Council["L4 Autonomous Council Arbiter\n(4 席位独立特征输入, 置信度校准, 拒绝权)"]
    end

    subgraph PolicyPlane["3. 策略与治理平面 (Policy & Governance Plane - Frozen Zone)"]
        StratFormulator["Strategy Decision Engine\n(针对每个 Symbol 生成 StrategyDecision)"]
        IntentMapper["TradeIntent Generator\n(密码学绑定快照指纹与决策证据)"]
        PortEngine["PortfolioEngine (Hard Sizing Truth)\n(8% 资产硬顶, 5000U 名义硬顶, 最大 3 仓位)"]
        Gate_C07["C07 Provenance & Admission Gate"]
        Gate_C08["C08 / D8 Fail-Closed 8-Predicate Gate\n(必须持有有效 D7 授权)"]
        HITL_Token["HITL Single-Winner Token Gate\n(人工审批确认, 600s 过期, 滑点防漂移)"]
    end

    subgraph ExecutionPlane["4. 真实执行平面 (Execution & OMS Plane)"]
        PrecisionEngine["DecimalPrecisionEngine\n(tickSize/stepSize 十进制合法化, 严格 Round-Down)"]
        OMSEngine["OMS State Machine\n(NEW -> FILLED -> POSITION -> PnL -> STOP)"]
        ExecutionBridge["Unified Execution Bridge\n(Paper / Demo / Mainnet 统一调度)"]
        WAL_Ledger["Append-Only WAL Ledger\n(带 Checksum 严格防并发防重放)"]
    end

    subgraph EvolutionPlane["5. 进化与反馈平面 (Evolution & Learning Plane)"]
        ExecTruth["ExecutionTruth (真实成交回报与滑点费率)"]
        EconSample["EconomicSample (Net = Gross - Friction)"]
        Scorecard["AlphaScorecard (ADR-0514 Gate: >=22 bps, N>=50)"]
        DecayMonitor["Alpha Decay & PSI Drift Monitor\n(自动降级熔断)"]
    end

    subgraph CrossCutting["6. 横切基础设施 (Cross-Cutting Infrastructure)"]
        UnifiedCLI["Unified CLI ('sf' 极简入口)"]
        NotifyEngine["Notification Engine\n(Email SMTP + 飞书 Webhook, 规则路由)"]
        AuditBus["Cryptographic Audit Trail\n(全生命周期不可篡改审计追踪)"]
    end

    %% 主业务闭环连线
    BncMeta --> DataSanitizer
    RestPoller --> DataSanitizer
    WSFeed --> DataSanitizer
    DataSanitizer --> L1_FactorEngine
    L1_FactorEngine --> L2_Predictor
    L1_FactorEngine --> L3_Scenario
    L2_Predictor --> L4_Council
    L3_Scenario --> L4_Council
    L4_Council --> StratFormulator
    StratFormulator --> IntentMapper
    IntentMapper --> PortEngine
    PortEngine --> Gate_C07
    Gate_C07 --> Gate_C08
    Gate_C08 --> HITL_Token
    HITL_Token --> PrecisionEngine
    PrecisionEngine --> ExecutionBridge
    ExecutionBridge --> OMSEngine
    OMSEngine --> WAL_Ledger
    ExecutionBridge --> ExecTruth
    ExecTruth --> EconSample
    EconSample --> Scorecard
    Scorecard --> DecayMonitor
    DecayMonitor -.->|反馈至研究证据| L1_FactorEngine

    %% 横切连线
    Gate_C08 -.-> NotifyEngine
    DecayMonitor -.-> NotifyEngine
    WAL_Ledger -.-> AuditBus
```

---

## 2. 分层职责划分与权威状态来源（Single Source of Truth）

为避免同名概念多实现、状态互不信任与职责越权，明确定义六大权威平面的职责与权威状态来源（SSOT）：

| 平面编号与名称 | 核心职责 | 输入契约 | 输出契约 | 权威状态来源 (SSOT) | 严禁事项 |
|---|---|---|---|---|---|
| **1. Data Plane** | 摄取、清洗、校验 Binance 合约元数据、行情与盘口 | Binance REST / WS 原始报文 | `MarketSnapshot`, `ContractFilterSpec` | `BinanceMetadataRegistry` 内存+本地元数据持久层 | 严禁伪造假行情；无数据必须标记 `STALE`/`DISCONNECTED` |
| **2. Cognition Plane** | 针对每个 Symbol 提取特征、生成时序预测、合议方向 | `MarketSnapshot` 历史时序 | `PredictionBundle`, `CouncilConsensus` | `CognitionModelLedger`（模型权重版本与推理快照） | 预测结果绝对禁止作为交易授权，不能直连下单接口 |
| **3. Policy Plane** | 执行风控硬顶裁决、合规审查、8 谓词 D8 校验与 HITL 签发 | `StrategyDecision`, `D7Authorization` | `ApprovedTradeIntent` | `PortfolioEngine`（Hard Sizing Truth）与 `GovernanceService` | 组合优化只能提软建议，不得改写 8% 与 5000U 仓位硬顶 |
| **4. Execution Plane** | 精度取整、向交易所提交真实委托、管理持仓与止损止盈 | `ApprovedTradeIntent` | `OrderCommand`, `OrderFill`, `Position` | `OMS State Machine` 与交易所返回成交事实 | 不得以本地估算代替交易所真实持仓与盈亏 |
| **5. Evolution Plane** | 记录真实经济样本、计算 IC/IR/Net Edge、监控因子衰减 | `ExecutionTruth`, `MarketSnapshot` | `AlphaScorecard`, `DecayAlert` | `EconomicLedger` 与 `AlphaScorecard` | 严禁因收益表现好而自动晋升策略（必须人工 D7 授权） |
| **6. Governance & Control**| 全局 Kill Switch、凭证隔离、审计日志与多渠道通知 | 用户控制指令、系统内部事件 | `AuditEntry`, `NotificationDelivery` | `PersistentLedgerService`（WAL 账本） | 严禁将密码、私钥、Webhook 密钥返回前端展示 |

---

## 3. 核心接口与数据契约统一规范（Spine Contracts）

全面废除前端与后端各自维护类型定义的现状，确立全栈共享的 **Spine Contracts**，统一采用符合金融标准与 JSON 标准的规范（内部严禁重名混淆）：

### 3.1 核心数据结构标准

```typescript
/**
 * 1. 市场规范化元数据 (Binance USDⓈ-M Perpetual)
 */
export interface ContractSpecification {
  symbol: string;             // 规范化名称: "BTCUSDT", "SOLUSDT"
  pair: string;               // 显示名称: "BTC/USDT"
  base_asset: string;         // "BTC"
  quote_asset: string;        // "USDT"
  contract_type: 'PERPETUAL';
  status: 'TRADING' | 'BREAK' | 'SETTLING' | 'DELISTED';
  price_filter: {
    min_price: string;
    max_price: string;
    tick_size: string;        // 如 "0.10", "0.01", "0.0001"
    tick_decimals: number;    // 小数位数
  };
  lot_size: {
    min_qty: string;
    max_qty: string;
    step_size: string;        // 如 "0.001", "0.01", "1"
    step_decimals: number;    // 小数位数
  };
  min_notional: string;       // 如 "5.00"
  max_leverage: number;       // 官方最高允许杠杆 (如 125, 100, 75)
  updated_at_utc: string;
}

/**
 * 2. 策略决策契约 (Strategy Decision)
 */
export interface StrategyDecision {
  decision_id: string;        // UUIDv4: "DEC-20261018-XXXX"
  symbol: string;             // "SOLUSDT"
  strategy_identity: string;  // "Kronos_Momentum_Breakout_v1"
  strategy_version: string;   // "1.2.0"
  direction: 'LONG' | 'SHORT' | 'NEUTRAL' | 'OBSERVE_ONLY';
  conviction: number;         // 0.00 到 1.00
  expected_net_edge_bps: number; // 预期扣除成本后的净优势
  market_regime: 'trending' | 'ranging' | 'high_volatility' | 'event_risk';
  feature_snapshot_hash: string; // 密码学特征快照 SHA-256
  generated_at_utc: string;
}

/**
 * 3. 交易意图契约 (Trade Intent - 最高决策契约)
 */
export interface TradeIntent {
  intent_id: string;          // UUIDv4: "INTENT-20261018-XXXX"
  decision_ref_id: string;    // 关联 StrategyDecision
  authorization_ref_id: string | null; // 绑定的 D7 授权 ID (实盘必填)
  symbol: string;             // "SOLUSDT"
  side: 'BUY' | 'SELL';
  order_type: 'LIMIT' | 'MARKET';
  mark_price: number;
  requested_price?: number;   // 限价价格
  requested_notional_usdt: number; // 请求的名义头寸 (USD)
  allocated_margin_usdt: number;   // 分配的保证金 (USD)
  leverage: number;           // 杠杆倍数 (1-100x)
  stop_loss_price: number;    // 强制风控止损价
  take_profit_price: number;  // 止盈价
  environment: 'paper' | 'demo' | 'mainnet';
  status: 'PENDING_APPROVAL' | 'APPROVED' | 'REJECTED' | 'EXECUTING' | 'FILLED' | 'CANCELLED';
  hitl_approval_token?: {
    token_id: string;
    expires_at_utc: string;   // 600 秒超时
    approved_by: string;      // "OPERATOR_HUMAN"
  };
  policy_verdict: {
    passed: boolean;
    sizing_cap_pct: number;   // <= 8.0%
    notional_cap_usdt: number;// <= 5000 USDT
    max_positions_ok: boolean;
    reason?: string;
  };
  created_at_utc: string;
}

/**
 * 4. 真实执行事实 (Execution Truth)
 */
export interface ExecutionTruth {
  execution_truth_id: string; // "ET-XXXX"
  intent_id: string;
  order_id: string;           // Binance 官方 orderId
  client_order_id: string;
  symbol: string;
  side: 'BUY' | 'SELL';
  filled_qty: string;         // 精确十进制字符串
  avg_fill_price: string;     // 精确十进制字符串
  realized_notional: string;
  fee_usdt: string;           // 交易所真实手续费
  fee_asset: string;          // "USDT" / "BNB"
  realized_slippage_bps: number; // 相对基准 markPrice 的真实滑点
  executed_at_utc: string;
}

/**
 * 5. 经济样本 (Economic Sample)
 */
export interface EconomicSample {
  sample_id: string;
  execution_truth_id: string;
  symbol: string;
  gross_pnl_bps: number;
  fee_cost_bps: number;
  slippage_cost_bps: number;
  net_edge_bps: number;       // 恒等式: Net = Gross - Fee - Slippage
  holding_duration_seconds: number;
  recorded_at_utc: string;
}
```

---

## 4. 模型、策略与治理的清晰边界

严密防范职责漂移（Anti-Drift Boundary）：

```text
[深度学习/TSFM 时序基础模型 (如 Kronos)]
       │  (只负责产出: 未来 1h/4h 收益率分布、分位数、RankIC 置信度)
       ▼
[研究证据 (Research Evidence)]
       │  (只证明: 历史与前向预测有无统计显著性，不具备交易资格)
       ▼
[经济模型检验 (Economic Qualification)]
       │  (在 18.1 bps 摩擦底线下，净优势必须 >= 22.0 bps，样本 >= 50)
       ▼
[生产策略候选 (Production Strategy Candidate)]
       │  (具备代码指纹与回测审计报告，但依然未被授权)
       ▼
[D7 生产交易授权 (D7 Production Execution Authorization)]
       │  (必须由人类合规人员依据 28 项检查清单离线签署颁发，写入治理账本)
       ▼
[策略决策引擎 (Strategy Decision Engine)]
       │  (逐个 Symbol 生成包含方向、置信度的 StrategyDecision)
       ▼
[投资组合硬仓位裁决 (PortfolioEngine Hard Sizing Truth)]
       │  (严格执行 8% 资产硬顶、5000U 名义硬顶、3 仓位限制)
       ▼
[C07 / C08 / D8 治理门禁 (8 谓词严格合取，Fail-Closed)]
       │  (无有效授权或环境不符则立即抛出拒绝事件并落盘)
       ▼
[HITL 人工终审令牌 (Human-In-The-Loop Approval)]
       │  (600 秒单次消费 Token，防价格滑点漂移)
       ▼
[OMS 执行引擎 (Decimal Precision & Execution Bridge)]
       │  (以 Binance 官方 exchangeInfo 过滤器进行十进制取整并向交易所下单)
       ▼
[Binance 交易所撮合与真实执行账本 (Execution Truth)]
```

---

## 5. Binance 全市场候选池与精确数据链架构

### 5.1 全市场候选池分级管理模型

为兼顾 Binance 300+ 永续合约的全覆盖与计算资源的合理利用，设计 **6 层漏斗型候选池体系**：

```text
┌────────────────────────────────────────────────────────┐
│ Pool 0: 全市场元数据注册表 (Universe Registry)          │  ~350 Symbols
│ 周期: 每 6 小时同步 Binance exchangeInfo 全部 PERPETUAL    │  开销: 极低 (单次 REST 请求)
└──────────────────────────┬─────────────────────────────┘
                           │ 过滤条件: status == 'TRADING' && quoteAsset == 'USDT'
┌──────────────────────────▼─────────────────────────────┐
│ Pool 1: 当前可交易合约池 (Tradable Pool)               │  ~320 Symbols
│ 周期: 实时更新状态变更 (处理下架/停牌)                   │  开销: 极低
└──────────────────────────┬─────────────────────────────┘
                           │ 过滤条件: 24h 成交额 >= 10M USDT && 存在连续 30 天 1h K线
┌──────────────────────────▼─────────────────────────────┐
│ Pool 2: 研究数据覆盖池 (Research Coverage Pool)         │  ~120 Symbols
│ 周期: 每日拉取历史 K 线归档至 Parquet 数据集              │  开销: 中等 (批量异步)
└──────────────────────────┬─────────────────────────────┘
                           │ 过滤条件: 盘口点差 <= 3 bps && 资金费率无极端异常 && 非高风险僵尸币
┌──────────────────────────▼─────────────────────────────┐
│ Pool 3: 流动性初筛候选池 (Liquidity Qualified Pool)     │  ~40 Symbols
│ 周期: 实时订阅 1h K线与实时 8h 资金费率                  │  开销: 中高
└──────────────────────────┬─────────────────────────────┘
                           │ 过滤条件: 人工策略配置关注 (Active Watchlist)
┌──────────────────────────▼─────────────────────────────┐
│ Pool 4: 策略监控池 (Strategy Active Pool)               │  ~10-20 Symbols
│ 周期: 运行 L1 微观因子提取与 L2 Kronos 批量推理         │  开销: GPU 计算
└──────────────────────────┬─────────────────────────────┘
                           │ 过滤条件: 持有有效 D7 生产授权 && 通过 ADR-0514 22 bps 门禁
┌──────────────────────────▼─────────────────────────────┐
│ Pool 5: 具备实盘交易资格池 (Execution Eligible Pool)     │  ~1-3 Symbols (极度严格)
│ 周期: 毫秒级 OMS 监控、风控守卫与真实执行              │  开销: 极低且安全
└────────────────────────────────────────────────────────┘
```

---

## 6. Binance 精度防护引擎（Decimal Precision Engine）

为彻底解决价格与数量精度被拒的问题，构建独立的 `DecimalPrecisionEngine`：

### 6.1 精度与数量步长规范化核心算法

```typescript
import { Decimal } from 'decimal.js'; // 采用高精度十进制库避免浮点杂音

export class DecimalPrecisionEngine {
  /**
   * 数量步长合法化: 严格向下截断到 stepSize (Round Down)
   * 开仓数量严禁四舍五入，防止超过可用保证金
   */
  public static snapQuantity(
    rawQty: number | string,
    stepSize: string,
    minQty: string,
    maxQty: string
  ): { valid: boolean; quantityStr: string; reason?: string } {
    const qty = new Decimal(rawQty);
    const step = new Decimal(stepSize);
    const min = new Decimal(minQty);
    const max = new Decimal(maxQty);

    if (qty.lessThan(min)) {
      return { valid: false, quantityStr: '0', reason: `数量 ${qty} 低于最小允许下单量 ${min}` };
    }
    if (qty.greaterThan(max)) {
      return { valid: false, quantityStr: '0', reason: `数量 ${qty} 超过最大允许下单量 ${max}` };
    }

    // 核心算法: floor(qty / step) * step
    const snapped = qty.dividedBy(step).floor().times(step);
    
    // 获取 stepSize 的小数位数进行精确格式化，杜绝科学计数法
    const decimals = DecimalPrecisionEngine.getPrecisionFromStep(stepSize);
    const quantityStr = snapped.toFixed(decimals);

    return { valid: true, quantityStr };
  }

  /**
   * 价格步长合法化: 根据挂单类型对齐到 tickSize
   * 买单 (BUY) 挂限价单向下对齐 (Floor)，卖单 (SELL) 向上对齐 (Ceil)，防滑点反噬
   */
  public static snapPrice(
    rawPrice: number | string,
    tickSize: string,
    side: 'BUY' | 'SELL'
  ): { valid: boolean; priceStr: string } {
    const price = new Decimal(rawPrice);
    const tick = new Decimal(tickSize);

    let snapped: Decimal;
    if (side === 'BUY') {
      snapped = price.dividedBy(tick).floor().times(tick);
    } else {
      snapped = price.dividedBy(tick).ceil().times(tick);
    }

    const decimals = DecimalPrecisionEngine.getPrecisionFromStep(tickSize);
    const priceStr = snapped.toFixed(decimals);

    return { valid: true, priceStr };
  }

  /**
   * 最小名义价值检查 (MIN_NOTIONAL)
   */
  public static checkMinNotional(
    priceStr: string,
    qtyStr: string,
    minNotionalStr: string
  ): { passed: boolean; notionalStr: string; error?: string } {
    const p = new Decimal(priceStr);
    const q = new Decimal(qtyStr);
    const notional = p.times(q);
    const minNotional = new Decimal(minNotionalStr);

    if (notional.lessThan(minNotional)) {
      return {
        passed: false,
        notionalStr: notional.toFixed(2),
        error: `名义价值 $${notional.toFixed(2)} 低于交易所最小门槛 $${minNotionalStr}`,
      };
    }

    return { passed: true, notionalStr: notional.toFixed(2) };
  }

  private static getPrecisionFromStep(stepStr: string): number {
    if (!stepStr.includes('.')) return 0;
    return stepStr.split('.')[1].replace(/0+$/, '').length || stepStr.split('.')[1].length;
  }
}
```

---

## 7. 统一通知系统架构（Email & 飞书机器人）

### 7.1 通知系统核心架构

```text
[系统内部事件源]
  ├─ 门禁触发: C08/D8 拒绝
  ├─ 待办事项: HITL 审批请求 (带 600s 倒计时与 Approval Token)
  ├─ 风险异动: 触发 Kill Switch / 净值回撤超标 / 出现严重滑点
  ├─ 因子生命周期: Alpha 衰退告警 (连续净 Edge < 22 bps)
  └─ 账户异动: 真实订单成交 / 仓位强平风险预警
         │
         ▼
[NotificationRouter (通知路由器)]
  ├─ 规则过滤 (根据前端配置的等级: CRITICAL, WARN, INFO)
  ├─ 频控与去重 (Token Bucket 漏桶算法，同类告警 5 分钟聚合防风暴)
  └─ 敏感信息脱敏 (自动屏蔽 API Secret, Token 秘钥, 私网 IP)
         │
         ├─────────────────────────────────────────┐
         ▼                                         ▼
[Email Channel Adapter]                 [Feishu Channel Adapter]
  ├─ SMTP 协议安全投递 (TLS)               ├─ 飞书自定义机器人 Webhook
  ├─ HTML 结构化研报/审批邮件模板           ├─ 飞书富文本交互式消息卡片 (CardKit)
  └─ 支持一键跳转至审批控制台              └─ 包含审批摘要与操作链接
         │                                         │
         ▼                                         ▼
[持久化投递账本 (NotificationDeliveryLedger)] ──> 前端展示投递状态与重试按钮
```

### 7.2 前端配置面板规格（Settings 控制台）
- **邮件通知开关**：启用 / 停用切换；
- **SMTP 配置**：Host, Port, User, 密码（密码在前端掩码显示，仅允许修改，不向前端下发真实秘钥）；
- **收件人列表**：支持逗号分隔多个警报邮箱；
- **飞书通知开关**：启用 / 停用切换；
- **飞书 Webhook URL**：加密存储，前端显示为 `https://open.feishu.cn/open-apis/bot/v2/hook/********`；
- **加签密钥（Secret）**：可选配置 HMAC-SHA256 签名防篡改；
- **事件订阅矩阵（Checkboxes）**：
  - `[x]` 关键风控事件（Kill Switch / 爆仓风险）
  - `[x]` HITL 交易审批请求
  - `[ ]` 模拟交易成交提示（低频可关）
  - `[x]` Alpha 因子衰退告警
- **测试发送按钮**：一键分别向 Email 和飞书发送验证报文，实时返回网络连通状态。

---

## 8. 前端高密度全新信息架构（5 大专业工作台）

彻底消除原有的 9 Tab 割裂问题，重新整合成面向实际交易与量化研究的 **5 大高密度全功能工作台**：

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                           SigForge 顶栏状态与风控中心                        │
│ [品牌/版本] [全市场行情 Ticker 流] [实盘/模拟环境切换] [Kill Switch] [当前活跃仓位] │
├─────────────────────────────────────────────────────────────────────────────┤
│ 导航栏:                                                                     │
│ [1. 交易与执行驾驶舱] [2. 研究与假设实验室] [3. 模型与计算引擎] [4. 治理与审计中心] [5. 系统设置]
└─────────────────────────────────────────────────────────────────────────────┘
```

### 8.1 工作台详细布局与用户任务

#### 工作台 1：交易与执行驾驶舱（Trading & OMS Cockpit）
- **目标用户任务**：实时监控所选 Symbol 行情，查看 L4 决策建议，完成一键下达意图、HITL 审批确认，管理活跃持仓与止损止盈。
- **页面布局（三栏联动）**：
  - **左栏（40%）**：专业实时 K 线图表（集成 MA20, MA50, RSI）+ 官方实时盘口 BBO 与资金费率挂牌；
  - **中栏（35%）**：当前 Symbol 的认知中枢（展示该币种真实的 L1 资金流指标、L2 时序预测方向、L3 Regime 状态与 L4 综合 Stance），支持一键“起草 TradeIntent”；
  - **右栏（25%）**：L5 执行面板（包含 HITL 待审批列表、倒计时卡片、OMS 活跃持仓表、紧急平仓按钮与本地 WAL 成交记录）。

#### 工作台 2：研究与假设实验室（Research & Hypothesis Lab）
- **目标用户任务**：提出量化 Alpha 假设，配置回测窗口与数据集，运行样本外（OOS）检验，查看 ADR-0514 记分牌。
- **页面布局（上下分区）**：
  - **上部**：全生命周期假设看板（Backlog → Validating → Passed → Shadow → Production → Killed 泳道流转图）；
  - **下部**：选定假设的详尽证据矩阵（IC 序列图、IC_IR、净优势 Net Edge 减成本计算链、时序切分防窥探凭证、PIT 数据合规哈希）。

#### 工作台 3：模型与计算引擎（Models & Compute Engine）
- **目标用户任务**：注册时序基础模型（Kronos, Chronos），查看模型权重版本与哈希，管理后台计算 Worker 队列，触发批量推理任务。
- **页面布局**：
  - 模型工件注册表（版本号、框架、特征维度、SHA-256 完整性状态）；
  - Worker 资源池监控（CPU/GPU 占用、内存预算、CRITICAL_INFERENCE 抢占队列）。

#### 工作台 4：治理与审计中心（Governance & Audit Center）
- **目标用户任务**：签发/吊销 D7 实盘交易授权，审查 C07/C08/D8 门禁决策理由，导出密码学审计账本。
- **页面布局**：
  - D7 授权管理看板（展示受控 Symbol、最大名义头寸、单次消费 attempt_cap 状态）；
  - 全局不可篡改审计流（跨 Cognition, Policy, Execution, Evolution 四平面的实时事件终端，支持关键字过滤与 JSON 导出）。

#### 工作台 5：系统与通知设置（Settings & Channel Center）
- **目标用户任务**：管理 Binance API 凭据状态与出口 IP，配置邮件与飞书通知规则，测试外部连通性。
- **页面布局**：
  - Binance 连接诊断卡（展示公网 IP、白名单探测、REST/WS 握手状态）；
  - 邮件 SMTP 与飞书 Webhook 配置卡（含测试发送通道）；
  - 全局系统偏好与安全规则参数展示。

---

## 9. 平滑增量迁移策略与回滚机制

为防范一次性大爆炸重构（Big Bang Rewrite）引入未知风险，制定 6 阶段增量迁移策略：

```text
Phase 0: 安全缝合与精度引擎 (立即实施，消除实盘绕过与精度报错漏洞)
   │
Phase 1: 接入 Binance exchangeInfo 全量元数据与 6 层候选池
   │
Phase 2: 后端实现真实 L1-L4 决策流水线，淘汰前端 Math.random()
   │
Phase 3: 前端 5 大专业工作台重构与 Email/飞书通知系统接入
   │
Phase 4: 接入 Kronos / Chronos 时序模型实验基准
   │
Phase 5: 原生 'sf' 终端 CLI 工具链交付与端到端自动化模拟交易闭环
```

**回滚机制保证**：
- 每个阶段必须包含独立前置依赖与验收标准；
- 所有新服务（如 `NotificationService`, `DecimalPrecisionEngine`）均以新增模块接入，保持既有测试 100% 通过；
- 旧接口保留至少一个版本周期（兼容层 Adapter），任何单步失败可分钟级回滚代码。

---
*目标架构设计方案归档完毕。*
