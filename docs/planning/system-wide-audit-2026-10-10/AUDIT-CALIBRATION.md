# 审计校准与事实交叉表

> **DRAFT — NOT APPROVED。只读证据校准，不是实现授权、正式合同、治理决定或生产准入。**
>
> 校准日期：2026-10-10。当前快照：2026-10-10 16:11:11 +08:00。适用 HEAD：`139eef6ea6acc46680540503c587b11ab99b99c9`。

## 结论

**状态：PARTIAL。** 本轮重新核验了 Git / remote 基线、既有 Actions runs、CI/Governance 原始失败摘要，以及相关审计材料和限定源码路径；未运行测试、构建、静态检查、服务、容器、研究、采集、testnet 或交易。全周期运行结论仍是 **未证实**，而不是 PASS。

仓库 HEAD 与 `origin/master` 仍一致，旧 run 仍是 master 上可见的最新 CI 和 Governance run。旧系统审计文档记录的 28 个 tracked dirty paths 没变，但当前 `--untracked-files=all` 快照为 240 个 untracked file paths，而原审计在 15:12 记录 231 个。旧数字作为历史快照保留；不能把当前 240 个路径或任何 untracked / dirty 内容并入 HEAD 事实。

## 证据等级与时点

- `CONFIRMED`：本轮读取到的 Git 状态、HEAD 内容、远程 run/job/log 直接支持该事实。
- `SUPPORTED`：已有审计材料或限定静态路径支持，但运行范围、身份或时点仍有明确限制。
- `PROBABLE`：症状/结构支持解释，但完整根因尚未逐层确认。
- `INSUFFICIENT_EVIDENCE`：本轮材料不能区分多个合理解释。
- `CONTRADICTED`：与同范围、更新且更直接的证据冲突。
- `HUMAN_DECISION_REQUIRED`：只能由合同/数据/研究/治理 owner 或审批人裁定。
- `NOT_CHECKED`：本轮未查。

时间口径：上一轮系统级静态审计材料的基线时间为 15:12:13，矩阵/登记册/CI 报告在 15:34–15:37 写入；本轮重新捕获本地状态于 16:11:11，并查询 GitHub 远端 run/log。对未逐个重读的代码路径，表中引用上一轮矩阵节点，不声称 16:11 重新审计了该模块。CI 的实际执行时间为 2026-10-09。

## 当前基线与远程证据

| 项目 | 等级 | 本轮核验结果 |
|---|---|---|
| 分支 / 本地 HEAD | `CONFIRMED` | `master` / `139eef6ea6acc46680540503c587b11ab99b99c9`。与旧审计记录一致。 |
| remote 配置 / 远程 master | `CONFIRMED` | `origin` 为 `git@github.com:IneffableGS/SigForge.git`；只读 branch API 返回 `origin/master` SHA 与本地 HEAD 相同。没有 fetch、checkout 或写入远端。 |
| tracked dirty | `CONFIRMED` | 28 个 tracked paths 均为 unstaged modified（`git status --porcelain=v1` 的 ` M`）；本轮没有把这些文件归属给 HEAD。 |
| untracked | `CONFIRMED` | `git status --porcelain=v1 --untracked-files=all` 返回 240 个 untracked file paths；旧审计的 231 是 15:12 的历史数字，不是当前快照。计数不涵盖 ignored files。 |
| 审计 DRAFT 目录 | `CONFIRMED` | `docs/planning/system-wide-audit-2026-10-10/` 已存在；本轮开始时其中九份既有报告均为 untracked。`SESSION-HANDOFF.md` 是实际 handoff 名称。 |
| CI run | `CONFIRMED` | `37876304091`，HEAD 与当前一致，2026-10-09 完成 `failure`；本轮 `gh run list --branch master --limit 10` 未见更晚的 master CI。 |
| Governance run | `CONFIRMED` | `37876304122`，同一 HEAD，2026-10-09 完成 `failure`；未见更晚的 master Governance run。 |
| CI 失败口径 | `CONFIRMED` | `test (3.11)` job `113645611423` 与 `test (3.12)` job `113645611434` 均在 `Run tests with coverage` step 失败；各 89 个唯一 pytest node ID，集合完全一致，计数均为 89 failed / 7802 passed / 35 skipped / 11 deselected（3.12 另有 1 warning）。89 是失败用例数，不是根因数。 |
| 成功 job 的范围 | `CONFIRMED` | Windows 3.11、`live-mvp-hard-gate`、`gitleaks` 成功；这些 job 不能抵消 Linux matrix、dependency-audit 或 Governance 的失败，也不证明端到端运行。 |
| 依赖 advisory | `CONFIRMED` | dependency-audit job `113645611494` 安装解析到 `multidict 6.7.1`，输出 `Found 1 known vulnerability`、`CVE-2026-104874`、修复版本 `6.9.1`；本轮 CI 日志直接显示其由 `ccxt>=4.0` 路径解析。尚未评估 SigForge 的具体运行时可利用性。 |
| 依赖解析可重复性 | `SUPPORTED` | 当前 `pyproject.toml` 有宽范围依赖且 CI 使用 editable install；限定的 lock/constraint 文件搜索未发现提交的锁定文件。未来应采用哪种 lock/constraints 策略仍需维护者决定。 |
| Governance architecture finding | 发现本身 `CONFIRMED`；源码 owner `INSUFFICIENT_EVIDENCE` | 原始 job `113645611356` / `Run governance checks` 报告 `contracts -> layer7_evolution`，severity `BLOCK`、verdict `FAIL`。摘要未给出具体违规 import 的源文件，因此本轮不虚构文件责任。 |
| Governance P5 finding | 缺链报告 `CONFIRMED`；补链授权 `HUMAN_DECISION_REQUIRED` | 同一 job 报告缺少 2026-08-31 至 2026-09-03 chain，并要求新的 human-approved day-0 chain；不允许回填或伪造历史。 |
| Vulture 输出 | 非失败根因，`CONFIRMED` | 报告列 23 个 dead-code WARN，相关子检查 verdict 为 PASS；不得把 WARN 说成 job 的失败原因或据此直接删代码。 |

## 跨文档校准

### Phase 0：快照、保护边界、归属是三个独立出口

- **快照捕获：完成（`CONFIRMED`）。** 15:12 的旧快照与本轮 16:11 的新快照都可追溯；HEAD/branch/remote 未变化，untracked 数量增加 9。
- **保护边界：本轮遵守（`CONFIRMED`）。** 没有清理、移动、覆盖、stash、reset、restore、stage 或提交任何已有 WIP；ignored `data/` 和研究工件不作为 HEAD 能力。
- **逐文件 owner / 归属：未完成（`INSUFFICIENT_EVIDENCE`）。** 状态清单只能标识路径，不足以判定所有 dirty/untracked 路径属于谁、是否可提交。Phase 0 不能整体标为 COMPLETE。
- 九份旧审计文档在本轮开始前已经是 untracked；其在本轮授权范围内可被校准，但其余 WIP 仍须原样保留。

### 89 项失败不是 89 个根因

原始 3.11 与 3.12 logs 各有相同的 89 个 FAILED node IDs 和相同汇总数。按错误/依赖拆开至少有缺失 HEAD 源码、缺失数据、universe、外网请求、identity/provenance/evaluation、P5 continuity 与多种独立行为断言。详见 [CI-ROOT-CAUSE-REGISTER.md](CI-ROOT-CAUSE-REGISTER.md)；登记册保留不同等级，不把症状相似当成同一因果。

### Phase 3：实现存在不等于阶段可运行

Phase 3（Candidate → Certification → Production Strategy Authority）在 HEAD 中只有部分静态组件/合同/测试；较新的 authority / submission 路径部分是当前 dirty/untracked WIP，CI checkout 不包含这些 WIP。没有经合法 Qualification 输入驱动的当前阶段运行。本轮应分别记录：

- 组件/测试存在：`SUPPORTED`，按 HEAD 与 WIP 分别标注；
- clean HEAD 的 Phase 3 闭环：`INSUFFICIENT_EVIDENCE` / `NOT RUN`；
- 解锁条件：Phase 2 产生合法、身份绑定的 `QUALIFIED` 输入，并完成 Phase 3 owner 合同与定向验证。

不得把 `IMPLEMENTED_NOT_RUN` 写成“当前阶段可运行”，也不得用未提交 authority 模块或未来候选产物填补 HEAD 能力。

### H4 只约束回流，不是 Evaluation 的前置门

Phase 6 的 EconomicSample → Evaluation 需要实际、可核验的 execution/economic 输入；如要从 Evaluation/Finding 自动生成下一条 ResearchIntent 并接入 canonical admission，则该**回流**需要 H4 的身份与因果语义决定。静态 `economic_evaluation_boundary.py` 是只读资格谓词，映射 EvaluationFinding / ResearchIntent 的适配器不等于已集成闭环。故 `H4 → Phase 6` 是错误依赖；应为 `Phase 5 → Phase 6 → Phase 7`，且 `H4 → Phase 7`。

### “CI 优先”不是只读调查的全局门槛

CI 恢复是代码修改和可重复验证的高优先级工作，不是只读架构/API 合同梳理、前端查询面盘点、模型官方许可/数据边界文档核验的前置条件。这些可在 Phase 0 保护边界内并行进行；任何生产代码接线、真实模型运行、敏感数据外发或外部交易操作仍须其自身合同与授权。外部模型来源在 [EXTERNAL-REFERENCES.md](EXTERNAL-REFERENCES.md) 中，此轮未重跑模型或重新核验外部许可网页。

### 特定授权不得扩展为全局语义

- H03 一次性请求文件明确标记 `NOT APPROVED — BLOCKED`，`research_inference_ref` 无合法可追溯来源，审批项未签字。这只阻塞该 H03 请求；不能推成“所有研究都被禁止”。
- H04 测量规格实际存在于工作区，为 `DRAFT — NOT APPROVED`，有 D1–D9 人类决策及另行 Gate 授权。它不是可执行研究授权，也不能替代其他 intent 的明确授权。
- 是否已有另一项**完整获批且非保护**的 Research slice：`INSUFFICIENT_EVIDENCE`。本轮不自行选择或运行。

## 22 个端到端节点交叉索引

详尽静态路径、合同、测试名和节点各自的 HEAD/WIP 注释见 [END-TO-END-MATRIX.md](END-TO-END-MATRIX.md) 对应 N 节点；该矩阵最后写入时间为 15:34:27。对应节点段落是直接证据定位符，但本轮没有逐个重读全部源码；本轮于 16:11:11 确认 HEAD 未变，并只对相关根因路径增量核验。某节点未明确标 WIP 时，不由本交叉表推断其 WIP 状态。除表中标出的历史 CI 证据外，本轮所有节点均 `NOT RUN`；代码/测试存在不是 runtime 验收。

| 节点 | 当前状态（HEAD 与运行分开） | 最早/后续阻塞 | Issue / 解除阻塞的验收 |
|---|---|---|---|
| N01 ResearchIntent / Research Unit | HEAD 入口/测试有静态证据；H03 请求单独 BLOCKED；一般合法 slice 未知 | 合法来源、单位与人类批准 | SF-RESEARCH-001 / SF-E2E-001；获批非保护输入通过 admission 且身份可追溯 |
| N02 Requirement / Admission / Lock | 有 HEAD 与 WIP 不同的实现/测试；没有本轮运行 | requirement、lock、dataset、replay exact-binding | SF-E2E-001；输入固定且绑定一致，拒绝歧义/错配 |
| N03 Source / Dataset | 有获取/身份实现；H03 相关历史数据不是本轮可用授权；CI 缺若干旧数据工件 | 来源授权、sealed dataset 与 bytes identity | SF-E2E-001 / SF-CI-002；合法数据在隔离 root 可复现，缺口不被填造 |
| N04 Replay / Measurement | 静态 evaluator / pipeline 有据；无本轮合法 run | 来自同一锁定 dataset 的 replay 与测量 | SF-E2E-001；可重放并保存测量口径与 honest verdict |
| N05 Event / Regime / PIT | PARTIAL；部分 closed-candle 改动属 WIP | 对合法输入验证时序、缺口与未闭合 bar | SF-E2E-001 / SF-CI-002；无未来数据、缺口策略可证明 |
| N06 Evidence Identity | 有合同/producer 测试；当前合法 fresh identity 未产生 | run/unit/lock/dataset/replay 与 evidence 绑定 | SF-E2E-001 / SF-CI-003；逐字段同一 identity 且可重建 |
| N07 Qualification | producer/测试存在；本轮无合法 fresh verdict | Claim/universe、criterion artifacts、绑定输入 | SF-E2E-001 / SF-CI-002；PASS/INSUFFICIENT/UNKNOWN 正确传播 |
| N08 Candidate | producer/contract 静态存在；无当前 Qualified 输入 | Phase 2 合法 `QUALIFIED` 输出 | SF-E2E-001/002；exact consume，错配/不足不得建 Candidate |
| N09 Certification | 合同/路径存在；无当前 package 驱动的结果 | Candidate 与真实 EvidencePackage / qualification | SF-E2E-002；完整身份与 eligibility 可复核 |
| N10 Production Strategy Authority | 部分 HEAD 能力，另有 CI 期待但不在 HEAD 的 WIP；未形成阶段运行 | 合法 N09 输出、grant owner 与有效窗口 | SF-E2E-002 / SF-CI-001；clean checkout fail-closed 验证 grant、过期、撤销 |
| N11 StrategyDecision | PARTIAL；producer 有 dirty WIP，CI 报 identity/provenance 错误 | canonical identity owner / provenance resolver | SF-CI-003；每个错误对齐正式合同，合法输入可 persist |
| N12 TradeIntent / C06 | PARTIAL；submission path 有 untracked WIP；CI 有缺符号/缺文件测试 | 合法 decision、D7 和 authority binding | SF-CI-001/003；消费者反查绑定且 no-bypass |
| N13 Policy / Risk / HITL / C07 | 有静态 gate/测试；本轮未做运行 | N12 合法 intent、明确 paper/sim 验收范围 | SF-E2E-002；拒绝、未知、审批路径均安全 fail-closed |
| N14 OMS | HEAD 有静态实现/测试；无本轮 OMS lifecycle runtime | 有效授权命令与隔离 paper/sim 环境 | SF-E2E-002 / SF-OPS-001；OMS 是唯一 order/fill/position truth |
| N15 Venue / Binance | adapter/test 存在；本轮无 venue 访问 | 独立 testnet 授权与安全配置 | SF-E2E-002 / SF-OPS-001；单独审批后覆盖部分成交/取消/恢复/对账 |
| N16 Execution Truth | PARTIAL；静态 reconciliation 能力不等于 venue truth | 可核对的 OMS 与 venue fill/account facts | SF-E2E-002 / SF-OPS-001；证据不足留 UNKNOWN，重启不重复执行 |
| N17 EconomicSample | 合同/producer 存在；无本轮真实 fill 样本 | N16 可对账的完整 lifecycle 与成本来源 | SF-E2E-003 / SF-OPS-001；same-fill provenance、完整经济数与 identity |
| N18 Evaluation / Evolution | `economic_evaluation_boundary.py` 的只读 predicate 有静态证据；无生产 Evaluation 回流闭环 | N17 合法 sample；Evolution/ledger 接线是另一问题 | SF-E2E-003；sample 引用不升级为策略 PASS/authority，UNKNOWN 保持 |
| N19 ResearchIntent 回流 | adapter 存在；CodeGraph 显示其调用在 M24 tests，生产 caller 未证实 | H4 对“回流语义”作决定，再经 canonical entry；非 H4 的样本评估不阻塞 | SF-E2E-003 / SF-DECISION-001；显式身份和来源、经 admission、非默认 H03 |
| N20 API / UI | 当前 UI/API 请求面静态可读；未运行服务/浏览器，未见 canonical timeline | owner 定义只读 DTO/auth/status 合同 | SF-FE-001；权威数据、权限拒绝、UNKNOWN/error 均有 API/UI 验收 |
| N21 CI / Dependencies / Governance | 当前 SHA 的 CI 与 Governance FAIL；Windows/hard-gate/gitleaks 子集成功 | 本登记册的 CI/dependency/Gov 独立组 | SF-CI-001/002/003、SF-DEP-001/002、SF-GOV-001；干净 checkout、锁定解析与同 SHA green jobs |
| N22 Audit / Recovery / Safety | PARTIAL；没有本轮运行或 recovery drill | 日志/状态证据、权限边界与独立运行授权 | SF-OPS-001；拒绝/故障/恢复都有可核验轨迹且无重复副作用 |

## 不得升级为 PASS 的历史证据与合同边界

- 知识文档中 `VERIFIED_AT_HEAD 6068a87`（2026-09-28）及 Evaluation/Evolution 材料中的 `903bbe9`（2026-09-29）是较早时点的历史证据，不是 2026-10-10 当前 HEAD 的新 runtime 结果。
- 历史报告曾记录 Research → Certification 链路运行到 honest `NOT_CLAIMED / NOT_QUALIFIED / NOT_RUN` 状态。这最多证明该报告记录的历史运行行为，不证明当前 HEAD 的完整端到端 PASS。
- CI 里 7802 个 passed、hard-gate success、UI/API/adapter/测试存在，都不能拼成全系统运行证明。
- Research truth、Economic truth 和 Execution truth 继续分离。Qualification / Candidate / Certification 状态不是下单许可；生产仍要求 persisted canonical Decision、effective D7、C06/C07/C08、attempt、venue readiness 与 human approval。

## 最多三个 IMPLEMENT 候选（本轮不执行）

| 候选 | 范围与出口 | 选择理由 / 风险 |
|---|---|---|
| **A（推荐首片）— 隔离 3 个实时 Binance metadata 测试** | 在 `tests/test_slice_a_canonical_entry.py::test_f_real_data_smoke`、`tests/test_vs02b_real_research_foundation.py::test_t1_real_data_dataset_identity` 与 `::test_t2_replay_and_run_from_real_data` 中分开确定性 CI 覆盖和显式外网 integration 覆盖；普通 CI 用既有 static source/fixture 覆盖研究编排，三个 live tests 都保留在单独可选择的 integration lane，不全局 mock、不删外网能力。出口为普通 CI 不依赖公网仍覆盖核心编排，integration 边界明确。 | 三个失败有共同的直接网络触发，测试源码显示默认调用 CCXT 源；范围小、根因清楚、不碰合同/受保护历史/交易代码。风险：不能因移入 integration lane 而丢失外网链路验收。是否把 live tests 从默认 CI 移出，需测试 owner 确认。 |
| **B — HEAD / WIP authority 与 canonical submission 路径一致性** | 审查并归属 `production_authority_gate.py`、`canonical_submission.py` 和 dirty `strategy_engine/authority.py` 后，决定其中哪些代码是获批实现；只让 HEAD tests 消费已批准实现。对 M06/M07/M20/M21 负例保留 fail-closed 测试。 | 可影响 25 个 CI 失败，但含 production authority 与 OMS 边界，归属/合同/人工决定风险高；不能直接将当前 untracked WIP 当作可提交 patch。 |
| **C — `multidict` 安全 advisory 与依赖解析合同** | 维护者先决定一个 lock/constraints 工作流，再将 `multidict` 解析到修复范围并使 pip-audit 可重复通过；验证 3.11/3.12 与 Windows/Linux 安装。 | 已知 advisory 与 6.9.1 修复版本由 scanner 直接确认；不代表运行时可利用性已评估。锁格式/更新策略需 maintainer 决策，避免仅消除一次扫描而仍保持漂移。 |

推荐 A 仅表示“最小、原因直接、低语义风险的首个工程切片”，不代表它比安全 advisory 更高优先级，也不会让其余 86 个测试失败消失。若维护者将安全修复定为发布前置，则 C 应先于 A。Candidate B 需先确认 WIP 所有权。Universe 缺失、其他身份断言、P5 与 Governance boundary 仍见根因登记册，不能由以上候选默认覆盖。

## 人类决定与未检查

需要 owner / 人类明确决定：

1. 谁拥有当前 dirty/untracked WIP，特别是 authority / submission / research identity 路径，以及哪些代码能进入后续 IMPLEMENT。
2. 测试 owner 是否接受将实时 Binance smoke 移出普通无网 CI，并保留显式 integration 入口。
3. 依赖更新选择哪种 lock/constraints 格式和更新频率。
4. `data/universe/binance_spot_v1.json` 的权威来源应是受控版本化数据、测试 fixture 还是运行时依赖；不得生成虚假 fingerprint。
5. Governance architecture violation 的具体源文件与所属 owner；P5 如需重建，必须由授权人批准新的 day-0 链。
6. H03 当前请求仍需合法 `research_inference_ref` 或合同 owner 的显式决定；H04 的 D1–D9 与 Gate 1 仍是 DRAFT 人类决策。

本轮未做：本地 pytest/build/lint/typecheck、服务/容器/browser、外部模型运行、公开/私有行情采集、H03/H04/H03 history/RG-05/RG-06/WP-2、testnet、Binance 账户/订单、全仓安全或 dead-code 审计、逐一追完所有 89 项测试的正式合同归属。后续可在明确 IMPLEMENT 授权后验证，不能复用此文档声称这些检查已通过。
