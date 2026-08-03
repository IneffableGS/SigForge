# SDD Progress Ledger — 概率化 Regime 权重迁移

Plan: docs/superpowers/plans/2026-08-02-probabilistic-regime-migration.md
Started: 2026-08-02

- Task 1: Schema —— 新增 regime 字段 (complete: commit 1f49edd, review clean)
- Task 2: Outcome 管道 —— 携带 regime_probability (complete: commit c8627c0, review clean)
- Task 3: Evaluator —— 把 regime 写入 Evaluation/Attribution (complete: commit 2201127, review clean)
- Task 4: Optimizer —— 真实过滤 + flag 生效 (complete: commit f1d9c1d, review clean; 2 user-adjudicated deviations)
- Task 5: Planner 同步 —— 概率化路径一致 (complete: commit 14cba67, review clean)
- Task 6: 配置 + 接线 (complete: commit 7c4b50a, review clean)
- Task 7: 完整回归 (complete: Step1 67 passed, Step2 56 passed, broader 22 passed)
- Final review: found B1 (planner flag wiring) + I1 (offline distribution)
- B1+I1 fix: commit ac4cb05, re-review approved
- ALL TASKS COMPLETE ✅

## User-adjudicated deviations (documented)
- Task 4a (_filter_by_regime): user chose "fix implementation" — empty-label attributions return all, else exact match (overrides brief's flawed Step 3 code)
- Task 4b (dry-run message): user chose "keep change" — message now embeds regime_summary; flag OFF message not byte-identical but no consumer parses it (verified by reviewer)

## Final review findings (resolved)
- B1 (blocking, FIXED in ac4cb05): EvolutionPlanner now accepts use_probabilities, EvolutionService passes it, test uses real wiring
- I1 (important, FIXED in ac4cb05): _live_outcomes_from_ledger reads regime_probability from payload with dict guard

## Minor findings (all deferred — none block merge)
- Task 1: Evaluation/AgentAttribution 未做 model_dump/model_validate 往返测试（tests/test_schema_regime_fields.py:94-115）
- Task 1: __pycache__ 残留未跟踪（建议纳入 .gitignore）
- Task 2: 五个调用点 + confirm_and_ensure_outcome 的透传无直接测试覆盖（tests/test_outcome_regime_probability.py 只测 build_outcome）
- Task 2: publish_outcome legacy 包装器无 regime_probability 参数可传（outcome.py:403-421）
- Task 2: 新测试 import pytest 未使用（tests/test_outcome_regime_probability.py:7）
- Task 3: evaluate_record 的 EvaluationRecord 无 regime 字段，regime 只经 attributions 到达记录（evaluator.py:117-124）
- Task 4: _regime_distribution_from_evaluations docstring 说 "dominant label" 但实际是调用方 fallback（optimizer.py:169）
- Task 4: 新代码用 """ 而文件其余用 ''' docstring（optimizer.py:147-151）
- Task 4: flag 测试预写的 sigforge_regime_weights.yaml 在 dry_run 路径不被读取（冗余）
- Task 4: test_propose_update_flag_on 以消息文本为分布生效的代理断言（较脆弱）
- Task 5: flag OFF 时 sync 路径 regime 字段 = "single-regime (trending)" 而 async 路径 = "trending"，不一致并流入 proposal payload（planner.py:51）
- Task 5: test_planner_dry_run_probabilistic_when_flag_on 判别力弱——regime != "trending" 恒真，未验证 flag 门控本身
- Task 5: _dry_run_patch_sync 与 propose_update ~15 行重复（计划强制，但已产生字段级漂移）
- Task 5: 新方法 """ vs 文件其余 ''' docstring 风格不一致
- Task 5: planner 与 optimizer 双 min_trades 守卫冗余
- Task 6: test_evolution_service_probability 断言穿透两层私有属性（service._optimizer._use_probabilities）
- Task 6: optimizer_run.py 与 trade_service.py 两处接线无直接测试覆盖
- Task 6: brief 引用的 tests/test_trade_service.py 不存在（计划假设偏差）
- Fix re-review: test_alpha_hub 直接测私有函数 _live_outcomes_from_ledger
- Fix re-review: test 断言依赖 created_at ASC 排序（同微秒碰撞理论风险）
- Fix re-review: native_projection.py 等写入方未写 regime_probability，离线概率化需写入侧补齐（I1 后续）

## Known pre-existing failures (NOT caused by this plan)
- test_outcome_lifecycle.py / test_pew1_outcome_wiring.py / test_approval_expired.py: `OrderResult(success=False)` from TradingSafetyGate truth_unverified drift (same root cause as G01-B tests)

## ⚠️ CONTEXT LOSS EVENT (postscript)
At session start, several tracked files had uncommitted changes from an earlier design session. Those changes (including wiring in intent.py/intent_builder.py/orchestrator.py/orderbook_alpha.py NOT in this plan's scope) were lost during Task 1-5 execution. Task 6 re-implemented the plan-scope wiring. The out-of-plan lost changes were verified not to break the plan's regression suite. If those earlier changes mattered, they would need re-implementation separately.
