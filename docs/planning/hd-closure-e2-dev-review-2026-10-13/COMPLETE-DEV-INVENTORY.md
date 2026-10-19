# Complete DEV Inventory — 全量 DEV 盘点(2026-10-13)

## 盘点方法

权威登记:`development-node-registry.md`(DEV-00..24,25 节点)。交叉扫描:rg "DEV-\d+" 全仓(docs/src/tests,排除登记文件自身与本轮目录)。

## 结果

- **登记 DEV:25(DEV-00..DEV-24),连续唯一。**
- **未登记残留:"DEV-1" 独立 token ×1** — 来源为前轮生成的 `CURRENT-DEV-SPRINT-MAPPING.md` DEV-17 行 deps 截断(应为 DEV-18)。**本轮已修复**;非独立 DEV。
- **其他来源 DEV 编号差异:无**(治理文档/dev 仓库无 DEV-25+ 或旧编号体系)。
- 全量覆盖证明:扫描覆盖 docs/src/tests 全部文本;25 个登记 DEV 与 22 节点交叉映射(END-TO-END-MATRIX N01..N22 → DEV)一致。

## 25 节点状态矩阵(本轮后)

| DEV | 标题 | 状态 | MS | Gate | Sprint | 授权/验证 | 阻塞 |
|---|---|---|---|---|---|---|---|
| DEV-00 | CI/dependency/governance | BLOCKED | MS-00 | G-01 BLOCKED | SP-00 | 未授权 | HD-01..05 |
| DEV-01 | ResearchIntent/admission | PARTIAL | MS-01 | G-02 HD_REQ | SP-A1 | 未授权 | HD-06 |
| DEV-02 | Data source/Dataset/PIT | PARTIAL | MS-01 | G-02/03 | SP-A1 | 未授权 | HD-03/06 |
| DEV-03 | Replay/measurement | IMPL_NOT_RUN | MS-01 | G-03 | SP-A1 | 未授权 | HD-06 |
| DEV-04 | Evidence binding | PARTIAL | MS-01 | G-03/04 | SP-A1 | 未授权 | HD-01/06 |
| DEV-05 | Claim/Qualification | IMPL_NOT_RUN | MS-01 | G-03 | SP-A1 | 未授权 | HD-06 |
| DEV-06 | Candidate formation | IMPL_NOT_RUN | MS-02 | G-04 | SP-A2 | 未授权 | 上游输入 |
| DEV-07 | CertificationDecision | IMPL_NOT_RUN | MS-02 | G-04 | SP-A2 | 未授权 | 上游输入 |
| DEV-08 | Authority grant | BLOCKED | MS-02 | G-05 | SP-A2 | 未授权 | HD-01 |
| DEV-09 | Market snapshot | **完成(隔离/fixture)** | MS-03 | G-06 HD_REQ | SP-A3 | 实现授权已用 | HD-07/08 签署 |
| DEV-10 | Orchestration | **完成(隔离)** | MS-03 | G-07 BLOCKED | SP-A3 | 实现授权已用 | HD-09 签署+G-19 |
| DEV-11 | persisted-ID/paper 收敛 | **完成(收敛部分)** | MS-03 | G-08/09 | SP-A3 | 实现授权已用 | G-09 运行时批准 |
| DEV-12 | Policy/Risk/HITL/D8 | 未启动 | MS-04 | G-08 BLOCKED | SP-A4 | HD-04b/c/d 未决 | 权威归属裁决 |
| DEV-13 | OMS 隔离仿真 | 未启动 | MS-04 | G-09 | SP-A4 | 未授权 | HD-15 |
| DEV-14 | venue lifecycle | 未启动 | MS-05 | G-10/17 | UNSCHED | 未授权 | venue |
| DEV-15 | Execution Truth | 未启动 | MS-05 | G-11/17/18 | UNSCHED | 未授权 | venue |
| DEV-16 | EconomicSample | IMPL_NOT_RUN | MS-06 | G-12/20 | UNSCHED | 未授权 | HD-10 |
| DEV-17 | snapshot identity | PARTIAL(验证完成) | MS-06 | G-12 | SP-B1 | 已验证 | G-20 |
| DEV-18 | Finding/Intent store | PARTIAL(验证完成) | MS-07 | G-12 | SP-B1 | 已验证 | G-20/HD-11 |
| DEV-19 | Evaluation owner | PARTIAL | MS-06 | G-12 | UNSCHED | 未授权 | HD-11 |
| DEV-20 | review/release | HD_REQ | MS-07 | G-13 | UNSCHED | 未授权 | HD-13 |
| DEV-21 | target/scheduler | HD_REQ | MS-07 | G-14 | UNSCHED | 未授权 | HD-12/14 |
| DEV-22 | read API/UI | PARTIAL | MS-08 | G-15 | SP-UI1 | 未授权 | HD-16 |
| DEV-23 | model eval | DEFERRED | MS-08 | G-16 | UNSCHED | 未授权 | HD-17 |
| DEV-24 | 横切 | PARTIAL | MS-00 | G-01/08/11/15 | SP-00 | 未授权 | 随里程碑 |
