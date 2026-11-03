# SigForge

Crypto Alpha Operating System：认知决策（标的池层 → 决策层）+ 受控执行（执行层，已冻结）+ 进化闭环（进化层）。
本 glossary 记录 SigForge 特有的领域术语，供设计与评审对齐语言，不含实现细节。
各概念的规范名称、层名与命名格式见 `docs/architecture/naming-conventions.md`。

## Language

**Alpha Hypothesis**:
一条可证伪的 Alpha 主张，必须含五要素：来源、预期方向、生效 regime、可证伪 IC 区间、失效条件。
登记于 Alpha 假设库，经晋级流程流转 status。
_Avoid_: signal idea, strategy guess

**AlphaScorecard**:
Alpha 验证的单一真相面，聚合 IC / IC_IR / Sharpe / MaxDD / Calmar / Stability / Decay。
Governance 门槛判定只读它。
_Avoid_: metrics dict, evaluation result

**Governance Gate**:
Alpha 晋级的硬门禁链：backlog → validating → passed → shadow → small_capital → production（任一不过则 killed）。
门槛阈值冻结为 ADR，绕过即违规。
_Avoid_: promotion check, approval flow

**Regime**:
市场状态单标签，取值 event_risk / high_volatility / trending / ranging。
当前有三处检测实现，须收敛为单一真相源后才可概率化（见 ADR-0302）。
_Avoid_: market state, market condition, phase

**Hard Sizing Truth**:
`PortfolioEngine`（执行层 Policy 段）对单个 TradeIntent 的授权仓位裁决，是仓位的唯一真相面。
组合优化只能产软建议，不得改写它（见 ADR-0304）。
_Avoid_: position size, allocation

**Frozen Zone**:
已冻结不可破坏的执行面：Execution Truth、OMS Contract、Risk Gate、Safety State Machine、Fill/Outcome 数据链路。
研究与进化模块不得改写其语义。
_Avoid_: 执行层（Frozen Zone 只是执行层中被冻结的部分）, L5

**strategy_source**:
一笔 TradeIntent / Outcome 的策略归因标签，用于 Strategy Bandit 权重回灌。
须同时补入 TradeIntent 与 Outcome（见 ADR-0305 相关共识）。
_Avoid_: strategy id, agent id

**Adaptive Alpha Engine（AAE）**:
自适应 Alpha 引擎计划。目标是建裁判与记分牌、验证 Alpha 是否真实存在，不追求盈利本身。
_Avoid_: AAE Phase, Phase 3, alpha sprint（历史文档中的旧称）

**Research Evidence**:
ResearchResult 的 research-only provenance/input 投影。它必须保留
research_result_id、ResearchRun、dataset、validation contract 与 trace binding，
但不代表 Qualification、Candidate、Certification 或 Production Authority。
_Avoid_: EvidencePackage, candidate-bound evidence

**Candidate-bound EvidencePackage**:
现有 Certification authority 的 sealed evidence contract。它要求
candidate_id，并保持既有 canonical fingerprint 与 certification 语义；它不是
Research Evidence 的别名，也不得被 research-only artifact 隐式替代。
_Avoid_: research-only evidence, qualification evidence
