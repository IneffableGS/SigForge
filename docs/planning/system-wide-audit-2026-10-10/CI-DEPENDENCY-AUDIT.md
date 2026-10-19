# 远程 CI、依赖与治理审计

> **DRAFT — NOT APPROVED。只读证据；没有修复 CI 或依赖。**

审计日期：2026-10-10；分支 `master`；本地/远程 HEAD `139eef6ea6acc46680540503c587b11ab99b99c9`。审计开始时工作区有 28 tracked modifications、231 untracked 项；远程 CI checkout 按 SHA 判断，不把 dirty WIP 当作远程能力。证据来源：只读 Git remote/branch 信息、GitHub CLI runs/jobs/logs、仓库 workflow 与 dependency metadata、OSV/PyPI 来源。`FACT` 是日志/配置/advisory 直接信息；`PROBABLE_CAUSE`/`INSUFFICIENT_EVIDENCE` 保留推断和未知。未在本机安装依赖或重跑测试/CI；未修复 workflow/包，也未运行服务、研究或交易。未决项：89 个失败的完整逐用例归属、governance finding 的 owner 复核、后续新 run 状态；本文只适用于本 SHA 与查询时点。

校准注记：28/231 是 2026-10-10 15:12 的历史 workspace snapshot；16:11:11 新快照为 28 tracked modified paths、240 untracked file paths，HEAD / origin/master 未变。本轮重新读取两个 test job、dependency-audit 与 Governance 的原始失败日志，两个 Python job 的 89 node IDs 与 summary 完全相同。失败簇、WIP/HEAD 路径对照及候选验收见 [CI-ROOT-CAUSE-REGISTER.md](CI-ROOT-CAUSE-REGISTER.md)；不要把本文的类别统计解释为独立根因个数。

## 远程身份与检查范围

- Local remote: `origin = git@github.com:IneffableGS/SigForge.git`。
- `git rev-parse HEAD`: `139eef6ea6acc46680540503c587b11ab99b99c9`，分支 `master`。
- 只读 GitHub branch API `repos/IneffableGS/SigForge/branches/master` 返回同一 SHA。
- 按 `master` 查询最近 15 条 push runs，最新 current-SHA CI 是 2026-10-09 02:48:25Z 开始、03:08:00Z 完成的 run [37876304091](https://github.com/IneffableGS/SigForge/actions/runs/37876304091)，结论 failure。查询列表中没有同 SHA 的后续成功 run；此为查询时最近运行状态，不代表之后永远不会变化。
- Governance run [37876304122](https://github.com/IneffableGS/SigForge/actions/runs/37876304122) 为同一 SHA、同一 push，02:48:25Z 开始、02:49:19Z 结束，failure。
- 日志通过只读 GitHub CLI 读取。未根据 badge/summary 猜测错误。公开 unauthenticated REST 请求对私有/受限 Actions 资源返回 404；使用已认证 `gh api` 才能读取本仓库详情。

## CI run 37876304091

workflow: `.github/workflows/ci.yml`。该 workflow 定义 Python 3.11/3.12 matrix 主测试、Windows-only、live MVP hard gate、gitleaks 与 dependency audit（`ci.yml:14-26,35-58,67-77,109-122`）。触发类型：push。

| Job | Job ID | 结果 | 证据 |
|---|---:|---|---|
| `test-windows (3.11)` | 113645611367 | success | 02:48:28Z–02:52:20Z |
| `test (3.11)` | 113645611423 | failure | 02:48:28Z–03:03:40Z；失败 step `Run tests with coverage` |
| `test (3.12)` | 113645611434 | failure | 02:48:28Z–03:07:59Z；相同步骤、相同主要失败集合 |
| `live-mvp-hard-gate` | 113645611455 | success | 02:48:28Z–02:49:33Z；该 job 通过，不等于系统 E2E / 生产授权 |
| `gitleaks` | 113645611469 | success | 02:48:28Z–02:48:40Z |
| `dependency-audit` | 113645611494 | failure | 02:48:28Z–02:49:15Z；pip-audit step |

3.11 pytest 汇总：**89 failed / 7802 passed / 35 skipped / 11 deselected**。对两个失败 job 的完整失败摘要各提取到 89 条 `FAILED tests/...`，并按唯一 pytest node id 比较，3.11/3.12 均为 89 个且没有差异。因此“Python 3.11 兼容性故障”不是日志支持的解释。失败发生在 test step 的 pytest 执行期间，不是纯粹 coverage threshold 的摘要错误。

### 精确失败分组（test file / node / 症状）

| 数量 | 失败用例 / 直接症状 | 归因状态 |
|---|---|---|
| 25 | `test_m06_production_strategy_authority.py` 15 项：`ModuleNotFoundError: sigforge.application.production_authority_gate`；`test_m07_trade_intent_closure.py` 5 项：当前 HEAD 找不到 `decide_with_canonical_authority`；`test_m20_tradeintent_policy_risk_hitl.py::test_m20f_no_direct_oms_bypass` 找不到 `src/sigforge/application/canonical_submission.py`；`test_m21_execution_admission_oms_boundary.py` 4 项：`ModuleNotFoundError: canonical_submission`。 | **对 CI 当前 HEAD 的缺文件/符号症状 `CONFIRMED_ROOT_CAUSE`。** 本地 dirty `strategy_engine/authority.py` 在工作树第 73 行有未提交 helper，但 helper 又导入 untracked `production_authority_gate.py`；`canonical_submission.py` 也是 untracked。它们都不属于 CI checkout，也没有作为一套完整链路在本地执行验证。 |
| 7 | `test_h03v1_dataset.py` 5 项找不到 `data/foundation_runs/h03-v1/dataset/{bars.jsonl,dataset_manifest.json,fetch_provenance.json}`；`test_m14_b1_economic_truth_production.py::test_m27a_real_evidence_eq_independent_fail` 找不到 `data_runs/real-validation-solusdt-1h/20261008T155405Z/entry/evidence/alpha_evidence.json`；`test_research_basis_carry.py::test_fingerprint_verifier` 找不到 `data/basis_research/normalized_basis_1h_common.csv`。 | 对应 FileNotFoundError 为 **`CONFIRMED_ROOT_CAUSE`**。为什么这些 fixture/历史工件被测试当作必需输入、是否应改用 fixture 或受控 integration data，需由各测试 owner 决定。 |
| 19 | `test_md_claim_qualification.py` 3 项、`test_me_certification_path.py` 3 项、`test_vs02c_claim_plane.py` 13 项均报 `ClaimAdapterError: CLAIM_UNIVERSE_MISSING`。`claim_plane_adapter.read_universe_fingerprint()` 读 `data/universe/binance_spot_v1.json`（`claim_plane_adapter.py:141-148`）；当前本地该文件存在但不被 Git 跟踪，`git check-ignore -v` 命中 `.gitignore:9:data/`。 | 该 CI checkout 缺所需 universe 文件是 **`CONFIRMED_ROOT_CAUSE`**。将权威 universe 合同/fixture 放入版本控制或采用显式外部输入，是治理/测试数据决策；不能给缺失文件伪造 fingerprint。 |
| 3 | `test_slice_a_canonical_entry.py::test_f_real_data_smoke` 与 `test_vs02b_real_research_foundation.py::test_t1_real_data_dataset_identity`、`::test_t2_replay_and_run_from_real_data` 请求 `https://api.binance.com/api/v3/exchangeInfo`，报 `ccxt.base.errors.NetworkError`。 | 请求失败这一症状已确认；上游 outage、DNS、限流或用例应否依赖实时服务 **`INSUFFICIENT_EVIDENCE`**。这些实时依赖使 test job 非确定性属 `PROBABLE_CAUSE`。 |
| 14 | `test_hourly_research_cycle.py` 6 项 `DECISION_ID_TAMPERED`；`test_production_strategy_decision.py` 4 项 `RESEARCH_PROVENANCE_UNRESOLVABLE`、另有 `test_symbol_mismatch_is_refused` 错误文本不匹配；`test_research_evaluation_identity.py` 2 项比较结果不符，1 项 `RUN_FACTS_UNREADABLE:run_manifest.json`。 | 错误/断言明确，具体哪一方与获批 identity/provenance contract 漂移仍需按测试/输入逐项核对：**`INSUFFICIENT_EVIDENCE`，不可归因单一根因**。 |
| 1 | `test_p5_continuity.py::test_init_anchors_chain_on_real_evidence` 实际为 `P5_FAIL_CLOSED`，测试期望 `P5_IN_PROGRESS`；相关治理 finding 记录缺少 2026-08-31 至 2026-09-03 chain。 | fail-closed 结果明确；是否由历史证据缺口造成以及补链人是谁，须人工/合同 owner 决定。不得填造历史连续性。 |
| 20 | 其余具体用例：`test_alpha_evaluation.py::test_window_filtering`、`test_alpha_validation_pipeline.py::test_outcome_records_feed_alpha_decision_and_bandit`；`test_bootstrap_measurement_materialization.py` 两项授权 materialization/append-only 断言；`test_c06_strategy_decision_to_trade_intent.py`、`test_core_convergence_remediation.py` foundation assembly；`test_decision_ledger.py::test_trade_decision_projection_links_prediction_intent_and_order`；`test_experiment0_cli.py` 4 项 real-execution gates；`test_experiment0_generic_confirm_block.py::test_generic_confirm_still_proceeds_when_no_intent_is_resolvable` identity changed；`test_futures_declaration_writer.py` 两项 invalid budget 未拒绝；`test_live_startup_truth_risk.py::test_cmd_trade_live_ensure_before_trade` 缺 Namespace 字段；`test_production_evidence_wiring.py` 3 项 provider/evidence gate 断言；`test_vs02b_real_research_foundation.py::test_t8_qualification_insufficient_honest` 与 `::test_n5_tampered_artifact_fails`。 | 日志给出各自 assertion/exception，但这一组合并不同根：保留为 **`INSUFFICIENT_EVIDENCE`**，需要逐合同和 fixture 定责。 |

分组总数：25 + 7 + 19 + 3 + 14 + 1 + 20 = **89**。这些是错误簇，不应因表格分组被误读为一个 root cause。issue register：SF-CI-001/002/003 与 SF-GOV-001。

任何测试失败都必须保持可见；不要改变测试语义来获得绿色。分类和行动项见 [ISSUE-REGISTER.md](ISSUE-REGISTER.md)：SF-CI-001、SF-CI-002。

## dependency-audit

- 实际工具：workflow `.github/workflows/ci.yml` 的 `pip-audit` step。
- 解析/扫描报告：安装流程本身完成；失败由扫描发现解析到的传递依赖漏洞，而非安装失败。
- 具体结果：`multidict 6.7.1` 命中 CVE-2026-104874；OSV/GHSA-54p9-h82j-f925 影响范围 `>=6.7.0,<6.9.1`，修复版本 6.9.1。
- 依赖关系：`aiohttp 3.14.4` 声明 `multidict >=4.5,<7.0`；`multidict` 不是 `pyproject.toml` 直接依赖。扫描器忽略本地 editable `sigforge==0.6.0`，因为没有对应 PyPI 发布包。
- 更新建议不是本次实施：先核对 Python 3.11/3.12 与所有平台的依赖兼容范围，再以可审查的解析锁固定版本；之后跑完整安全审计。不能将 advisory 排除来代表修复。
- 证据来源：该 workflow job 的 pip-audit 完整输出；[OSV GHSA-54p9-h82j-f925](https://osv.dev/vulnerability/GHSA-54p9-h82j-f925)、[PyPI aiohttp 3.14.4](https://pypi.org/project/aiohttp/3.14.4/)、[PyPI multidict](https://pypi.org/project/multidict/)。

在本次限定文件检查中没有发现 `uv.lock`、`poetry.lock`、`Pipfile.lock`、requirements pin 或 constraints lock；`pyproject.toml` 的依赖范围较宽。系统环境内有 Python 3.11.9；完整安装/求解没有在本轮重跑。

## Governance run 37876304122

- job `governance`，ID `113645611356`，step `Run governance checks` 失败。
- 报告包含：`contracts -> layer7_evolution` 架构边界违规；P5 continuity 缺 2026-08-31 至 2026-09-03 日期链，并要求新的 human-approved day-0 chain。
- 报告另列 23 项 vulture WARN。它们是警告项，不应误报为导致该次 job 失败的 root cause。
- 状态：failure 事实和报告所列 finding 已确认；具体违反路径、权威来源以及补 continuity 的批准人仍需 owner 复核。
- 不允许为绿灯而伪造历史连续性、移除合同或将 WARN 改作 PASS。见 SF-GOV-001。

## CI 结论分类

| 项目 | 分类 | 理由 |
|---|---|---|
| `test (3.11)` / `test (3.12)` | `CURRENT_FAILURE` | 当前 master SHA 的同一 push run 失败，且无后续同 SHA 成功 run。 |
| Tests 的多类别失败 | `INSUFFICIENT_EVIDENCE`（整体 root cause）；部分症状为 `PROBABLE_CAUSE` | 已读取日志，但失败集合混合且类别不同。 |
| `dependency-audit` 的 multidict advisory | `CONFIRMED_ROOT_CAUSE` | `pip-audit` 日志报告具体包版本和 advisory。 |
| Governance | `CURRENT_FAILURE` | 同 SHA push workflow 失败并报告明确 finding；每个 finding 的 owner/root cause 仍需复核。 |
| 旧 master push failures | `HISTORICAL_FAILURE_NOT_CURRENT` | 例如 2026-10-08 SHA `a2486d7...` 的 run `37812793849`；不是当前 SHA 运行。 |
| 远程网络/权限 | 当前读取成功 | unauthenticated Actions API 返回 404；已认证 GitHub CLI 读取 run/jobs/logs 成功，不把前者伪装成仓库状态。 |

## 未做

没有 rerun CI、修改 workflow、升级包、刷新 lock、修测试或向远程写入。结论截至本次查询；如果之后 master 有新提交/新运行，必须更新 SHA 与 run ID 后再使用本文。
