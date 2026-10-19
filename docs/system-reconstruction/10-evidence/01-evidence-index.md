# Evidence Index

## Baseline（本轮实测）

- `git status`：master ahead origin/master 1；modified 11（governance 2 + research_run/canonical 9）；untracked 19（含 audits 6 + governance 6 + tests 3）；staged 0。
- `git log -1`：9d9eea3 feat(certification): enforce canonical economic binding at entry。
- `codegraph status`：Files 2180 / Nodes 36279 / Edges 104333，up-to-date。
- `pytest tests/test_certification_binding_entry.py -q`：19 passed。

## 关键证据链（file:line:symbol）

- C06 sole owner：`src/sigforge/application/strategy_engine/strategy_decision_to_intent.py:31` StrategyDecisionToTradeIntentAdapter；required 含 confidence `:154-169`；D7 消费 `:84-125`。
- confidence 身份：`strategy_engine/contract.py:157,220-245`（identity-bearing）；legacy fallback `intent_adapter.py:72` confidence or 0.5；AlphaEvidence 无 confidence `layer7_evolution/alpha/evidence_envelope.py:11-32`。
- Certification：`contracts/certification_decision.py:13-74`；`research_certification.py:33-36,96-129`（22bps/n50/net>0 + precondition）。
- Binding：`application/evidence_binding.py` CanonicalEconomicBinding；HEAD 9d9eea3 enforce。
- Authority/Definition：`production_strategy_authority.py`；`strategy_definition_registry.py` exact-one。
- C07/C08：`production_canonical_gate.py:1-45`；`c08_execution_classification.py:1-27`；`production_execution_authority.py:59-167`。
- OMS：`layer5_execution/oms.py:80-821`（execute_intent/command，fee NULL 现状）。
- Economic：`contracts/economic_sample.py:56-62`；`economic_lifecycle.py:57-412`；STOP-7 `docs/governance/2026-09-28-stop-7-economic-semantics-decision.md`；HG-11 notes（cost_semantics.py:151-261）。
- Governance：CHANGE-LEDGER CHG-2026-09-067/069；HG-D-1/HG-C1-1/STOP-7 artifacts（docs/governance/2026-09-28-*）。

## STOP 检查

- STOP-1：未提交修改归属可识别（research_run + alpha + governance materialization），无需停。
- STOP-2：Frozen Zone ZERO-DIFF（待完整 `frozen_zone_integrity` check 复核，记为 HYPOTHESIS，需跑 governance tests 确认）。
- STOP-3/4/5/7：未发现需重开 CLOSED Gate 的直接重大语义冲突；confidence/cost 缺口已有 Gate 明确标 OPEN follow-up，非冲突。
- STOP-6：继续分析无需改生产代码，已停在只读。
