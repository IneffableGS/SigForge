# 开放问题与 owner 决策登记

> **DRAFT — NOT APPROVED — AUDIT OUTPUT**

## 目的与边界

集中列出无法由只读审计自行决定的事项。每项状态目前均 `OPEN — HUMAN-DECISION-REQUIRED`。下列建议是便于决策的推断，不是默认批准。基线：2026-10-10 / HEAD `139eef6ea6acc46680540503c587b11ab99b99c9`。

证据来源：各主题 DRAFT、`AUDIT-CALIBRATION.md`、`CI-ROOT-CAUSE-REGISTER.md` 及项目 contracts/AGENTS。相关文档以本目录 [README](README.md) 为索引。相应人类/领域 owner 决定语义；正式批准应指向正式决策/合同，本登记只由审计维护者在获批决定后更新。

| ID | 决策者建议 | 决策问题与选项 | 审计建议 | 影响与风险 |
|---|---|---|---|---|
| D-01 WIP ownership | 仓库维护者 + 各作者 | 28 tracked modified、242 untracked path 中哪些属于哪个任务/作者/批准状态？可保留、单独归档、提交还是弃用？ | 先逐路径认领与分批，不通过这次审计清理或提交。 | 未认领内容若混入生产事实，易造成合同/身份漂移和误提交。 |
| D-02 ResearchUnit/admission authority | Research / data contract owner | requirement、unit、market profile、lock 的 canonical producer/consumer 是什么？旧 API 如何兼容或 fail closed？ | 按已批准 H03/H04 等合同及当前 HEAD 对照，不直接采用 WIP 接缝。 | 决定 G2/G3 的入口和全部 lineage。 |
| D-03 合法研究首条垂直切片 | Research owner + data owner + human approver | 当前是否存在已获批的非保护 slice？若没有，优先选择哪个 hypothesis、市场范围、时间和成本限制？ | 先批准一条真实、可追溯、可重放且不触碰冻结数据的窄切片。 | 无合法输入就不能开始 Research→Qualification 实际验收。H03 特定请求不能代替选择。 |
| D-04 P5 continuity disposition | P5 owner + 具授权审批人 | 缺失的 2026-08-31 至 2026-09-03 chain 是否通过新的 day-0 chain 重建连续性，批准范围及证明是什么？ | 仅由 owner 明确书面批准；绝不回填缺日期。 | Governance 保持 FAIL_CLOSED；处理影响 readiness，但不能改写既有历史。 |
| D-05 CI/dependency policy | 仓库/CI/依赖维护者 | 采用什么唯一 lock/constraints 管理格式、更新节奏与多 OS/Python 支持矩阵？ | 选与现有安装/CI 最契合的单一机制并让依赖扫描共用同一解析。 | 依赖 advisory 与环境复现性；短期可能增加 lock 更新维护。 |
| D-06 Governance layer boundary | architecture owner | `contracts -> layer7_evolution` 的具体违规边由谁维护？正确的依赖方向及领域边界是什么？ | 先定位源文件/调用者和合同 owner，再选择最小合法修复。 | 不能删/放宽 governance 规则；当前 root path unknown。 |
| D-07 Evaluation/Evolution ownership | Evaluation/Evolution/Research owners | Layer 7 evaluator、M24 economic boundary 和 finding→ResearchIntent adapter 的各自 owner、持久化真源、生产 caller/side effects 是什么？ | 分离 Evaluation 事实、Evolution proposal 和下一 ResearchIntent；自动回流另行审批。 | 影响反馈主线、重复状态和 identity/cause lineage。 |
| D-08 只读 API / UI access model | API + Security + domain owners | Research lifecycle read API 的用户、资源 scope、数据隔离和 auth mode 如何定义？现有 `/ui` 例外对哪些 paths 生效？ | 用后端 owner 提供只读 projection；有副作用的 trade paths 做独立 route 级授权。 | 权限过宽会导致数据暴露或执行风险；本轮没有足够证据确认 exploit。 |
| D-09 Evolution optimizer side effects | Evolution/ops owner | `dry_run=False` / `auto_apply=True` 默认配置在什么 entrypoints/deploy profiles 生效？什么人/authority 可允许配置写？如何停止/审计/回滚？ | 先核实生产 reachability；确认前不要将其当安全默认，也不在本审计修改配置。 | 可持久变更 `sigforge_regime_weights.yaml`；生产影响路径目前 unknown。 |
| D-10 Model evaluation authorization | Research + data/security/legal owner | 哪个模型/任务/数据集/服务费用可被评估？TimesFM-3 自托管非商业限制是否适用于具体评估；Jev 是否可发送指定数据？ | 先批准本地离线、真实但允许使用的数据 + baseline；服务数据外发单独批准。 | license/隐私/算力/成本/供应商边界；模型不获生产授权。 |
| D-11 执行验证阶段 | Production/risk/security owner + human approver | 何时以及以何种环境单独批准 paper、testnet，再到 production lifecycle 验收？human approval 的 owner/evidence 是什么？ | 必须在 G4/G5 contracts 与 risk/HITL/recovery 完备后分别审批。 | 用户目标包含 live trading，但目标不是当前授权。 |
| D-12 前端优先级 | Product/domain/API owners | 是否先建 ResearchRun→Qualification 只读 UI，还是先完成其他生命周期 query/API？ | 建议从已闭合的 canonical read DTO 开始，不复制 domain logic。 | 需要状态 API 和 auth contract；无此条件 UI 会产生伪权威展示。 |
| D-13 目标系统部署/服务边界 | Architecture/operations owner | 现有 layers 是否只需补接线，还是确有分拆 API/service/runtime 的证据？ | 先完成 one canonical vertical slice 再评估；当前证据不足以要求重建服务拓扑。 | 过早重构扩大迁移、identity 和运行风险。 |

## 需要优先决定的顺序

1. 认领目标切片涉及的 WIP，但不要试图一次性决定全仓 242 条路径。
2. CI/依赖/治理 owner 先明确阻塞修复边界及 P5 的审批责任。
3. Research/data owner 选择一个合法、非保护、身份完整的输入切片。
4. 只有垂直 slice 明确后，决定 lifecycle read DTO/UI 和 model benchmark 是否有价值。
5. 生产/testnet 的任何阶段另行提交风险/人审/运行授权，不从研究验收自动解锁。

本页由下一次获批决策的记录者更新；批准事项必须指向正式 decision/contract，不应只修改此审计 DRAFT。
