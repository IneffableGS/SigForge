# HD-07 Regime Recommendation — R1(推荐,未批准)

## 现状

- `build_market_context` 透传完成(symbol/timestamp/funding/regime);缺失 fail-closed。
- regime 权威来源未裁决:适配器不发明,无 regime → 引擎 REGIME_UNSUPPORTED(真实拒绝已测试固化)。

## R1 推荐(待批准)

- 权威来源 = layer2 `RegimeEngineV3.assess(snapshot)`(经 `detect_regime_with_probability`),由**同一决策时点 MarketSnapshot** 确定性计算(state-only,measured 管线,带概率分布)。
- as-of = snapshot.captured_at(与 MarketContext 同源)。
- high_volatility → 引擎 REGIME_UNSUPPORTED fail-closed(维持)。
- probability 阈值:不新增(直接取 dominant)——阈值策略属新语义,留待 owner。

## 实施准备度

- 适配点已存在:`detect_regime_with_probability(snapshot)` 为既有 layer2 入口;接入仅两行(assessment.dominant → build_market_context regime)。
- 测试准备:REGIME_UNSUPPORTED 路径已固化;接入后补 dominant 一致性测试(snapshot→assessment.dominant→MarketContext.regime→引擎通过)。

## 待批准

- R1 权威身份 + probability 阈值策略(均需 owner;未批准前不接入)。
