# 系统现状与可运行性结论

> **DRAFT — NOT APPROVED。工程现状审计；不得视为生产就绪声明。**

审计基线：2026-10-10；`master` / `139eef6ea6acc46680540503c587b11ab99b99c9`。远程 `origin/master` 在核验时与本地 HEAD 相同。证据边界与状态枚举见 [README.md](README.md)。

校准注记：本页记录上一轮 15:12–15:24 的系统审计快照；2026-10-10 16:11 的基线与 CI 根因复核见 [AUDIT-CALIBRATION.md](AUDIT-CALIBRATION.md) 和 [CI-ROOT-CAUSE-REGISTER.md](CI-ROOT-CAUSE-REGISTER.md)。后续文档优先于本页的 231 untracked 旧计数，但不提升任何节点为 runtime PASS。

## 结论先行

| 问题 | 结论 | 证据与限定 |
|---|---|---|
| 能否作为独立完整系统运行？ | **未证实，当前不能判定为可运行闭环（PARTIAL）** | 有 API/UI、独立评估器、研究/认证/执行各层实现；但未执行本地测试或服务，远程 Python 3.11/3.12 主测试失败，关键工作区模块不属于 HEAD。 |
| 最远可确认到哪里？ | HEAD 上能确认静态组件和单测覆盖；本地 WIP 工件触及 measurement/evidence 计算，但没有可接受的 canonical 全链路运行证据。 | `data_runs/real-validation-solusdt-1h/20261008T155405Z/` 是 untracked WIP：样本结果 net edge -34.245 bps、CI low -57.867、qualification `UNKNOWN`；其中 economic-qualified 标记 BTC/USDT 而 run 为 SOL/USDT，`economic_sample_ids` 为空，不能作正式产物或授权。 |
| Research 闭环是否实际可运行？ | **UNKNOWN / 未证实闭合** | HEAD 有 admission/replay/entry 结构；本地 `canonical_research_entry.py` 又含未提交的 market/unit-binding 变更。H03 当前授权请求缺少合法可追溯 `research_inference_ref`，状态 NOT APPROVED — BLOCKED。没有获批的新研究运行。 |
| 从 Research 到生产授权是否闭合？ | **未证实** | Candidate/Certification/Authority 的代码与测试存在；没有本次合法输入驱动的端到端运行证据。DRAFT 和 WIP 的凭据不是有效 production authorization。 |
| Decision → 执行 → EconomicSample 是否闭合？ | **静态代码有路径；runtime 未验证** | `StrategyDecisionStore`、C06 adapter、C08 authority、Pipeline、OMS、venue client 和 economic lifecycle 存在；不得据此声称实际订单或成交可运行。 |
| Execution → Evaluation/Evolution → ResearchIntent 是否闭合？ | **否，适配局部存在但生产接线未证实** | `economic_evaluation_boundary.py` 有 EconomicSample→Finding 和 Finding→ResearchIntent 纯函数；其模块明确禁止 Evolution/ledger/OMS side effect，`rg` 未发现生产调用方。单测验证对象构造，不证明后续 canonical entry 已运行。 |
| 模拟 / 测试网 / 真实资金各自状态？ | 模拟：`PARTIAL`；测试网：`IMPLEMENTED_NOT_RUN`；真实资金：`BLOCKED`（授权/运行均未证实） | 对应模拟 hard gate 在当前 CI run 通过，但 Linux 两个主测试 job 失败，不能外推为完整系统通过。真实资金路径无本次下单；生产门槛不可绕过。 |
| 最早断点在哪里？ | 先于生产执行：缺少一个经授权、具合法来源、身份与 requirement/admission 完整绑定的当前 Research 输入及成功运行证据。 | 对当前 H03 请求，直接阻塞是 `research_inference_ref` 来源不合法/不可追溯；这一判断只适用于该请求，不代表所有研究假设都被全局禁止。 |

## 证据状态

### FACT

- 远程仓库由 `origin=git@github.com:IneffableGS/SigForge.git` 确认；本地 HEAD 与 `origin/master` 的 SHA 均为 `139eef6ea6acc46680540503c587b11ab99b99c9`。
- 工作区在审计开始时有 28 个 tracked modifications、231 个 untracked 项。特别是 `canonical_research_entry.py`、`production_strategy_decision.py`、`layer7_evolution/research/evaluator.py` 有 tracked WIP；`canonical_submission.py`、`production_authority_gate.py`、`closed_candle_acquisition.py`、`research_unit_binding.py` 等是 untracked。不能把这些改动归入远程 master。
- `economic_evaluation_boundary.py:181-191` 把 finding 映射成 `ResearchIntent`，默认值含 `H03`、`BTC/USDT`、`1h`、120 bars。`rg` 发现其被测试调用，但未发现 `src/` 中生产调用方；实际 `canonical_research_entry` 调用发生在其他路径。
- 当前 UI 是 `src/sigforge/ui/static/{index.html,app.js,styles.css}`，由 FastAPI 静态挂载提供；页面请求分析、K 线、universe、factor、alpha、PnL、positions、trade/pending/confirm 和配置等 API，不请求 canonical Research/Evidence/Qualification/Certification/Authority 细粒度状态。
- 当前 master push 运行 `37876304091` 于 2026-10-09T02:48:25Z 启动、03:08:00Z 完成，失败；同一 SHA 的 Governance run `37876304122` 也失败。该 run 的 Windows hard-gate、live-mvp-hard-gate 和 gitleaks job 成功，不能抵消 Linux test 与 dependency-audit 失败。

### INFERENCE

- 问题不是“缺少全部代码”，而是层次很多、证据层级混杂：一些关键路径只在隔离测试或 dirty WIP 中有形态，尚未建立可信的 master-only 可重复闭环。
- 当前高风险在于合同/调用链/远程 CI/工作区 WIP 之间漂移。应先拆解 CI 失败与冻结基线，再验证一个经过授权的最小垂直研究切片；不能以批量清理或模型集成替代。
- UI 可展示现有分析与运行数据，但缺少把 canonical 身份、授权和状态以只读方式串联展示的已验证业务查询面。

## 分层判断

| 能力面 | HEAD / 已提交实现 | 本次运行证据 | 判断 |
|---|---|---|---|
| 开发环境 | `pyproject.toml` 声明 Python `>=3.11`，可选依赖组与 pytest 配置存在；未发现受版本锁定的 lockfile。 | 本机 Python 3.11.9；未做安装/测试。远程 Python 3.11、3.12 主测试失败。 | 环境定义部分具备，依赖解析可重复性不足。 |
| 单层模块 | 多层模块、合同和大量测试存在；完整目录扫描未做。 | 本次未跑任何本地测试。CI 中大量测试通过，但同一 job 有 89 项失败。 | `PARTIAL`，不得概括为“单层均可运行”。 |
| Research → Evidence → Qualification | canonical entry/admission/replay/measurement/evidence/qualification 代码与测试存在。 | 无本次获批且可追溯的端到端运行；H03 请求被阻塞。 | `IMPLEMENTED_NOT_RUN` / 指定 H03 `BLOCKED`。 |
| Qualification → Candidate → Certification → Authority | 生产代码与 gated entry 及测试存在。 | 无合法上游输出驱动的当前链路运行。 | `IMPLEMENTED_NOT_RUN`。 |
| StrategyDecision → TradeIntent → Policy/Risk/HITL → OMS | 静态调用边可追至 Pipeline/OMS；生产 ingress 含 fail-closed canonical 校验与 HITL 类型约束。 | 没有本次集成/venue 运行；远程部分硬门通过并非端到端证明。 | `IMPLEMENTED_NOT_RUN`。 |
| Binance / Execution Truth | ExchangeClient、Binance adapter、Order/Fill/Position/Truth 合同与测试存在。 | 禁止真实下单；未执行测试网请求或对账。 | `IMPLEMENTED_NOT_RUN`。 |
| EconomicSample / Evaluation / Evolution | EconomicSample 的身份/状态校验、经济生命周期和评估边界存在。 | 本地样本工件存在身份疑点；未验证真实 fill 的 canonical 样本。 | `PARTIAL`。 |
| UI / 运维 | FastAPI、health/metrics、静态 UI、若干运维与查询端点存在。 | 未启动服务或浏览 UI。 | `IMPLEMENTED_NOT_RUN`，canonical 生命周期观测 `INSUFFICIENT_EVIDENCE`。 |

## 关键断点与下一项证据

1. **研究入口**：先确定一个不触碰受保护历史、具有明确合法输入/授权的 ResearchIntent；在隔离、明确 output root 和固定数据来源后证明 requirement/admission/lock/replay/dataset identity 一致。当前不执行，因为 H03 请求未批准。
2. **生产授权**：必须用真实、持久化 canonical Decision 与有效 D7，验证 C06/C07/C08、attempt、venue readiness 和人工批准逐层 fail-closed；只可在单独授权的 paper/simulation 验收路径做，不真实下单。
3. **回流**：EconomicSample 应源自可对账 fill truth；Finding/ResearchIntent 适配器还需确定显式 identity 输入并由获批流程调用 canonical entry。`UNKNOWN` / `INSUFFICIENT` 必须保留。
4. **可观察性**：为用户提供只读且权限正确的 canonical 身份/阶段/拒绝原因查询之前，前端只能作为分析台，不能当作完整系统操作/诊断台。

## 未执行与限制

- 未运行本地测试、静态分析、API 服务、容器、交易或采集；没有重新跑受保护 H03、RG-05、RG-06、WP-2。
- 没有遍历全仓枚举死代码，也没有对所有接口进行动态安全审计；只跟踪任务相关调用链。
- 远程 CI 证据来自 GitHub CLI 的只读 runs/jobs/log 查询。扫描 advisory 证据已在 [CI-DEPENDENCY-AUDIT.md](CI-DEPENDENCY-AUDIT.md) 单列。
- 已有知识文档内的旧 HEAD/验证日期未自动升级；需 Phase 0 有证据地校准。
