# ECONOMIC EVALUATION BOUNDARY — read-only contract

> Module: `src/sigforge/application/economic_evaluation_boundary.py`
> Tests: `tests/test_economic_evaluation_boundary.py` (15 passed)
> Verdict: PASS · STOP AT REVIEW BOUNDARY · Push = NOT DONE

## 1. EconomicSample 是什么

执行/经济事实（HG-13）：一条持仓生命周期的客观记录 + 经济解释绑定。
身份内容寻址（`economic_sample_id`），COMPLETE 要求 exit + 全额经济数 +
正 notional + 无 reason；其余 state 一律带 reason_code（未结算）。
Provenance 三类冻结：`REAL_EXCHANGE_FILL` / `PAPER_SIMULATION` /
`HISTORICAL_OOS_RECONSTRUCTED`；HISTORICAL 必须带 execution_model_ref；
entry/exit 腿 provenance 必须一致（以上全由 contract 强制，本模块只读）。

## 2. Evaluation 可以引用什么

仅一种：`state == COMPLETE` 且 `provenance == REAL_EXCHANGE_FILL`、
双腿价格/数量为正、components/source_ref 非空、七项经济数齐全的
EconomicSample → `ALLOWED / ELIGIBLE_REAL_FILL`。
ALLOWED 只授予“被引用资格”，不等于评估完成、策略通过、Candidate 合格、
Certification 通过、Production Authority，更不等于允许交易。

## 3. Evaluation 不可以把什么当 EconomicSample

一切非 `EconomicSample` 实例：AlphaEvidence、ResearchResult、裸数字
（`net_edge_bps` float/str/dict）、None 全部 `DENIED / NOT_AN_ECONOMIC_SAMPLE`。
**数值相同 ≠ 事实来源相同**（测试：research 482.5 vs sample net_bps
Decimal 482.5，前者永远 DENIED）。
PAPER → `PAPER_IS_SIMULATION`（仿真不是真相）；HISTORICAL →
`HISTORICAL_IS_RECONSTRUCTION`（模型重构属 research 平面）；非 COMPLETE →
`INCOMPLETE_LIFECYCLE`；伪造混合 provenance → `MIXED_PROVENANCE`；
零价格/零数量/空组件腿 → `DEGENERATE_LEG`。

## 4. Research 与 Economic Truth 的边界

Research 数字（net_edge、IC、CI、backtest、hypothetical pnl）永远不能
“转换”或“冒充”成 EconomicSample。本模块是 Research→Economic 方向的
防火墙：它只接受已存在的 contract 对象并做谓词判定，不提供任何
research→sample 构造路径。唯一被治理批准的反方向（sample→evidence，
HG-01 `hg01_evidence_boundary`，DIRECTIONAL_TRADE_EDGE + 成本完备门）
不受影响、未触碰。

## 5. Provenance 规则

复用既有枚举，不新建。REAL 需真 fill 腿（双腿同 provenance）；
PAPER/HISTORICAL 按既有语义拒绝提升为 REAL；UNKNOWN/INVALID/
缺腿/缺数一律 fail-closed。

## 6. Synthetic / fabricated fail-closed

合成输入在 contract 层（ValidationError）或谓词层（DENIED）被拒；
绕过校验的伪造对象（model_construct）被 MIXED_PROVENANCE 捕获。
REAL ECONOMIC INPUT = ZERO（全仓零 fills，economic_sample_ids 全空）——
本 Slice 只验证契约与拒绝路径，未伪造任何真实 fill。

## 7-10. 未建立 / 未修改

不建立 Evaluation→Evolution；不建立 Certification→Evaluation（维持审计结论）；
不修改 EvaluationLedger（无读写无 kind）；不触碰 Execution/OMS；
TradeEvaluator、Evolution、Certification、optimizer 默认值全部 UNCHANGED；
无新 identity/provenance 命名空间；无新 Human Gate；无新治理语义。
