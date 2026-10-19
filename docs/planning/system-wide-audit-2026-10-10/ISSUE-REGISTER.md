# Issue Register

> **DRAFT — NOT APPROVED。有证据的问题、风险与决策；不是批准的变更清单。**

审计日期：2026-10-10；分支 `master`；HEAD `139eef6ea6acc46680540503c587b11ab99b99c9`。开始时工作区有 28 tracked modifications、231 untracked 项；都作为既有 WIP 保留，不据此宣称 master 已有相关能力。证据来自限定代码/合同/测试读取、Git 状态、远程 run/log 与已有本地 WIP 工件。`FACT`/`INFERENCE`/`HUMAN-DECISION-REQUIRED` 分开写入各 issue。未运行本地测试、服务、采集、ResearchRun、testnet 或真实交易，也未全仓安全扫描。未决项见每条 issue，重点是混合 CI 失败的逐用例根因、H03 来源批准和生产/venue runtime 验证；适用范围仅为本次基线，不替代新的实现/审批。

校准注记：28/231 是 2026-10-10 15:12 历史快照；本轮 16:11:11 重新统计仍有 28 tracked modified paths、240 untracked file paths，HEAD / origin/master 未变。CI 原始 job/log 的失败簇见 [CI-ROOT-CAUSE-REGISTER.md](CI-ROOT-CAUSE-REGISTER.md)；22 节点 evidence/issue/blocker crosswalk 见 [AUDIT-CALIBRATION.md](AUDIT-CALIBRATION.md)。本文件旧 snapshot 数不代表当前 workspace 数。

优先级：P0 = 安全/资金/主闭环阻塞；P1 = CI/关键集成/可重复性；P2 = 重要产品能力或复杂度；P3 = 后续增强。严重程度与优先级分开。频率/概率表示当前运行暴露，不是统计预测。

## SF-CI-001 — 当前 master Linux 主测试矩阵失败（混合故障）

- 类型 / 状态：CI；`CURRENT_FAILURE`，单一根因 **尚未确认**。
- 严重度 / 优先级 / 不确定性：高 / P1 / 多类失败已由日志确认，统一根因不确定。
- 证据：当前 SHA 的 CI run [37876304091](https://github.com/IneffableGS/SigForge/actions/runs/37876304091)，`test (3.11)` job `113645611423`、`test (3.12)` job `113645611434` 均失败，失败 step `Run tests with coverage`；两个 job 的计数均为 89 failed / 7802 passed / 35 skipped / 11 deselected（3.12 另报告 1 warning）。原始日志提取的 89 个唯一 pytest node ID 集合完全相同，不支持 Python-minor 专属解释，也不是 178 个互异失败。既有类别计数为 25 个缺失源文件/符号、7 个缺失数据工件、19 个 universe 缺失、3 个 Binance 网络失败、14 个 identity/provenance/evaluation、1 个 P5 continuity 和 20 个其他行为/集成失败；具体失败簇而非单一 root cause 见 [CI-ROOT-CAUSE-REGISTER.md](CI-ROOT-CAUSE-REGISTER.md)。
- 影响：目标 A/B、节点 N01-N22；阻断可重复验证与后续集成信心。
- 直接原因：pytest step 中多组测试失败。对前 51 个缺失源代码/数据/universe 的用例，其 FileNotFoundError/ImportError/CLAIM_UNIVERSE_MISSING 由 CI checkout 所缺资源直接解释；其余为网络、identity、provenance、continuity 和各自行为断言问题，不能推论单一总根因。`production_authority_gate.py`、`canonical_submission.py` 在审计工作区为 untracked，不是当前 HEAD 的能力。
- 依赖：逐类映射失败测试、所属合同、是否依赖外部服务或仅本地工件；需要 IMPLEMENT 授权才能修复。
- 建议 / 不应捷径：按 [CI-ROOT-CAUSE-REGISTER.md](CI-ROOT-CAUSE-REGISTER.md) 列出的独立失败簇继续追因，再分别修复和增加行为保护；不得屏蔽失败、改测试含义、把网络/数据错误伪装成 skip。
- 完成定义 / 验收：每一失败组有可重现本地命令或明确外部阻塞；修复具回归测试；Python 3.11/3.12 在干净 checkout 的完整 CI 结果可核验；最终 diff 无 WIP 混入。
- 解锁：可信 CI gate、可并行开发和 master-only 能力判断。

## SF-DEP-001 — `multidict` 已知安全 advisory 导致 dependency-audit 失败

- 类型 / 状态：依赖/安全；`CURRENT_FAILURE`、**CONFIRMED_ROOT_CAUSE（该 job 的扫描失败项）**。
- 严重度 / 优先级 / 不确定性：高 / P1 / advisory 匹配已确认，运行时可利用性未在 SigForge 上评估。
- 证据：同一 CI run dependency-audit job `113645611494` 的 `pip-audit` step 失败；解析到 `multidict 6.7.1`。OSV/GHSA-54p9-h82j-f925 / CVE-2026-104874 影响 6.7.0–6.9.0，修复版本 6.9.1。`aiohttp 3.14.4` 声明 `multidict>=4.5,<7.0`，`multidict` 为传递依赖；editable `sigforge==0.6.0` 因不是 PyPI 包被扫描器跳过。
- 影响：目标 A/B，依赖/部署供应链安全。
- 根因：无 lockfile 情况下 resolver 选到了受影响的传递版本；不是直接依赖冲突或“扫描器网络失败”的证据。
- 依赖：需评估 compatible fixed release、Python/platform matrix 和依赖更新审批；本任务不改版本。
- 建议 / 不应捷径：在 IMPLEMENT 阶段以锁定解析结果和完整审计作变更；不可只排除包/忽略 advisory 或声称本次扫描因 API 故障。
- 完成定义 / 验收：依赖树确认已使用修复版本且无版本冲突，pip-audit 全环境通过，CI 对相同 lock reproducible。
- 解锁：依赖审计 gate 与安全发布信心。

## SF-DEP-002 — Python 依赖范围较宽且无提交的解析锁

- 类型 / 状态：依赖/可重复性；`CONFIRMED`。
- 严重度 / 优先级 / 概率：中高 / P1 / 高（解析结果随时间可能漂移）。
- 证据：`pyproject.toml` 声明最低 Python `>=3.11` 与宽范围依赖；本次限定检查未发现 uv/poetry/pipenv lock、requirements lock 或 constraints lock。审计时传递解析结果含 `multidict 6.7.1`。
- 影响：目标 A/B、CI 与开发环境。
- 原因：没有仓库级、平台/Python 版本明确的 resolution contract。
- 依赖：需要选择受支持的锁定工作流与更新节奏（HUMAN/维护者决定）。
- 建议 / 不应捷径：评估现有 pip/CI 结构下的最小锁定方案；不要顺带更换包管理器或堆叠多个 lock 格式。
- 完成定义 / 验收：Windows/Linux、3.11/3.12 在干净 checkout 安装相同锁定依赖，更新审查和审计步骤稳定。
- 解锁：可复现 build/test 与明确 SBOM/advisory 响应。

## SF-CI-002 — 测试依赖本地研究数据、预置 universe 或外部 Binance 元数据

- 类型 / 状态：CI/测试设计；问题类别有日志证据，**是否可安全替代输入与各失败的直接 root cause 待逐例核实**。
- 严重度 / 优先级 / 不确定性：中高 / P1 / 中。
- 证据：当前 CI test logs 的失败类别包括缺本地数据/`CLAIM_UNIVERSE_MISSING`，以及 Binance `exchangeInfo` 外部请求失败。Windows-only job 成功不覆盖这些 Linux 主 job 行为。
- 影响：目标 A/B、N02-N07/N21。
- 直接原因：当前测试 checkout/运行环境在部分用例缺少它们消费的状态，或依赖外部服务不可用；不推断所有测试都应 mock。
- 依赖：逐用例判断应由 fixture、规范工件、网络隔离或真正集成测试承载；区分环境缺失与有意验证在线行为。
- 建议 / 不应捷径：让普通单测确定性读取固定 fixture；把外部服务验证隔离成明确标记/凭据/重试策略的 integration test；不得把真实 contract coverage 一概 mock 掉。
- 完成定义 / 验收：无网络的基本 CI 稳定通过；外部集成用例在有明确运行条件下单独报告。
- 解锁：本地与远程相同的失败可复现性。

## SF-CI-003 — Identity / provenance / 行为断言与当前 HEAD 不一致

- 类型 / 状态：测试/合同差异；`INSUFFICIENT_EVIDENCE`（直接错误已确认，责任方未定）。
- 严重度 / 优先级 / 不确定性：高 / P1 / 14 项 identity/provenance/evaluation 失败加多个其他断言；不能仅凭日志确定哪一方应改。
- 证据：run 37876304091：`test_hourly_research_cycle.py` 六项 `DECISION_ID_TAMPERED`；`test_production_strategy_decision.py` 四项 `RESEARCH_PROVENANCE_UNRESOLVABLE` 和一项 symbol mismatch regex；`test_research_evaluation_identity.py` 三项对照/manifest 失败。另见 `test_decision_ledger.py`、`test_c06_strategy_decision_to_trade_intent.py`、`test_core_convergence_remediation.py`、`test_production_evidence_wiring.py` 与 `test_vs02b_real_research_foundation.py` 中不同 assertion/exception。
- 影响：目标 A/B；N06、N11-N12、N18-N19。
- 直接原因：当前 head 执行这些测试时输出上述 identity/provenance/assertion 错误；正式责任合同与测试输入的权威状态尚需核对。
- 已确认 / UNKNOWN：日志症状确认；尚 UNKNOWN 是 implementation regression、fixture/test stale、dirty WIP contract 漂移，还是多原因并存。
- 优先级 / 概率：高 / 中；触及 provenance 和真实研究身份。
- 依赖：逐项检查对应 canonical contract、提交历史、test fixture 和 provenance resolver；不把任何本地未提交变更当成既定语义。
- 建议 / 不应捷径：先确定 authority，然后让 owner 修一类行为并加回归测试；不放宽 fingerprint/provenance validation、不更改拒绝码仅为迁就测试。
- 完成定义 / 验收：每项有 owner、contract citation、failure reproduction、合法 identity input 与 targeted test；相关 Python matrix 通过。
- 影响/解锁：可恢复 Decision→intent 与研究/evaluation identity 的验证信心。

## SF-GOV-001 — 当前 governance run 失败

- 类型 / 状态：治理 CI；`CURRENT_FAILURE`。
- 严重度 / 优先级 / 不确定性：高 / P1 / finding 有日志证据，整改归属与权威输入仍需核对。
- 证据：run [37876304122](https://github.com/IneffableGS/SigForge/actions/runs/37876304122)，job `113645611356`、step `Run governance checks` 失败。JSON 报告列出 `contracts -> layer7_evolution` 架构边界违规及 P5 continuity 缺少 2026-08-31 至 2026-09-03 日期链、要求新的人类批准 day-0 chain。另有 23 项 vulture WARN，不能自动说它们导致失败。
- 影响：目标 A/B、治理与架构边界。
- 直接原因：原始 JSON 报告顶层 `verdict=FAIL`，architecture boundary 是 `severity=BLOCK / verdict=FAIL` 的新违规；P5 readiness 明确 fail-closed 并列出四个缺失日期。具体违规 import 的源文件/符号未从该报告中定位，owner 仍需确认。vulture 子项列 23 个 WARN，但该子项自身 `verdict=PASS`，不是失败根因。
- 依赖：合同所有者决定违规边界的权威源与 P5 补链的审批主体。
- 建议 / 不应捷径：先分别定责并由 owner 处理；不得为了绿灯伪造 continuity 历史、去掉合同检查或将 WARN 当成 PASS。
- 完成定义 / 验收：权威架构合同与实现依赖闭合；缺失历史由授权的人类确认后才可补记录；治理 job 输出无 error。
- 解锁：可信治理门及架构变更工作流。

## SF-RESEARCH-001 — 当前 H03 一次性验证未获批准

- 类型 / 状态：人类决策/研究授权；**NOT APPROVED — BLOCKED**。
- 严重度 / 优先级 / 不确定性：高 / P0（仅该请求）/ 阻塞事实明确。
- 证据：WIP `docs/planning/h03-one-time-validation-authorization-request-2026-10-10.md` 指出 `research_inference_ref` 缺少合法、可追溯来源。H03/H03 V1 历史研究属于保护对象，不可重跑；当前数据工件不构成替代授权。
- 影响：目标 A、N01-N07；不等于其他 hypothesis 一律不能独立开展工作。
- 根因：需要可追溯来源与明确的人类授权，目前不满足。
- 依赖：研究所有者提供合法来源链并对范围/数据窗口/输出目录/一次性运行作明确批准。
- 建议 / 不应捷径：不运行 H03、不改 inference identity、不将本地候选输出冒充批准证据。
- 完成定义 / 验收：先由人类批准、再由获批执行会话按冻结范围验收；当前审计不执行。
- 解锁：只解锁获批的一次性研究核验，不能直接授权资格或交易。

## SF-E2E-001 — 没有当前可接受的 Research→Evidence→Qualification 端到端运行证据

- 类型 / 状态：集成/验证缺口；`IMPLEMENTED_NOT_RUN`。
- 严重度 / 优先级 / 不确定性：高 / P0 / 关键断点明确，合法可运行 slice 需人类批准。
- 证据：有 entry/admission/replay/evidence/qualification 代码与测试；未运行本地测试或 ResearchRun。dirty 的 canonical entry 扩展 unit binding/market/requirement selection；其 WIP 内部 `build_entry_run` 接受 `requirement_id`，但 `canonical_research_entry` 的 public signature 与调用未透传此参数。另有 HEAD/WIP 混用风险；SOL WIP artifact 身份字段冲突、RQ verdict UNKNOWN。
- 影响：目标 A、N01-N07。
- 原因：缺乏经批准、可重复、所有 identity 绑定齐全的新输入运行证据；不是据此认定没有所有必要代码。
- 依赖：授权的非保护 ResearchIntent、固定 requirement/source/dataset/output root。
- 建议 / 不应捷径：在批准后对一个明确 slice 从输入到 verdict 做一次完整证明，结果可为 `INSUFFICIENT`；不得用“代码存在”代替端到端验收。
- 完成定义 / 验收：run/evidence/qualification 使用相同 unit/lock/dataset/replay/fingerprint；可重建并保留拒绝/不足语义。
- 解锁：合法 Candidate 输入与可持续 Research。

## SF-E2E-002 — 生产 Authority 到 venue 真实运行未验证

- 类型 / 状态：集成/安全验证；`IMPLEMENTED_NOT_RUN`；生产 run 仍 `BLOCKED` 于全部 gate。
- 严重度 / 优先级 / 不确定性：极高 / P0 / 生产前提是明确合同。
- 证据：静态路径可从 decision store/adapter 到 C08 `ProductionExecutionAuthority`、Pipeline、OMS。真正提交仍要求 persisted canonical Decision、有效 D7、C06/C07/C08、attempt、venue readiness、人类批准。当前无 runtime/testnet/real-order evidence。
- 影响：目标 A、N10-N16、N22。
- 原因：本轮属 DESIGN，无执行授权；此前门槛也不是本轮测试授权。
- 依赖：此前所有上游合法产物、独立模拟/测试网批准和安全验收。
- 建议 / 不应捷径：先仅验证 paper/simulation route 的全量拒绝/批准边界；testnet 与真实资金另行审批；不可发真实订单验证 wiring。
- 完成定义 / 验收：paper/simulation 可重放且安全状态可恢复；testnet 独立审批；生产所有前置均有持久化证据与人审。
- 解锁：受控的非资金模拟验收；本 issue 本身不授予生产资格。

## SF-E2E-003 — Economic Finding→ResearchIntent adapter 没有生产调用者

- 类型 / 状态：集成缺口/设计边界；`IMPLEMENTED_NOT_INTEGRATED`。
- 严重度 / 优先级 / 不确定性：高 / P1 / 生产调用缺失经限定搜索确认。
- 证据：`economic_evaluation_boundary.py:169-191` 是纯映射；模块头部 `:20-24` 禁止 Evolution、ledger、OMS 等 side effect。`research_intent_for_finding` 仅见 M24 测试调用，`rg` 未发现 `src/` 生产 caller。默认假设 H03/BTC/USDT/1h/120 bars。M24 测试断言返回 ResearchIntent，不调用 canonical entry。
- 影响：目标 A/B、N18-N19。
- 直接原因：adapter 和 canonical Research entry 是分离的组件，没有已核验 orchestrator/调用者。未确认这是否由现行正式流程预期。
- 依赖：研究/经济 owner 决定 finding 怎样生成新 hypothesis，哪些身份必须由 caller 提供；人类批准后实现。
- 建议 / 不应捷径：先由权威 owner 定义 identity/因果边界，再以 explicit inputs 接线到已有 canonical entry；不允许用 adapter 默认值自动开启 H03 或创造新 identity。
- 完成定义 / 验收：端到端测试从真实 EconomicSample → Finding → 显式 ResearchIntent → admission；不修改旧结果、不升级授权。
- 解锁：evaluation/evolution 有审计追踪的研究反馈。

## SF-ARCH-001 — 当前工作区、远程 master 与本地研究工件混杂

- 类型 / 状态：架构治理/来源漂移；`CONFIRMED`。
- 严重度 / 优先级 / 不确定性：高 / P1 / 高影响但有确切基线。
- 证据：15:12 初次记录 28 tracked 修改、231 untracked 项；本轮 16:11 快照为 28 tracked modified paths、240 untracked file paths。tracked dirty 的 canonical entry/evaluator/decision，untracked 的 submission/authority/acquisition/unit binding 与大量测试/数据/研究文件。WIP SOL 记录出现 SOL/BTC identity 不一致及空 economic sample ids。
- 影响：目标 A/B/C 与审计所有节点。
- 原因：同一工作区同时承载实现、研究产物、治理材料和不同阶段 WIP，不能据此判 master 状态。
- 依赖：工作区所有者和各文件的任务归属/授权。
- 建议 / 不应捷径：未来先为每个改动建立可归属 checkpoint/隔离路径，再评估集成；本轮不整理、移动、删除或 stash 任何 WIP。
- 完成定义 / 验收：实现增量与研究工件可分别核验来源，master diff/CI 与 WIP 验收严格分开。
- 解锁：安全提交、reproducible review、下一会话可靠恢复。

## SF-FE-001 — UI 缺少 canonical lifecycle 只读视图

- 类型 / 状态：前端/可观测性；`PARTIAL`。
- 严重度 / 优先级 / 不确定性：中高 / P2 / 已确认现有 UI request surface。
- 证据：`app.js` 请求分析、OHLCV、universe、factor、alpha、PnL、positions 与 trade 状态；API 有 `/health`、analysis 等端点，但 UI 没有 ResearchRun/Evidence/Qualification/Candidate/Certification/D7/attempt/ExecutionTruth 时间线。CodeGraph 未发现 UI app.js 的专属覆盖测试。
- 影响：目标 C/A，N20-N22。
- 原因：当前 UI 产品面偏分析和运营数据；canonical 查询接口/消费合同尚未形成可验证切片。
- 依赖：canonical owner 对 status/read model 的明确授权和权限范围。
- 建议 / 不应捷径：优先只读 Research run→evidence→qualification 单片，来源字段由后端合同返回；不在前端重算资格或合成“PASS”。
- 完成定义 / 验收：API+UI 测试覆盖身份、UNKNOWN、权限拒绝、刷新/失败；只展示权威只读数据。
- 解锁：可观察、可诊断且不越权的初始产品前端。

## SF-DECISION-001 — H04 仍是未批准 DRAFT，不能进入实现

- 类型 / 状态：设计歧义/人类决策；`HUMAN-DECISION-REQUIRED`。
- 严重度 / 优先级 / 不确定性：高 / P1 / 是否继续取决于设计审批。
- 证据：工作区 H04 规格为 DRAFT、保留决策项；用户本次明确排除继续 H04 实现。文件当前不是 master 权威实现批准。
- 影响：目标 A/B、Research Intent / Hypothesis 路径。
- 原因：任务/规格还没有明确批准的假设、数据范围和验证语义。
- 依赖：研究负责人审批并给出正式 decision/contract 更新。
- 建议 / 不应捷径：保持 DRAFT；并行推进 CI 或独立安全工作；不可从 WIP H04 实现反推批准。
- 完成定义 / 验收：单独决策工件、明确 version/范围/出口并记录批准者；然后以 IMPLEMENT 请求执行。
- 解锁：仅解锁该 H04 slice。

## SF-OPS-001 — 本次没有系统级 runtime / recovery 演练

- 类型 / 状态：运维/测试缺口；`NOT RUN`。
- 严重度 / 优先级 / 不确定性：高 / P1 / 运行能力 UNKNOWN。
- 证据：本轮未启动 API/服务、未执行离线或 testnet lifecycle、未做进程/网络故障恢复和 fill reconciliation。
- 影响：目标 A/C、N14-N16、N20-N22。
- 根因：本轮只授权只读静态诊断与文档交付；禁止采集、研究和真实交易。
- 依赖：明确测试环境/账号隔离/数据 root 与人工运行审批。
- 建议 / 不应捷径：定义无资金 paper/simulation 验收，再独立设计 testnet 方案；不在当前 audit 工作区内试运行。
- 完成定义 / 验收：启动、健康、错误、重启、幂等 attempt、账户/OMS reconciliation 有记录与可恢复证据。
- 解锁：生产前运维信心，而非生产许可。
