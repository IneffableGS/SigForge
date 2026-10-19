# 恢复路线图与验收门

> **DRAFT — NOT APPROVED。有依赖与出口的工程建议，不是执行授权、正式合同或时间承诺。**

审计日期：2026-10-10；分支 `master`；HEAD `139eef6ea6acc46680540503c587b11ab99b99c9`。开始时有 28 tracked modifications、231 untracked 项；所有已有 WIP、data_runs 与 artifacts 保留，路线图不把它们计为 HEAD 交付。来源为本审计的 CI/run、代码/调用图、合同和前端核验；观察结果属 `FACT`，阶段建议属 `INFERENCE`，H1-H4 属 `HUMAN-DECISION-REQUIRED`。未执行测试、修复、采集、ResearchRun、venue 或交易；不覆盖技术实施方案之外的所有权、时间估算和资源承诺。未决项及 blocker 标于图/阶段；只有获批后才能执行。

校准注记（2026-10-10 16:11 +08:00）：以上 28/231 是上一轮 15:12 历史快照。本轮重新捕获为 28 tracked modified paths / 240 untracked file paths，HEAD 与 `origin/master` 未变化；详见 [AUDIT-CALIBRATION.md](AUDIT-CALIBRATION.md)。本路线图下方的旧阶段状态和“五项工作”仍是前一轮计划记录；修订的依赖关系及当前最小切片见本注记和校准报告。

## 顺序原则

实施主线先让 HEAD、dirty WIP、历史结果和人类批准可区分；恢复可重复 CI；再选一个获批、非保护的研究切片闭合 Research 到 Qualification。该顺序描述代码实施/验证依赖，不构成架构调查、只读 API/UI 合同梳理或模型许可/数据边界评估的全局前置条件；这些只读工作可并行。上游有合法 identity 后才消费到 Candidate/Certification/Authority；然后 paper/simulation → OMS → 真实 execution truth；最后闭合 EconomicSample → Evaluation → ResearchIntent。任何模型/前端产物都不能替代业务门槛。

## 依赖图

```mermaid
flowchart TD
  P0["Phase 0 · 可信基线<br/>HEAD / WIP / DRAFT / 历史证据归属"] --> P1["Phase 1 · CI 可重复性<br/>89 tests mixed failures + dependency advisory"]
  P0 --> H1{"人类决定 H1<br/>合法 ResearchIntent / inference source"}
  H1 -->|明确批准且非保护 slice| P2["Phase 2 · Research → Evidence → Qualification"]
  P2 --> P3["Phase 3 · Candidate → Certification → Authority"]
  H2{"人类决定 H2<br/>授权演练范围、环境与批准人"} --> P4["Phase 4 · Decision → Intent → Policy/Risk/HITL → OMS"]
  P3 --> P4
  P4 --> H3{"人类决定 H3<br/>单独批准 testnet 路径"}
  H3 -->|批准后单独验证| P5["Phase 5 · Venue lifecycle → Execution Truth"]
  P5 --> P6["Phase 6 · EconomicSample → Evaluation/Finding"]
  H4{"人类决定 H4<br/>回流身份与因果合同"} --> P7
  P6 --> P7["Phase 7 · ResearchIntent 回流与完整恢复验收"]
  P0 -. 可并行：只读状态面合同梳理；不依赖 CI 完成 .-> UI["只读 UI/API 设计切片<br/>不可计算/伪造状态"]
  P0 -. 可并行：官方许可/用途/数据边界只读核验 .-> MODEL["模型候选只读评估<br/>真实输入实验须另获授权"]
```

当前没有真实输入/授权的节点：H03 one-time request、full production strategy chain、testnet/real venue lifecycle、真实 execution-to-economic lifecycle。图中的 H1-H4 都是阻塞决策，不可由路线图代替批准。工作区候选文件不等于图上的节点已完成。

依赖校准：Phase 6 必须有 Phase 5 可对账的 Execution Truth / EconomicSample；**Evaluation 本身不等待 H4**。H4 只决定 Phase 7 是否可以将 Finding 转为下一条 ResearchIntent 并送入 canonical entry。CI 是 Phase 1 实施/验证门槛，不是只读 UI/API 合同、架构调查或模型许可评估的依赖。

## 阶段、出口与验收

| 阶段 | 目的与依赖 | 出口条件（全部可核验） | 状态 / 可并行 |
|---|---|---|---|
| **Phase 0 — 可信基线** | 使用当前审计基线；将正式 HEAD、dirty WIP、历史报告、DRAFT、人类 decision 分开；确认受保护数据/路径。 | 分支/SHA/status、remote SHA 和当前 CI 绑定；知识文档声明版本与 HEAD 差异登记；所有 WIP 有 owner/归属或标为未知；无人覆盖/清理产物。 | 快照捕获 COMPLETE（15:12 与 16:11 两个快照均可追溯，untracked 从 231 增至 240）；保护边界本轮已遵守；逐路径归属仍 UNKNOWN / PARTIAL，因此 Phase 0 整体未 COMPLETE。 |
| **Phase 1 — 环境与 CI 可重复** | 从 CI run 37876304091/04122 逐失败组建立失败名册；处理固定依赖解析与安全 advisory。 | clean checkout 在 Windows/Linux、Python 3.11/3.12 可安装锁定解析；每组失败有独立 regression/integration test；pip-audit/gov/test job 的同 SHA 结果可追溯。外部依赖失败须有明确独立状态。 | **当前最高优先级**；与 H03/前端探索独立。修复需 IMPLEMENT 授权。 |
| **Phase 2 — Research → Evidence → Qualification** | 依赖 Phase 0、获批合法 ResearchIntent 和稳定验证环境。避开 H03/RG-05/RG-06/WP-2 保护历史。 | 从输入、Requirement、Admission、lock、dataset bytes、ReplayManifest、ResearchRun 到 EvidenceIdentity/Qualification 的一组可重复产物全绑定；对不足样本诚实返回 INSUFFICIENT/UNKNOWN。 | H1 未解决前不得为 H03 开跑；可评估其他有合法批准的独立 intent。 |
| **Phase 3 — Candidate → Certification → Production Strategy Authority** | Phase 2 的合法 QUALIFIED 输出与 owner 定义的 contracts。 | Candidate identity 与 evidence/qualification 一致；Certification consumption 有清晰 Eligibility；Authority 有 persisted record、精确有效窗口/strategy version；负例阻断且不发生决策/交易副作用。 | HEAD 仅有部分静态组件/合同/测试，另有 authority/submission 相关 WIP 不属于 CI HEAD；完整阶段运行 `NOT RUN`，可运行性 `INSUFFICIENT_EVIDENCE`。需要合法 Phase 2 `QUALIFIED` 输入和获批 owner contract；不是“当前阶段可运行”的证明。 |
| **Phase 4 — Decision → TradeIntent → Policy/Risk/HITL → OMS** | Phase 3 authority；明确 C06/C07/C08 输入，并确认 D7、attempt、venue readiness 和 HITL。 | 仅 paper/simulation：accepted/rejected/unknown/timeout/approval/recovery 每一状态都可审计；OMS 是唯一 order/fill/position truth；无真实资金请求。 | H2 需要人类批准测试范围；模拟先于 testnet。 |
| **Phase 5 — Binance / Execution Truth** | Phase 4 独立通过与单独 venue 环境审批。 | 明确独立 testnet 凭据和配置；提交/部分成交/取消/超时/重启/reconcile 有可恢复证据；venue truth 与 OMS 对账。真实资金生产另起审批，不可由 testnet PASS 推导。 | **需 H3 人类审批**；不能作为普通 CI 测试调用真实 API。 |
| **Phase 6 — Execution Truth → EconomicSample → Evaluation** | Phase 5 fill/order truth 可对账，具有 sample identity 和成本来源。 | 实际 lifecycle、entry/exit、费用/资金费/滑点和 provenance 完整；UNKNOWN/INCOMPLETE 保留；Evaluation 引用同一 sample id，而非 research estimate。 | 当前无 validated runtime；可用 schema/fixture 设计测试，但不能合成 PASS。 |
| **Phase 7 — ResearchIntent 回流与完整系统验收** | Phase 6 与 H4：哪个 Finding 可生成下一条研究问题、因果序列和必需身份。 | explicit caller 再经 canonical Research entry；保持 Economic/Research truth 分离；全链可复现、从错误/拒绝/恢复路径能诊断；文档、运行数据与目标追踪一致。 | H4 人类/合同决策；UI/API 完整化是并行产品项，不得先实现自动反馈。 |
| **并行 — 最小 UI** | Phase 0 后先定义 canonical read DTO 与权限。 | 只读 ResearchRun→Evidence→Qualification 切片；从后端读 authority-owned statuses；无本地推断、可测试 auth/error/UNKNOWN。 | 不阻塞主闭环；Candidate/Authority 展示后置。 |
| **并行 — 外部模型评估** | 仅在数据许可/真实可追溯输入/评估设计可用时开始。 | 固定模型版本、时间切分、朴素 baseline、经济指标、运行成本、许可与复现结果；结果不能变成资格/授权。 | 非默认依赖；TimesFM-3 自托管 license 的商业/生产边界需先厘清。 |

## 前一轮提出的前五项工作（历史议程）

以下顺序保留自 15:12 系统审计，属于历史阶段级议程，不等于 `AUDIT-CALIBRATION-01` 的当前候选清单或 IMPLEMENT 授权。本轮最多三个实施候选及推荐项只见 [AUDIT-CALIBRATION.md](AUDIT-CALIBRATION.md)。

1. **拆解并修复 CI test matrix 的 89 项失败**（SF-CI-001/002）：这是能并行工作的主要验证阻塞，先逐类定位，不要用全局 skip 或 mock 隐藏真实集成问题。
2. **处理 dependency-audit advisory 并建立可重复依赖解析**（SF-DEP-001/002）：先确认 fixed release 对全平台兼容，再固定 dependency graph；不只清掉一次扫描红灯。
3. **单独清点并归属 workspace WIP，禁止将其混入 master 状态结论**（SF-ARCH-001）：尤其代码、tests、requirements、data_runs、Governance/DRAFT。保留现有工作，所有权不明标记 UNKNOWN。
4. **就当前 H03 request 取得缺失的合法来源链及明确人类决定**（SF-RESEARCH-001）：若没有批准，停留在 BLOCKED；可另选经批准且不受保护的研究输入。
5. **在合法 Research slice 上证明 identity/admission/evidence/qualification 闭环**（SF-E2E-001）：这是 Candidate 和生产工作解锁前的最小硬门。不能用本地 SOL artifact 的计算值替代身份核验。

Gov run 的两项 finding 按 owner 与审批单独并入 Phase 1/Phase 0；不为凑满五项而降低优先级。生产 execution/Testnet 和 UI 可并行做独立合同/验证设计，但实际运行不得超过各自审批范围。

## 三个最终目标追踪

| 最终目标 | 关键能力 / 关联节点 | 当前证据差距 | 目标完成证据 |
|---|---|---|---|
| **A. 完成端到端系统** | N01-N22；Research、authority、execution、truth、economic、replay-to-research 闭环。 | 多为分层实现/测试；CI 失败；缺当前 master-only 全链 runtime；testnet/production 未授权。 | 合法 Research slice、稳定 CI、candidate/cert/authority provenance、纸面/模拟及独立批准的 venue lifecycle、完整实际 EconomicSample→Finding→ResearchIntent 连续证据；生产另满足全 gate 与明确人审。 |
| **B. 精简架构** | Issue register 中 SF-ARCH-001、SF-E2E-003；Evolution/EconomicEvaluation/legacy path 的消费者和合同映射。 | WIP 造成 HEAD/工作区差异；名称相似未能证明重复；有些路径的调用者未核验。 | 每一处删除/合并都有消费者、合同、历史数据、CLI/dynamic registration 和行为兼容证据；先有回归测试与 review，未达证据门则保留并记录。 |
| **C. 前端与外部 AI 能力** | N20；只读 canonical status API/UI；Hyper-Alpha-Arena/Kronos/TimesFM-3/Jev。 | 当前界面服务分析/交易运营但没有 canonical lifecycle 展示；候选许可、成本、效果未在 SigForge 复现。 | 一个从真实 backend owner contracts 取数的只读垂直切片；模型逐个真实输入对照且收益/成本/许可可核验；均不绕过 Research/Execution/Authority 边界。 |

## 每项未来变更的出口检查表

- 关联一个或多个目标 A/B/C，说明解锁了哪个节点。
- 明确触及哪条合同、调用者、测试、配置和状态面；HEAD 与 WIP 差异分开。
- 普通变更：定向测试、受影响 callers/contracts、最终 diff、无非预期变更。
- identity/provenance/no-bypass/frozen history/资金路径：额外检查不可变性、fail-closed、权限、恢复、审计与专门人审。
- 不得将代码存在、test-only fixture、mock、声明/报告或 UNKNOWN/INSUFFICIENT 推进成 PASS。
- 不提交、不 push，除非用户之后明确更改当前任务约束。
