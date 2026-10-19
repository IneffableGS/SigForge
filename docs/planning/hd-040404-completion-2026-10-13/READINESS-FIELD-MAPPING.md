> `IMPLEMENTED / TESTED — 正式签署待有权主体`

# SmallLiveReadinessState — 33 字段逐项权威映射(2026-10-13)

**契约:** `small_live_readiness.py:15-48` — 33 boolean fields, all default False。
**evaluator:** `evaluate_small_live_readiness(state)` — 任一 False 即 NOT ELIGIBLE。
**现状:** `current_readiness_verdict()` 返回全 False 默认态(:72-74)——真实组装者未实现。

## 逐字段映射

| # | 字段 | 权威来源(子系统) | 来源符号/文件 | 当前可组装? | 阻塞 |
|---|---|---|---|---|---|
| 1 | `certified_candidate` | CertificationDecision store | `decision_store.py` | ⏳ 需接线 | HD-01 |
| 2 | `certification_evidence_verified` | `certification_provenance.verify_certification_provenance` | 同上 | ⏳ | HD-01 |
| 3 | `positive_net_economics_verified` | `produce_expected_economics` → `net_edge_bps > 0` | `canonical_expected_economics.py` | ✓(逻辑存在) | 需真实 evidence |
| 4 | `ci_lower_ge_22bps_verified` | `ci_low >= 22.0` | 同上 | ✓ | 需真实 evidence |
| 5 | `sample_count_ok` | `sample_count >= 50` | 同上 | ✓ | 同上 |
| 6 | `multiplicity_accounted` | Qualification criteria | `qualification_result.py` | ⏳ | HD-06 |
| 7 | `no_leakage_verified` | Qualification criteria | 同上 | ⏳ | 同上 |
| 8 | `paper_shadow_pass` | paper/shadow 运行结果 | 运行时 | ✗ | 需运行 |
| 9 | `demo_testnet_soak_pass` | soak 运行结果 | 运行时 | ✗ | 需运行 |
| 10 | `soak_duration_ok` | soak 持续时间 | 运行时 | ✗ | 需运行 |
| 11 | `venue_cost_verified` | TCA/attribution | G-17/TCA 管线 | ✗ | G-17 |
| 12 | `immutable_dataset_verified` | DatasetIdentity/ReplayManifest | `dataset_identity.py` | ⏳ | HD-01 |
| 13 | `snapshot_fingerprint_verified` | 同上 | 同上 | ⏳ | 同上 |
| 14 | `strategy_engine_sole_intent_producer` | 架构约束(静态) | coordinator 设计 | ✓ | — |
| 15 | `risk_budget_sizing_sole_authority` | 架构约束(静态) | engine.py sizing | ✓ | — |
| 16 | `leverage_constraint_enforced` | engine leverage check | `engine.py:95-99` | ✓ | — |
| 17 | `position_limits_ok` | engine position limits | `engine.py:108-109` | ✓ | — |
| 18 | `leverage_limits_ok` | engine leverage limits | 同上 | ✓ | — |
| 19 | `position_manager_sole_lifecycle_exit_authority` | ExitController | `exit_controller.py` | ✓ | — |
| 20 | `reduce_only_close_verified` | engine close path | Frozen | ✓(Frozen) | — |
| 21 | `reconciliation_verified` | `venue_readiness.py` / ExecutionTruthStartup | Frozen | ✓(Frozen) | — |
| 22 | `watchdog_polling_verified` | watchdog 子系统 | Frozen | ✓(Frozen) | — |
| 23 | `kill_switch_verified` | kill switch 子系统 | Frozen | ✓(Frozen) | — |
| 24 | `emergency_flatten_verified` | emergency flatten 子系统 | Frozen | ✓(Frozen) | — |
| 25 | `hitl_verified` | C08/HITL 链 | `production_execution_authority.py` | ✓ | — |
| 26 | `venue_gate_verified` | `venue_gate.py` | ✓ | ✓ | — |
| 27 | `tca_attribution_verified` | TCA attribution | G-17 | ✗ | G-17 |
| 28 | `audit_evidence_verified` | DecisionLedger/audit | `decision_ledger.py` | ✓ | — |
| 29 | `restart_recovery_verified` | `trading_runtime.py` startup recovery | Frozen | ✓(Frozen) | — |
| 30 | `rollback_plan_ok` | rollback 子系统 | Frozen | ✓(Frozen) | — |
| 31 | `credential_profile_isolated` | credential profile | `core/secrets/`(Frozen) | ✓(Frozen) | — |
| 32 | `operational_runbook_ready` | 运维文档/流程 | 运维 | ✗ | 运维 |
| 33 | `operational_monitoring_ok` | 监控子系统 | 监控 | ✗ | 监控 |

## 分组结论

- **可在签署后组装(Frozen 内,需授权读取):** #14-31 共 18 项(大部分来自 Frozen Zone 子系统的运行时状态);
- **需真实研究数据:** #1-7 共 7 项(certification/economics 链);
- **需运行时验证:** #8-10 共 3 项(paper shadow/soak);
- **需 venue 连接:** #11/27 共 2 项(TCA/venue_cost);
- **需运维定义:** #32-33 共 2 项(runbook/monitoring);
- **架构约束(静态可判):** #14-15 共 2 项。

**结论:组装者实现是可行但大型的集成任务(跨 Frozen + application + research 三个平面),需要 owner 逐字段确认映射,不能在本轮单次完成。**
