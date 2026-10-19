# 当前架构与全周期能力矩阵

> **DRAFT — NOT APPROVED — AUDIT OUTPUT**

## 目的和证据时点

描述静态结构和能力证据成熟度，区分 HEAD、工作区 WIP 与运行证据。本轮 HEAD/工作区基线见 [BASELINE-AND-PROTECTION.md](BASELINE-AND-PROTECTION.md)。完整 22 节点静态路径在既有 [END-TO-END-MATRIX.md](../system-wide-audit-2026-10-10/END-TO-END-MATRIX.md)，本文件只压缩呈现关键闭环，避免其副本成为第二套事实源。旧矩阵源码核验时间主要为 2026-10-10 15:34，未在本轮逐条重读全部符号。

## 高层结构

```text
API / CLI / UI
      │
      ├── Research entry/admission → run/replay → Evidence/Claim/Qualification
      │                                                   → Candidate/Certification
      ├── Authority + canonical StrategyDecision → C06 TradeIntent
      │                                      → C07 Policy/Risk/HITL
      │                                      → C08 → Pipeline → OMS → Venue
      │                                                        ↓
      │                                            Execution Truth/reconcile
      │                                                        ↓
      └── Read/ops surfaces ← EconomicSample ← actual lifecycle
                             → Evaluation/Finding
                             → approved ResearchIntent → Research admission
```

图表示已识别概念/静态路径，不证明每条实线在同一 clean HEAD 上都可运行，也不意味着从 Evaluation 自动返回 research。

## 关键路径证据

| 路径 | 静态证据（HEAD / WIP 区分） | 测试/历史证据 | 当前审计结论 |
|---|---|---|---|
| Research intent → admission/run | HEAD 有 canonical entry/admission 结构；工作区 `canonical_research_entry.py`、research builder、unit-binding 等有增量 WIP，不能算 HEAD 能力。 | 有模块/contract tests；未启动本轮新 run。H03 一次性请求是 `NOT APPROVED — BLOCKED`，不等于所有 research 全局禁用。 | `PARTIAL`；合法 intent 及 lineage 的当前运行 `NOT RUN`。 |
| Run → evidence/claim/qualification | HEAD 有多层 producer/consumer 和测试；详细对象边界见旧矩阵。 | CI failure cluster 覆盖 provenance、qualification 和 artifact 等断言；无合法新产物驱动闭环。 | `PARTIAL` / `INSUFFICIENT_EVIDENCE`。 |
| Qualification → candidate/certification/authority | HEAD 有部分合同、registry 和测试；若干新的 authority/submission 实现仅在 dirty/untracked WIP。 | 现有测试不是对当前有效 qualification 输入的实际贯通。 | `PARTIAL`；不得以 WIP 填补 HEAD 缺口。 |
| Authority/Decision → intent/C07/C08 → OMS | 静态 StrategyDecision/C06/C08/Pipeline/OMS 路径可追踪；路径细节和行号在旧矩阵/架构审计中。 | CI 部分 live hard-gate 成功；本轮未运行相关测试、service、venue。 | `IMPLEMENTED_NOT_RUN`（静态接口层面）；无订单/执行 PASS。 |
| Venue / fills → Execution Truth | adapter 与 reconciliation/runtime truth 组件存在；adapter 接受不是 fill。 | 未连接 venue、测试网或模拟运行；CI 不能替代订单生命周期实测。 | `PARTIAL` / `NOT RUN`。 |
| Actual lifecycle → EconomicSample | EconomicSample contract 对 lifecycle/cost/identity 有要求。 | 本轮无可审计实际 fill 样本；旧报告提及本地可疑工件但该工件是 WIP。 | `IMPLEMENTED_NOT_RUN`；没有样本的经济 PASS。 |
| EconomicSample → Evaluation/Finding | 存在只读 boundary predicate 与不同职责的 Layer 7 legacy Evaluation/Reflection 路径。 | 测试验证局部对象和纯函数，不验证在当前主流中生产调用。 | `PARTIAL`；先明确 owner 和输入 truth。 |
| Finding → ResearchIntent → canonical entry | `research_intent_for_finding` 在 boundary 模块映射对象；旧 CodeGraph 调用路径只观察到 M24 测试 caller，未见生产 caller。默认字段可能含 H03/BTC/USDT。 | M24 测试不是已接线的下一轮研究。 | `IMPLEMENTED_NOT_INTEGRATED`（适配器层）；需 explicit identity 与获批 caller。 |
| API/UI 生命周期可观测 | 静态 UI 提供分析、市场、alpha、PnL、position/trade 操作等；当前未找到完整 canonical lifecycle timeline。 | bundle 未确认有端到端 UI 覆盖；服务和浏览器未启。 | `PARTIAL`；查询合同/权限/unknown 视图待建。 |
| CI / reproducible environment | CI/workflows 与测试存在，Python 声明 `>=3.11`；无已确认的依赖 lock/constraints。 | 当前同 SHA CI 和 Governance run 为 failure。 | `BLOCKED`（当前 CI gate），环境重现性 `PARTIAL`。 |

## 成熟度声明

- 可确认：多层静态组件、合同、API/UI、测试目录、CLI、CI/gov gate 均存在；从 strategy decision 到 OMS 有可读静态路径。
- 可确认：CI 在同 SHA 记录了失败；旧审计提取出多类失败证据、架构 boundary finding、P5 连续性缺链和依赖 advisory。
- 未确认：当前 clean HEAD 上全链路能否完成、任一合法研究输入能否贯穿到 Qualified、获批生产 authority 能否到 OMS/venue 并可靠恢复、真实 EconomicSample 是否可回流。
- 不可宣称：整体百分比成熟度、生产就绪、H03/H04 已授权、实时 venue 可用、WIP 已合入 master。

## 最小可靠闭环（建议）

按阶段完成并单独验收，而不是跨阶段同时构建：先选一个 owner 正式批准的非保护 research slice；绑定 requirement、unit、锁、dataset 和固定输入；从 canonical entry 实际运行至 evidence/qualification，保存可重放产物；然后在独立授权下验证资格到 authority 的拒绝/接受语义；执行与 venue/testnet 生命周期另做审批和演练；只有取得 actual fills 才建 EconomicSample。每一步 UNKNOWN 留在 UNKNOWN，不通过合成 PASS 跳步。具体阶段条件见 [TARGET-DEVELOPMENT-ROADMAP.md](TARGET-DEVELOPMENT-ROADMAP.md)。

## 证据来源、未确认与更新责任

来源：项目 system-knowledge、旧 `END-TO-END-MATRIX.md`、`AUDIT-CALIBRATION.md`、`CI-ROOT-CAUSE-REGISTER.md` 与 `ARCHITECTURE-AND-FRONTEND.md`。本轮未重新读取全部路径或运行调用图；如变更实现，以当前 HEAD 和批准合同重查消费者、测试与 provenance。每个领域 owner 负责确认该阶段的生产入口及验收，审计维护者负责同步状态，而不自行提升状态。
