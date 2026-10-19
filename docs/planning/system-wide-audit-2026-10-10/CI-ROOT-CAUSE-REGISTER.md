# CI / Governance / Dependency 根因登记册

> **DRAFT — NOT APPROVED。只读失败分组与后续验收定义；不是修复授权、合同裁决或安全例外。**
>
> 核验日期：2026-10-10；本地 HEAD 与 `origin/master`：`139eef6ea6acc46680540503c587b11ab99b99c9`。远程查询时间：本轮 16:11 后。没有本地运行测试、修改文件、安装依赖或写入 GitHub。

## 证据入口和口径

本登记册中的 CI “根因组”是可独立验证的**失败簇 / 待定因果**，不是宣称 20 个代码根因都已经定责。具体错误症状可确认时仍区分“症状已确认”与“更深责任方未确认”。

| 别名 | 原始来源 |
|---|---|
| `T311` | run `37876304091`，job `113645611423` (`test (3.11)`)，step `Run tests with coverage`；2026-10-09 02:49:21Z–03:03:38Z。 |
| `T312` | run `37876304091`，job `113645611434` (`test (3.12)`)，同名 step；2026-10-09 02:49:19Z–03:07:56Z。 |
| `DEP` | run `37876304091`，job `113645611494` (`dependency-audit`)，step `pip-audit`；2026-10-09 02:49:11Z–02:49:13Z。 |
| `GOV` | run `37876304122`，job `113645611356` (`governance`)，step `Run governance checks`；2026-10-09 02:49:05Z–02:49:16Z。 |

`T311` 与 `T312` 的原始 summary 都是 `89 failed, 7802 passed, 35 skipped, 11 deselected`；各提取到 89 个唯一 node IDs，经集合比较完全相同。下表中标记 `T311/T312` 的测试和错误均来自这两个 job 的失败日志。错误计数不是彼此独立的 root cause 计数。

状态等级：

- `CONFIRMED`：CI checkout / log 中的直接失败触发已确定；不自动代表设计责任方或长期根因已确定。
- `SUPPORTED` / `PROBABLE`：观察到稳定机制或较可能解释，但尚未完成因果追踪。
- `INSUFFICIENT_EVIDENCE`：日志证明了失败，不足以判断代码、fixture、测试意图或合同哪一方需要变化。
- `HUMAN_DECISION_REQUIRED`：必须由对应 owner 明确合同、数据源或授权。

Issue 对照见 [ISSUE-REGISTER.md](ISSUE-REGISTER.md)。`HEAD/WIP` 均指本轮核对的 branch HEAD 与当前工作树，不把 WIP 视作 CI checkout。

## CI 失败簇

### RC-CI-01 — M06 Authority 模块仅在 WIP，不在 CI HEAD（15）

- **Issue / 证据：** SF-CI-001、SF-ARCH-001。`T311/T312`：`tests/test_m06_production_strategy_authority.py` 的 `test_m06_valid_authority_grant`、`test_m06_missing_human_grant_rejected`、`test_m06_expired_authority_cannot_authorize`、`test_m06_revoked_authority_cannot_authorize`、`test_m06_certification_lineage_mismatch_rejected`、`test_m06_strategy_identity_mismatch_rejected`、`test_m06_path_a_bypass_rejected`、`test_m06_unknown_truth_rejected`、`test_m06_fail_truth_rejected`、`test_m06_valid_path_b_end_to_end`、`test_m18a_full_pass_allows_authority`、`test_m18c_eq_fail_blocks_authority`、`test_m18d_ef_unknown_blocks_authority`、`test_m18e_non_certified_blocks_authority`、`test_m18f_missing_grant_blocks_authority` 全部报 `ModuleNotFoundError: sigforge.application.production_authority_gate`。
- **等级 / HEAD-WIP：** `CONFIRMED`（缺模块是直接失败原因）。HEAD 不含 `src/sigforge/application/production_authority_gate.py`；该文件当前 untracked 存在于工作树，不属于 CI checkout。
- **影响 / 合同：** Candidate/Certification → Production Authority；human grant、CERTIFIED lineage、UNKNOWN/FAIL fail-closed、不得由 CERTIFIED 单独越过 authority。高风险 production-authorization 边界。
- **最小边界 / 禁止捷径：** 先由 owner 归属并审查现存 WIP，再决定将 authority producer 作为何种获批实现纳入后续 HEAD；不得仅为导入成功而空壳模块、跳过 M06 或降低 grant/lineage 校验。
- **验收 / 依赖：** 对上述 15 个案例定向验证正例与拒绝例，再验证干净 checkout 中 M06 模块随同批准实现可导入。依赖 WIP 所有权和 Production Authority 合同 owner 决定；本轮不改动。

### RC-CI-02 — M07 期待的 canonical-authority helper 不在 CI HEAD（5）

- **Issue / 证据：** SF-CI-001、SF-ARCH-001。`T311/T312`：`tests/test_m07_trade_intent_closure.py::test_m19a_active_authority_allows_decision_and_intent`、`test_m19b_missing_authority_blocks_decision`、`test_m19c_certified_alone_cannot_bypass_authority`、`test_m19d_wrong_strategy_identity_blocks_decision`、`test_m19e_expired_authority_blocks_decision` 报 `ImportError: cannot import name 'decide_with_canonical_authority'`。
- **等级 / HEAD-WIP：** `CONFIRMED`（CI HEAD 的 import 失败）；当前 dirty `strategy_engine/authority.py` 工作树版本定义该 helper，并导入 RC-CI-01 的 untracked module；dirty 修改不在 CI checkout。
- **影响 / 合同：** canonical Authority → StrategyDecision；错误 candidate/expired grant/CERTIFIED-only bypass 必须继续被拒绝。
- **最小边界 / 禁止捷径：** 将测试与获批 helper 的接口/实现版本对齐；不得删除 helper 的 mandatory-authority 约束或将认证状态等同于有效 authority。
- **验收 / 依赖：** 上述 5 个 M19 node IDs 在干净 HEAD 定向通过，另检查缺 grant、过期和错误 strategy identity 拒绝。依赖 RC-CI-01 的模块路径决策及 WIP owner。

### RC-CI-03 — `canonical_submission` 路径仅在 WIP，不在 CI HEAD（5）

- **Issue / 证据：** SF-CI-001、SF-ARCH-001。`T311/T312`：`tests/test_m20_tradeintent_policy_risk_hitl.py::test_m20f_no_direct_oms_bypass` 报 `FileNotFoundError: .../canonical_submission.py`；`tests/test_m21_execution_admission_oms_boundary.py::test_m21a_valid_admission_reaches_oms_boundary`、`test_m21b_missing_admission_rejected`、`test_m21c_denied_admission_rejected`、`test_m21d_stale_attempt_rejected` 报 `ModuleNotFoundError: sigforge.application.canonical_submission`。
- **等级 / HEAD-WIP：** `CONFIRMED`。HEAD 不含该模块；当前工作树有 untracked `src/sigforge/application/canonical_submission.py`，CI checkout 不包含。相关 tests 在 HEAD。
- **影响 / 合同：** C07/C08 admission、attempt reservation 与 OMS 唯一入口；直接关系 no-bypass 与一次性 attempt。
- **最小边界 / 禁止捷径：** owner 明确 WIP 是否要成为正式 ingress，再把正确 source/test slice 一起授权；不能通过删 `test_m20f`、绕过 admission 或直接调用 OMS 来消除失败。
- **验收 / 依赖：** 五个 node IDs 在无订单副作用的 isolated tests 中验证 valid/denied/stale/bypass 结果；依赖 WIP 归属及 C06/C07/C08 owner。

### RC-CI-04 — CI checkout 缺少研究数据 / 历史运行工件（7）

- **Issue / 证据：** SF-CI-002，部分关联 SF-RESEARCH-001。`T311/T312`：`tests/test_h03v1_dataset.py::test_dataset_present_and_monotonic`、`test_dataset_identity_verifies`、`test_dataset_ref_carries_futures_market`、`test_fetch_provenance_present`、`test_event_population_symmetric_and_sufficient` 报对应 `data/foundation_runs/h03-v1/dataset/{bars.jsonl,dataset_manifest.json,fetch_provenance.json}` 的 `FileNotFoundError`；`tests/test_m14_b1_economic_truth_production.py::test_m27a_real_evidence_eq_independent_fail` 缺 `data_runs/real-validation-solusdt-1h/20261008T155405Z/entry/evidence/alpha_evidence.json`；`tests/test_research_basis_carry.py::test_fingerprint_verifier` 缺 `data/basis_research/normalized_basis_1h_common.csv`。
- **等级 / HEAD-WIP：** `CONFIRMED`（CI checkout 中路径缺失是直接原因）；其中 SOL alpha evidence 当前是 untracked WIP，H03 dataset bars 在当前工作树也不存在。其他研究工件是否为 fixture、生成结果或受保护历史，需各 owner 确认。
- **影响 / 合同：** Research dataset identity、EconomicSample/provenance、basis carry。H03 是保护历史；缺数据不能被误判为来源批准。
- **最小边界 / 禁止捷径：** 对每项决定使用小型明确 test fixture，还是另设有授权、可取得真实输入的 integration lane；fixture 不伪装成 H03 历史数据。禁止提交全部 `data/`、复用 untracked 实盘样本或重跑 H03 来补 CI。
- **验收 / 依赖：** 对这 7 项验证失败路径与 fixture identity；若依赖真实/受保护产物，先由数据 owner 批准其可分发性和来源。否则以 deterministic temporary fixture 做定向验证。

### RC-CI-05 — Claim 测试所需的 universe 文件不在 CI checkout（19）

- **Issue / 证据：** SF-CI-002、SF-CI-001。`T311/T312`：`test_md_claim_qualification.py` 三项（`test_full_claim_multi_symbol_panel`、`test_nine_symbol_panel_fails_closed`、`test_verdict_to_qualification`），`test_me_certification_path.py` 三项（`test_insufficient_yields_no_candidate`、`test_no_candidate_no_package_no_certification`、`test_qualified_fixture_cannot_form_candidate_under_wiring_policy`），`test_vs02c_claim_plane.py` 十三项（`test_t1_evidence_to_claim_measurement`、`test_t2_submission_persisted_with_binding`、`test_t3_real_verdict_insufficient`、`test_t4_verdict_to_qualification`、`test_t7_wrong_hypothesis_no_rows`、`test_t8_trace_mismatch_rejected`、`test_t9_universe_mismatch_rejected`、`test_t10_submission_binds_dataset`、`test_t11_missing_panel_fails_closed`、`test_t12_no_legacy_rows_in_run_ledger`、`test_t13_deterministic_replay`、`test_t14_provenance_complete`、`test_t15_no_synthetic_submission`）均报 `ClaimAdapterError: CLAIM_UNIVERSE_MISSING`。
- **等级 / HEAD-WIP：** `CONFIRMED`。HEAD 无 `data/universe/binance_spot_v1.json`；本地同路径存在但被 `.gitignore:9:data/` 忽略。`claim_plane_adapter.read_universe_fingerprint()` 在 `claim_plane_adapter.py:141-153` 对文件不存在显式 fail-closed。
- **影响 / 合同：** Claim / Qualification 的 universe version 与 fingerprint；不得凭空生成 fingerprint，也不得退化为任意 universe。
- **最小边界 / 禁止捷径：** 数据/Research owner 决定权威版本化 universe 的来源和分发方式；测试侧使用明确、固定、可校验的 contract fixture 或批准的数据工件。不得将本地 ignored universe 悄悄纳入 master、造空文件或全局 mock claim plane。
- **验收 / 依赖：** 这 19 项能在隔离 test environment 读取预期 universe identity；正确拒绝错误版本/错 fingerprint；依赖 universe owner 及数据发布决策。路径/数据决定未完成前保持部分阻塞。

### RC-CI-06 — 普通测试直接请求 Binance metadata，网络失败（3）

- **Issue / 证据：** SF-CI-002、SF-CI-001。`T311/T312`：`tests/test_slice_a_canonical_entry.py::test_f_real_data_smoke`、`tests/test_vs02b_real_research_foundation.py::test_t1_real_data_dataset_identity`、`::test_t2_replay_and_run_from_real_data` 均报 `ccxt.base.errors.NetworkError: binance GET https://api.binance.com/api/v3/exchangeInfo`。相关源码显示调用 `canonical_research_entry` / `fetch_bars` 时未传入 static source；测试本身要求 live public data。
- **等级 / HEAD-WIP：** 外网请求失败 `CONFIRMED`；CI 不稳定的结构性风险 `SUPPORTED`；本次上游错误究竟是 outage、DNS、限流或其他原因 `INSUFFICIENT_EVIDENCE`。这些测试和 source 在 HEAD，无相关 WIP 归因。
- **影响 / 合同：** Research 数据源适配和数据 identity；不涉及订单或账户，但普通 test suite 依赖公网。
- **最小边界 / 禁止捷径：** 将 deterministic orchestration 断言与显式 live integration smoke 分开；复用已有 `StaticOHLCVSource` 用于无网覆盖，并让真实 Binance adapter 测试有单独、明确的选择入口。禁止全局 mock 所有交易所，禁止直接删除真实 source coverage。
- **验收 / 依赖：** 三个测试的普通 CI 路径在无公网条件下可重复；至少保留可显式运行的 real-network smoke。移出默认 CI 需测试 owner 决定；本轮没有请求 Binance。

### RC-CI-07 — `hourly_research_cycle` 的 decision identity 不匹配（6）

- **Issue / 证据：** SF-CI-003。`T311/T312`：`tests/test_hourly_research_cycle.py::test_certified_version_produces_decision_and_intent`、`test_cycle_agrees_with_sanctioned_resolver`、`test_certified_version_without_evidence_fails_closed`、`test_uncertified_or_mismatched_bindings_are_refused`、`test_stale_or_gapped_window_fails_closed_without_intent`、`test_recertification_is_definitional_not_hourly` 均报 `DecisionStoreError: DECISION_ID_TAMPERED`。
- **等级 / HEAD-WIP：** 失败码 `CONFIRMED`；其根因是错误 producer、过时 fixture、定义性 payload 变化还是合同冲突为 `INSUFFICIENT_EVIDENCE`。
- **影响 / 合同：** Decision 内容地址 identity 与证据绑定。禁止放宽 tamper detection。
- **最小边界 / 禁止捷径：** 对照权威 decision producer、canonical payload、store verifier 和各 fixture 的生成顺序，只改 owner 确认的单一层。
- **验收 / 依赖：** 六项针对合法 decision、tampered payload、stale window 分别验证；需要 decision contract owner 定责。

### RC-CI-08 — Production StrategyDecision provenance 无法解析（5）

- **Issue / 证据：** SF-CI-003。`T311/T312`：`tests/test_production_strategy_decision.py::test_complete_provenance_is_accepted_and_persisted`、`test_decision_id_is_the_canonical_payload_fingerprint`、`test_recording_timestamp_does_not_change_identity`、`test_produced_decision_is_consumable_by_the_c06_seam`、`test_symbol_mismatch_is_refused`。前四个报 `STRATEGY_DECISION_PROVENANCE_INVALID:RESEARCH_PROVENANCE_UNRESOLVABLE`；symbol 测试期望 `SYMBOL_MISMATCH`，实际先触发同一 provenance 错误。
- **等级 / HEAD-WIP：** 日志症状 `CONFIRMED`；resolver 必须变更还是 fixture 缺合法来源，`INSUFFICIENT_EVIDENCE`。`production_strategy_decision.py` 当前有 tracked dirty 修改；远程 CI 只运行 HEAD 版本。
- **影响 / 合同：** Research provenance、Decision identity、C06 consume；不能为迁就错误文本而跳过 provenance。
- **最小边界 / 禁止捷径：** 先逐条核对 fixture 的 source refs 与 HEAD resolver 认可的 canonical records；保持缺 provenance 时 fail-closed。
- **验收 / 依赖：** 给定合法 provenance 的四项通过，缺失/错配用例得到合同规定错误；owner 裁定 field/lookup 的权威来源。

### RC-CI-09 — Evaluation identity / run facts 结果分歧（3）

- **Issue / 证据：** SF-CI-003。`T311/T312`：`tests/test_research_evaluation_identity.py::test_real_two_runs_not_comparable_dataset` 实际返回 `COMPLETE_RUN`，预期 `DATASET_MISMATCH`；`::test_real_self_compare_comparable` 实际 `NOT_COMPARABLE`，预期 `COMPARABLE`；`::test_real_read_facts_e2e` 报 `RUN_FACTS_UNREADABLE:run_manifest.json`。
- **等级 / HEAD-WIP：** 结果与异常 `CONFIRMED`；dataset comparability contract 与 on-disk run shape 哪方不符 `INSUFFICIENT_EVIDENCE`。CI 上执行的是 HEAD，不代表日志中的 “real” 指有当前生产交易。
- **影响 / 合同：** run identity、dataset/replay comparability、Evaluation 只读事实；与经济真相、生产资格分开。
- **最小边界 / 禁止捷径：** 对照固定目录布局和比较函数的实际输入绑定；不生成可比假数据、不把缺 manifest 变为成功。
- **验收 / 依赖：** self-compare / dataset mismatch / 缺 facts 三个定向测试各自反映合同；依赖 Evaluation identity owner。

### RC-CI-10 — P5 continuity 无连续记录，fail-closed（1）

- **Issue / 证据：** SF-CI-001、SF-GOV-001。`T311/T312`：`tests/test_p5_continuity.py::test_init_anchors_chain_on_real_evidence` 实际 `P5_FAIL_CLOSED`，测试预期 `P5_IN_PROGRESS`。`GOV` 同时报缺少 2026-08-31、09-01、09-02、09-03 的链，并要求新的人类批准 day-0 chain。
- **等级 / HEAD-WIP：** 连续性缺口与 fail-closed 结果 `CONFIRMED`；能否建立新链/谁批准 `HUMAN_DECISION_REQUIRED`。
- **影响 / 合同：** P5 frozen continuity 和治理证据。不能将缺历史视为单纯 fixture defect。
- **最小边界 / 禁止捷径：** 只在授权人批准后从新 day-0 建立新链；不改写/补造缺失日期，不改变 frozen history。
- **验收 / 依赖：** 经批准的新链起点/来源由 continuity owner 签核，再定向验证状态转移与历史完整性；在授权前不进行数据补写。

### RC-CI-11 — Alpha evaluation 聚合断言（2）

- **Issue / 证据：** SF-CI-001（待进一步归入具体 issue）。`T311/T312`：`tests/test_alpha_evaluation.py::test_window_filtering` 期望 `samples == 0`，实际 `15`；`tests/test_alpha_validation_pipeline.py::test_outcome_records_feed_alpha_decision_and_bandit` 期望包含 `drill`，实际 `AlphaScoreSet(scores={})`。
- **等级 / HEAD-WIP：** 失败值 `CONFIRMED`；窗口过滤和 producer/consumer 的业务原因 `INSUFFICIENT_EVIDENCE`。
- **影响 / 合同：** legacy alpha evaluation / aggregation；没有证据表明它属于 canonical Research Qualification 或真实经济收益。
- **最小边界 / 禁止捷径：** 对照窗口时间边界、ledger kind、score inclusion 输入；不得改 expected values 仅求绿灯或将整个 alpha evaluation skip。
- **验收 / 依赖：** 两例按合同边界定向验证；需 alpha evaluation owner。

### RC-CI-12 — Bootstrap authorization materialization / append-only assertion（2）

- **Issue / 证据：** SF-CI-001。`T311/T312`：`tests/test_bootstrap_measurement_materialization.py::test_t3_authorization_is_materialized_and_matches_authorized_scope` 报 `assert None is not None`；`::test_t3_store_is_append_only_for_authorizations` 报预期路径不存在。
- **等级 / HEAD-WIP：** 失败症状 `CONFIRMED`；materializer/store 的 owner 接线还是 stale fixture 不明，`INSUFFICIENT_EVIDENCE`。
- **影响 / 合同：** bootstrap measurement authorization scope 与 append-only persistence。
- **最小边界 / 禁止捷径：** 核对 producer 对真实有效 authorization 的物化时点、目标存储路径与 fixture 初始化；不得放宽 authorization fields 或删除 append-only 断言。
- **验收 / 依赖：** 正确 scope 写入、重复授权不覆盖、错误授权拒绝；需 bootstrap measurement owner。

### RC-CI-13 — C06 / convergence foundation assembly 失败（2）

- **Issue / 证据：** SF-CI-001、SF-CI-003。`T311/T312`：`tests/test_c06_strategy_decision_to_trade_intent.py::test_c06_offline_foundation_chain_stops_at_trade_intent` 与 `tests/test_core_convergence_remediation.py::test_offline_foundation_chain_resolves_back_to_research` 报 `FoundationAssemblyError: FOUNDATION_ASSEMBLY_FAILED`。
- **等级 / HEAD-WIP：** 异常已确认；底层具体 dependency/identity failure 在 summary 未展开，故 `INSUFFICIENT_EVIDENCE`。
- **影响 / 合同：** Research → Decision/TradeIntent 的离线 foundation chain；必须在 TradeIntent 处止步，不能接触 OMS。
- **最小边界 / 禁止捷径：** 在授权的测试运行中沿原始 cause 解开 assembly error，再决定上游 fixture 或正确 caller；不吞 exception、不关闭 C06 gate。
- **验收 / 依赖：** 在零订单环境中可解析合法基础链并在 TradeIntent 结束，负例保持拒绝；依赖完整 traceback 和 owner review。

### RC-CI-14 — Decision ledger projection 形状不一致（1）

- **Issue / 证据：** SF-CI-001、SF-CI-003。`T311/T312`：`tests/test_decision_ledger.py::test_trade_decision_projection_links_prediction_intent_and_order` 的事件/投影数组实际值与预期值不同。
- **等级 / HEAD-WIP：** 比较失败 `CONFIRMED`；缺失/多余元素及其权威事件定义未从简略 summary 确认，`INSUFFICIENT_EVIDENCE`。
- **影响 / 合同：** Decision event projection / ledger trace，不可凭名称假设事件语义。
- **最小边界 / 禁止捷径：** 查看完整 assertion diff 与 projection contract 后逐事件定责；不得过滤事件或只改排序掩盖缺链接。
- **验收 / 依赖：** 合法 Prediction → Intent → Order 事件关系与拒绝边界均满足正式投影合同；需 ledger owner。

### RC-CI-15 — `experiment0` real-execution gate 返回行为不符（4）

- **Issue / 证据：** SF-CI-001、SF-CI-003；安全敏感。`T311/T312`：`tests/test_experiment0_cli.py::test_real_execution_gate_is_off`（实为 True）、`::test_proposal_and_real_execution_are_distinct_gates`（条件未区分）、`::test_real_gate_blocks_real_commands_without_enablement`（返回 None 而非 4）、`::test_real_execution_commands_fail_closed`（返回 2 而非 4）。
- **等级 / HEAD-WIP：** 失败结果 `CONFIRMED`；是 CLI exit contract、默认配置、fixture 或被测函数与调用方分歧，`INSUFFICIENT_EVIDENCE`。
- **影响 / 合同：** 禁止未授权真实执行的 fail-closed gate；不得因测试红而让真实执行变宽松。
- **最小边界 / 禁止捷径：** 先比对 real-execution gate 正式合同、每个 CLI command 实际 guard 与显式 enablement fixture；只允许使拒绝更可靠或按已批准合同修正。
- **验收 / 依赖：** 默认 off、无 enablement 拒绝且稳定返回规范码；审批/real gate owner 必须复核。不能用 skip、环境变量隐式开启或放宽 real gate。

### RC-CI-16 — Generic confirm 的 pending intent identity 与测试预期冲突（1）

- **Issue / 证据：** SF-CI-001、SF-CI-003。`T311/T312`：`tests/test_experiment0_generic_confirm_block.py::test_generic_confirm_still_proceeds_when_no_intent_is_resolvable` 报 `ProductionExecutionAuthorityError: C08_PENDING_INTENT_IDENTITY_CHANGED`。
- **等级 / HEAD-WIP：** C08 拒绝错误 `CONFIRMED`；此例预期是否符合当前 pending identity 合同 `INSUFFICIENT_EVIDENCE`。
- **影响 / 合同：** C08 二次确认的 pending intent identity binding。
- **最小边界 / 禁止捷径：** 核对测试所存 pending record 和确认读取到的 identity；只有合同 owner 确认这是非 canonical generic path 才决定 expected behavior。不得略过 identity re-read。
- **验收 / 依赖：** identity 不变时行为符合批准合同，发生 drift 时继续拒绝；需 C08 owner。

### RC-CI-17 — Futures declaration budget validation 未拒绝两个边界值（2）

- **Issue / 证据：** SF-CI-001、SF-CI-003。`T311/T312`：`tests/test_futures_declaration_writer.py::test_writer_fails_closed_on_invalid_human_values[override8-ATTEMPT_CAP_EXCEEDS_REMAINING_UNIT_BUDGET]` 与 `[override9-SAMPLE_TARGET_EXCEEDS_REMAINING_VALID_BUDGET]` 均为 `DID NOT RAISE DeclarationWriterError`。
- **等级 / HEAD-WIP：** 两个 validation 行为失败 `CONFIRMED`；budget source/fixture 与检查遗漏点待读完整测试/合同，`INSUFFICIENT_EVIDENCE`。
- **影响 / 合同：** human declaration 的 attempt/sample 单位预算，防止超出批准范围。
- **最小边界 / 禁止捷径：** 对照预算派生公式、声明输入和错误类型；不删两个拒绝断言或扩大预算默认值。
- **验收 / 依赖：** 正常边界接受、两种超额分别拒绝；需 futures measurement owner。

### RC-CI-18 — Live startup 命令解析的 Namespace 缺少必需 decision ID（1）

- **Issue / 证据：** SF-CI-001、SF-CI-003。`T311/T312`：`tests/test_live_startup_truth_risk.py::test_cmd_trade_live_ensure_before_trade` 报 `AttributeError: 'Namespace' object has no attribute 'strategy_decision_id'`。
- **等级 / HEAD-WIP：** 异常已确认；CLI parser/command contract 的真实缺字段点尚未核验，`INSUFFICIENT_EVIDENCE`。
- **影响 / 合同：** live command 必须要求明确 canonical decision / truth preflight。
- **最小边界 / 禁止捷径：** 核对 parser 注册、Namespace construction 与 command contract；不得以默认空 ID 绕过 preflight。
- **验收 / 依赖：** 缺 decision ID 仍 fail-closed，合法显式 ID 才能进入 readiness check；需 live CLI owner。

### RC-CI-19 — Production evidence provider / eligibility 断言（3）

- **Issue / 证据：** SF-CI-001、SF-CI-003。`T311/T312`：`tests/test_production_evidence_wiring.py::test_provider_returns_certified_evidence`（provider 为 `None`）、`::test_provider_low_ci_returns_uncertified`（provider 为 `None`）、`::test_provider_feeds_certified_first_order_candidate`（`evidence_gate_passed=False`）。
- **等级 / HEAD-WIP：** 三个可观察值 `CONFIRMED`；provider 不存在是预期 fail-closed 还是 wiring defect，`INSUFFICIENT_EVIDENCE`。
- **影响 / 合同：** evidence provenance 与 certification/economic eligibility；不能为了 candidate 生成而填造 certified evidence。
- **最小边界 / 禁止捷径：** 对照合法 provider registry、输入 identity 与该测试意图；保持低 CI 或 missing evidence 不提升状态。
- **验收 / 依赖：** 合法 evidence provider 的身份链被接受，低 CI / 缺 evidence 不得变 Certified；需 evidence producer owner。

### RC-CI-20 — VS-02B qualification / tampered-artifact 测试结果异常（2）

- **Issue / 证据：** SF-CI-001、SF-CI-003。`T311/T312`：`tests/test_vs02b_real_research_foundation.py::test_t8_qualification_insufficient_honest` 报 `assert False`；`::test_n5_tampered_artifact_fails` 报 `StopIteration`。
- **等级 / HEAD-WIP：** 症状 `CONFIRMED`；前者 verdict/criterion 组合和后者 tampering fixture 的哪个环节无 artifact `INSUFFICIENT_EVIDENCE`。文件有 `_static_source` 与 synthetic test scaffolding；这些失败不是新增真实 ResearchRun 证据。
- **影响 / 合同：** Qualification `INSUFFICIENT` 语义与 tampered artifact fail-closed。
- **最小边界 / 禁止捷径：** 核对 fixture 产物目录/criterion 清单与 producer verdict；不可把 `INSUFFICIENT` 改 PASS 或在没找到被篡改对象时跳过篡改检查。
- **验收 / 依赖：** 正常不足样本返回 honest `INSUFFICIENT`；被篡改字段必拒绝；需 Qualification / VS-02B owner。

### 89 个 pytest failures 的分组计数

| 类别 | node 数 | 本登记册 |
|---|---:|---|
| HEAD 缺生产 Authority 模块、TradeIntent authority helper、canonical submission | 25 | RC-CI-01–03 |
| 研究 / basis / WIP 数据与运行工件缺失 | 7 | RC-CI-04 |
| universe 文件缺失 | 19 | RC-CI-05 |
| 实时 Binance metadata 请求失败 | 3 | RC-CI-06 |
| decision ID / research provenance / evaluation identity | 14 | RC-CI-07–09 |
| P5 continuity | 1 | RC-CI-10 |
| 其他行为与集成断言 | 20 | RC-CI-11–20 |
| **合计** | **89** | 20 个失败簇，不代表 20 个已确认根因 |

## Governance 失败

### RC-GOV-01 — 架构扫描报 `contracts -> layer7_evolution`

- **Issue / 证据：** SF-GOV-001。`GOV` 输出 `architecture_boundary.findings` 中 `src=contracts`、`dst=layer7_evolution`、message `new architecture violation: contracts -> layer7_evolution`，severity `BLOCK`、verdict `FAIL`。
- **等级 / HEAD-WIP：** finding/失败状态 `CONFIRMED`；摘要未定位具体源文件/符号/commit 导致该边，owner 与修复根因 `INSUFFICIENT_EVIDENCE`。
- **影响 / 合同：** layer ownership / module dependency boundary。
- **最小边界 / 禁止捷径：** 后续先让 architecture owner 从 CI 报告或工具输出定位具体 import，再按权威依赖方向修单个违规边；不得删治理检查、扩大允许边或仅改 baseline 掩盖新 violation。
- **验收 / 依赖：** 有精确 source path + owner 决定，目标层依赖图通过治理且单测/调用方兼容；必须由 architecture contract owner 复核。

### RC-GOV-02 — Readiness 因 P5 连续性缺失而 fail-closed

- **Issue / 证据：** SF-GOV-001、SF-OPS-001。`GOV` 报缺少 2026-08-31 至 2026-09-03 chain；`p5_status=P5_FAIL_CLOSED`、readiness `FAIL_CLOSED`，pending reason 要求 “a new human-approved day-0 chain”。
- **等级 / HEAD-WIP：** 当前报告 finding `CONFIRMED`；新链是否启动、由谁批准为 `HUMAN_DECISION_REQUIRED`。
- **影响 / 合同：** continuity chain 与 readiness evidence；冻结历史不可改写。
- **最小边界 / 禁止捷径：** 如 owner 批准，独立创建新的 day-0 chain；不补写缺失日、不伪造 evidence、不调整断言预期。
- **验收 / 依赖：** 获批的起点/证明可审计且 continuity verifier 接受；需 P5 owner 和审批人。

Governance JSON 还包含 23 个 vulture WARN；其 `dead_code_report` 子项 verdict 是 PASS，不列为失败根因，不授权删代码。

## Dependency-audit 与解析可重复性

### RC-DEP-01 — pip-audit 发现 `multidict 6.7.1` 漏洞

- **Issue / 证据：** SF-DEP-001。`DEP` 安装成功后 `pip-audit` 报 `Found 1 known vulnerability`，记录 `multidict 6.7.1   CVE-2026-104874 6.9.1`；同一安装日志显示 `multidict==6.7.1 (from ccxt>=4.0->sigforge==0.6.0)`。这是扫描结果，不是安装失败。Workflow 对其他 5 个明确 advisory 有 ignore 参数，但本 CVE 未被忽略。
- **等级 / HEAD-WIP：** scanner finding 与版本链 `CONFIRMED`；该包在 SigForge 当前运行环境中的具体可利用性 `NOT_CHECKED`。
- **影响 / 合同：** 运行依赖供应链与 CI 安全门。
- **最小边界 / 禁止捷径：** 经维护者决定 lock/constraints 格式后，将可解析依赖固定在修复版本范围并复核 Python/OS matrix；不得 ignore 该 CVE、只写一次性 workflow override，或宣称“未观察到利用”即已修复。
- **验收 / 依赖：** 3.11/3.12、Windows/Linux 实际安装同一批准依赖解析，pip-audit 不再报告该 advisory；需维护者批准依赖更新策略。

### RC-DEP-02 — 无受控解析 lock / constraints 的可重复性缺口

- **Issue / 证据：** SF-DEP-002。HEAD 的 `pyproject.toml` 声明 `requires-python >=3.11` 和范围依赖（如 `ccxt>=4.0`）；当前 `.github/workflows/ci.yml` 与 `governance.yml` 以 editable install 解析依赖。本轮 `rg --files` 对 `uv.lock`、`poetry.lock`、`Pipfile.lock`、requirements lock、constraints lock 搜索没有找到项目文件。
- **等级 / HEAD-WIP：** 配置事实 `CONFIRMED`；resolver 结果随未来发布时间漂移的风险 `SUPPORTED`，不能从一次运行推出每次必定变化。
- **影响 / 合同：** 开发、CI、dependency audit 的环境一致性。
- **最小边界 / 禁止捷径：** 选择一种现有 pip/CI-compatible lock 或 constraints 流程；不同时引入多个包管理器或锁文件，不在本轮添加新依赖。
- **验收 / 依赖：** clean checkout 在目标 Python/OS 下按同一 lock 安装，更新有审查，scanner 与 CI 消费同一解析；依赖维护者决定格式和更新节奏。

## 不应误判为失败或用来绕过失败的事项

- 3.11 / 3.12 相同 node ID 和相同统计，支持“不是只在某一个 Python minor 发生”的判断；不证明二者根因相同，也不能把两份 job 的 178 failures 相加。
- run 的 Windows、hard-gate 和 gitleaks 成功只证明各自 job 范围内通过。
- 本地存在 untracked source、universe 或研究 artifacts，不等于 CI HEAD 包含它们或它们已获批。
- 禁止全局 skip、扩大忽略列表、弱化 identity/provenance、移除治理检查、全量 mock 外部服务、伪造 universe fingerprint、回填 P5、重用保护数据、以合成 PASS 替代研究输入。
- 当前登记册是失败 root-cause analysis 的静态 checkpoint。各 `INSUFFICIENT_EVIDENCE` 组需在获批 IMPLEMENT 后定向复现、读完整相关测试/合同和追查完整 traceback；本轮没有执行这些验证。
