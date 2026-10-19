# Gaps 与 Top10

## Critical Blockers（必须先关）

- P0-1 canonical confidence producer 缺失：AlphaEvidence 无 confidence（envelope :11-32，validation :128-151 未设），C06 required 含 confidence（:154-169），canonical Decision 不可生产。最小路径：HG-D-1 Q3 追 Gate 裁决 producer/formula（Research 统计派生 vs Decision 判定），实现 single producer + store 先验 + 回归测试（pre-fix fail / post-fix pass）。
- P0-2 cost carrier 未实现：HG-C1-1 仅方向（independent Research-owned artifact），无 schema/store/consumer。最小路径：HG-C1-2 批 schema（value 17bps + source_class + version + provenance），Research 拥有，Certification/EvidencePackage 只读消费。
- P0-3 EconomicSample 真实三费未闭合：fee NULL、funding/slippage NOT_AVAILABLE（HG-11）。最小路径：OMS record_fill 落 fee + funding income adapter + slippage 测量（BBO/confirm_price），lifecycle 先标 partial 再转 COMPLETE。

## Structural Gaps

- P1-1 StrategyDecisionStore 先写后验窗口（write :42-51 不检 confidence，producer :105-124 后验）-> C06 回读失败。修：write 前验或 producer 原子装配。
- P1-2 expected_* 命名错位（sample_cost_eligibility expected_net_bps 实为 realized 公式）+ StrategyDecision 五经济字段无 canonical owner（STOP-7 已判 Research，待实现 single producer）。
- P1-3 Evaluation 无 canonical owner/consumer（paper_alpha 与 live_alpha 分层但无人消费 EconomicSample 做 evolution）。

## Non-critical Debt

- P2-1 foundation offline 止于 Decision，online 装配文档弱；P2-2 C08 alternate seams 分类与主缝文档分散；P2-3 governance tests 与 wording pins 随语义改频繁 churn。

## Legacy Noise

- P2-4 legacy intent_adapter fallback 与 LegacyPortfolioDecisionAdapter 易被误用；旧 analyze/trade 文档量碾压 canonical 文档，新人默认走错路。

## 可删除/可合并（只列，不删）

- duplicate governance（D4 vs D-1 历史 note 已 supersede，保留只读即可）；redundant identity（已明确禁止 ResearchLineageId/DualEvidenceId 等新 namespace，不再建）；unnecessary contract（strategy_source 自由 dict，C06 已判 canonical intent 不带 strategy_source，legacy 侧可收敛）；dead adapter（legacy helper 的 STRATEGY_DECISION source 已 return None，应标 DEPRECATED）；unused registry（若 Evaluation 无消费，其 registry 只读归档）。
