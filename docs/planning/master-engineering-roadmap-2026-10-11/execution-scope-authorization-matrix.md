# Execution Scope and Authorization Matrix — Master Engineering Roadmap

> 审批材料（C3）。除非对应 `PAD-xx` 已由有权主体签署，否则所有 Sprint 均未授权。路线图批准（`PAD-01`）本身不授权任何 Sprint。Frozen Zone：`src/sigforge/layer5_execution/`、`src/sigforge/core/config/`、`src/sigforge/core/secrets/`、`src/sigforge/cli/live_preflight.py`、`src/sigforge/cli/small_live.py`、`soak_demo/`——任何 Sprint 不得修改。

## 0. 当前已获准/进行中的工作（截至本包生成）

| 工作 | 状态 | 授权依据 |
|---|---|---|
| Revision 1–3 规划文档修订与验收 | 已完成（本目录内文档） | 用户逐轮明确指令；仅限本目录 |
| 只读审计/复核 | 允许继续 | 各轮任务边界 |
| Sprint 执行、测试套件、研究、采集、推理、服务、testnet、venue、交易 | **全部未授权** | 无凭据；`PENDING_HUMAN_AUTHORIZATION` |

## 1. Sprint 授权矩阵

| Sprint | 目标/交付物 | 前置 Gate/决策 | 允许修改 | 明确禁止 | 测试与证据要求 | Frozen Zone | 完成标准 | commit/验证要求 | 所需审批 |
|---|---|---|---|---|---|---|---|---|---|
| `SP-00`（DEV-00/24） | 可重复 CI/依赖/治理；WIP 边界 | `HD-01..04a`（`PAD-11/12`）+ `HD-03`（`PAD-13`）+ `HD-05`（`PAD-14`） | CI 配置、锁策略、测试基建、治理修复（逐路径经 `HD-01` 认领） | Frozen Zone；既有 WIP 覆盖；依赖 advisory 忽略；skip 弱化 | 同 SHA CI/依赖审计/Governance 原始结果；失败簇回归测试 | 逐路径检查 | required 矩阵通过且无弱化；owner/失败原因可追溯 | 显式路径 stage；完整 diff 审查；不自动 push | `PAD-11`+`PAD-12`+`PAD-13`+`PAD-14` |
| `SP-A1`（DEV-01..05） | 授权离线 Research vertical | `HD-06a..e`（`PAD-10`） | 研究入口/合同修复（限定认领路径） | H03/RG-05/RG-06/WP-2 重跑；采集；受保护输入 | admission→run→Evidence→Qualification 身份一致原始结果 | 检查 | 同一输入身份闭环；UNKNOWN 如实落盘 | 显式路径；原始结果归档 | `PAD-10` |
| `SP-A2`（DEV-06..08） | Qualification→Candidate→Certification→Authority | `SP-A1` 合格输出；WIP 边界批准 | 生产者/注册表代码（认领路径） | 合成生产 Candidate；自动建 grant | producer/store 正负测试原始结果 | 检查 | exact lineage + 人类 grant 流程证据 | 显式路径 | 权限 grant 属人类过程，代码授权另批 |
| `SP-A3`（DEV-09..11） | StrategyContext + canonical orchestration + paper 收敛 | `HD-07..09`（待登记决策）；`HD-04b` 不阻塞隔离准备 | provider 合同、orchestrator、TradeService paper 分支（认领路径） | 生产 caller 启用；未批准数据源 | 集成测试 + 收敛测试（persisted-ID 四类非法拒绝）原始结果 | 检查 | 隔离集成 + persisted-ID 收敛；不得宣称生产激活 | 显式路径 | 架构决策（`HD-07..09` = `PAD-15/16/17`，未决）+ `PAD-08` 范围授权 |
| `SP-A4`（DEV-12/13） | 执行链 + D8 接线 + 隔离 OMS 仿真 | `SP-A3`；`HD-04b/c/d`；`HD-15` 隔离范围 | DEV-12 接线（认领路径）；仿真配置 | OMS/venue 真实调用；D8 override；Frozen Zone 语义改动 | D8 接线四项测试 + 隔离 E2E 原始结果 | **关键**：layer5_execution 只读 | 拒绝点可审计且先于 OMS；无 venue 调用断言 | 显式路径 | `PAD-05/06/07` + 隔离范围批准 |
| `SP-B1`（DEV-17/18） | 合成持久化验证 | `HD-01` 认领 + 临时存储隔离 | untracked feedback WIP 测试 | 真实 fill 主张；生产 DB；调度 | 12 用例原始结果 | 检查 | 指纹/幂等/回滚通过；Intent 保持 pending | 显式路径 | `PAD-11` 范围认领 |
| `SP-B2`（DEV-14..16,19） | venue lifecycle + fill verifier | `HD-10`（`PAD-18`，未决）、`HD-11`（`PAD-19`，未决）、`HD-15`（`PAD-09`）、`G-20` 契约 | DEV-16 verifier（非 Frozen Zone 路径） | 未授权 venue 操作；真实 fill 采集未批前启动 | verifier 独立测试 + 获准环境证据（分层） | **关键** | G-20 证据链 + 独立测试通过 | 显式路径 | `PAD-06/09` + 独立 venue 授权 |
| `SP-B3`（DEV-20/21） | 人工审核释放 + 调度 | `HD-12/13/14` | review/release 基建（认领路径） | 自动释放；绕过 canonical entry | 鉴权/append-only/幂等测试原始结果 | 检查 | 审核记录可回读；无自动调度 | 显式路径 | `HD-12/13/14`（`PAD-20/21/22`，未决）+ `PAD-08` |
| `SP-UI1`（DEV-22） | 只读 status projection | `HD-16` | API/UI 只读层 | 副作用端点；第二状态 owner | auth/UNKNOWN/error/browser 测试 | 检查 | 只读投影验证 | 显式路径 | `HD-16`（`PAD-23`，未决）+ `PAD-08` 范围授权 |
| `SP-MODEL1`（DEV-23） | 模型评估 | `HD-17` | 评估脚本/沙箱 | 下载/推理/数据外发未批前启动 | 可复现 baseline 报告 | 检查 | 许可/隐私/成本批准后执行 | 显式路径 | `HD-17`（`PAD-24`，未决）+ `PAD-08` 范围授权 |

## 2. 明确持续禁止（直到相应独立授权签署）

- 任何 mainnet/testnet 订单、真实资金操作、venue API 写操作。
- 任何研究运行、数据采集、模型推理、服务启动。
- 任何 Frozen Zone 写入；任何 `baseline-worktree-manifest.md` 修改。
- 以本路线图批准替代 `G-04/G-08/G-10/G-17/G-18/G-19/G-20` 任何证据要求。

## 3. Sprint 授权状态登记（Phase D，2026-10-12）

登记规则：授权状态只能由对应 PAD 的有权主体决定改变；本包生成时全部为 `NOT_AUTHORIZED`（默认安全状态=不授权、不关闭 Gate、不解除阻断）。`AUTHORIZED_CONDITIONAL`/`AUTHORIZED_READY` 只能在真实人类决定后由其登记；`BLOCKED` 表示存在未解决阻断条件。

| Sprint | 授权状态 | 授权 PAD（未决） | 启动前置未满足项 |
|---|---|---|---|
| `SP-00` | `NOT_AUTHORIZED` | `PAD-11`+`PAD-12`（含 `PAD-13/14`） | HD-01..05 未决；CI 失败簇 owner 未定 |
| `SP-A1` | `NOT_AUTHORIZED` | `PAD-10` | HD-06a..e 未决；无合格研究输入 |
| `SP-A2` | `NOT_AUTHORIZED` | `PAD-08`（+`PAD-11` WIP 边界） | SP-A1 合格输出不存在 |
| `SP-A3` | `NOT_AUTHORIZED` | `PAD-15/16/17`+`PAD-08` | HD-07/08/09 未决 |
| `SP-A4` | `NOT_AUTHORIZED` | `PAD-05/06/07`+隔离范围批准 | HD-04b/c/d 未决；`G-08` BLOCKED；隔离范围未批 |
| `SP-B1` | `NOT_AUTHORIZED` | `PAD-11`（WIP 认领） | feedback WIP 认领未决 |
| `SP-B2` | `NOT_AUTHORIZED` | `PAD-18/19`+`PAD-09`+独立 venue 授权 | `G-20` 契约未决；环境未批；`G-17` BLOCKED |
| `SP-B3` | `NOT_AUTHORIZED` | `PAD-20/21/22`+`PAD-08` | HD-12/13/14 未决；B2 Finding 不存在 |
| `SP-UI1` | `NOT_AUTHORIZED` | `PAD-23`+`PAD-08` | HD-16 未决 |
| `SP-MODEL1` | `NOT_AUTHORIZED` | `PAD-24`+`PAD-08` | HD-17 未决；许可/成本未批 |
