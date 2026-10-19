# HD-07 — Market Provider 决策材料（DRAFT — NOT APPROVED）

> PAD-15 · 决策包 D-14 · 状态：OPEN / owner UNKNOWN · 本文为决策建议，非批准。

## 1. 原始问题

StrategyContext 的权威 Market snapshot provider 与 source identity/as-of/version/scope 契约是什么？

## 2. 当前实现事实

- 引擎输入契约：`MarketContext`（symbol/timestamp/regime/liquidity/funding，`strategy_engine/contract.py:64-74`）。
- 既有权威数据源：`MarketSnapshot`（`layer1_data/models.py:66-85`，measured 管线产出，含 captured_at/funding_rate/metadata）。
- 适配层已存在：`build_market_context`（coordinator 模块）做 MarketSnapshot→MarketContext 透传，缺失即 fail-closed（ENGINE_MARKET_*）。
- 引擎自身校验：symbol 非空、regime ∈ {trending, ranging}、scope_symbol 匹配（`engine.py:42-64`）。
- 生产调用先例：paper 路径以 `StrategyMarketContext(symbol, timestamp=captured_at, regime=result.regime)` 构建（`trade_service.py:649`）。

## 3. 方案 A：复用 MarketSnapshot / AnalyzeService 管线（推荐）

- 保持现有权威语义与 measured provenance；适配层已验证；无并行市场数据定义。
- 缺口（需 HD-07 裁决补充）：① regime 的权威来源（analyze result.regime vs snapshot.metadata）；② as-of/新鲜度规则（引擎已有 max_evidence_age 3600s 的 evidence age 检查，market.timestamp 语义需 owner 确认）；③ 缺失值行为（引擎 fail-closed 已覆盖 symbol/timestamp）。
- 验收条件：owner 指定 provider=AnalyzeService/MarketSnapshot 管线 + regime 来源 + as-of 规则；测试：真实 snapshot → MarketContext → 引擎拒绝/通过路径。

## 4. 方案 B：独立交易所适配器直连

- 引入第二套数据获取/预处理/上下文组装职责；与 measured 管线并行造成数据权威分裂；治理成本高。反对。

## 5. 推荐：方案 A。最强反对理由：AnalyzeService 管线的 regime 判定尚未被指定为权威——需 owner 明确，而非默认。

## 6. 影响

- 批准后：DEV-09 真实 Market 数据流接入（经 `build_market_context`）；G-06 Market 半边可闭合（Risk 半边另由 HD-08）。
- 不批准：现状保持（coordinator 仅 fixture 可用），无任何破坏。
