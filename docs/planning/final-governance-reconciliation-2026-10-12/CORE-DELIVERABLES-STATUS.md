# Core Deliverables Status — 五类核心交付物核验（2026-10-12）

> 判级：已交付且完整 / 已交付但不完整 / 仅分散材料 / 未找到 / 无法验证。评级基于本轮只读核验（文件存在性、内容抽样、日期与 HEAD 绑定检查），非全文重审。

## 1. 终局架构图

**评级：已交付但不完整（多版本分散，无单一现行权威版本）。**

| 候选 | 路径 | 版本/状态 | 评估 |
|---|---|---|---|
| Target Architecture | `docs/architecture/SigForge_Target_Architecture.md` | 2026-07-18 Design Draft（23.6KB，文本图） | 历史目标态（Research→Prediction→Signal 旧主线）；早于现行 strategy-driven 治理线（E→F→G→H→I + EconomicSample 回环），裁决顺序声明其从属于 Accepted ADR/Constitution |
| Architecture Reality Map | `docs/system-reconstruction/02-architecture/01-layer-map.md` | post-A2 重建（引用 HEAD 9d9eea3 时代证据） | 最接近现行实现分层（GREEN/YELLOW 逐层+证据行号）；未绑定当前 HEAD 139eef6 的最新 WIP |
| 架构与前端盘点 | `docs/planning/system-wide-audit-2026-10-10/ARCHITECTURE-AND-FRONTEND.md` | 2026-10-10 DRAFT，绑定当前 HEAD `139eef6` | 当前 HEAD 的架构边界事实（C06/C08/OMS/EconomicSample），DRAFT 审计非权威架构图 |

**缺口：** 无单一"终局架构图"同时绑定（a）当前 HEAD、（b）现行治理主线（Research→…→EconomicSample→Research[n+1]）、（c）生产激活偏序。如需权威版本须另立 DESIGN/审计任务（本轮不创建）。

## 2. 现状与缺口矩阵

**评级：已交付但不完整（两个 vintage + 需重验项）。**

| 候选 | 路径 | 版本 | 评估 |
|---|---|---|---|
| Quant OS Gap Analysis | `docs/architecture/SigForge_Gap_Analysis.md` | 2026-07-18（M2 WP10） | 旧基线（0.6.0 七层流水线），不反映 post-A2 治理线 |
| Current State 事实地图 | `docs/system-reconstruction/07-current-state/01-current-state.md` | post-A2 重建（GREEN/YELLOW/RED） | 最接近现行；含 pytest 实测引用（19 passed，历史时点） |
| Critical Gaps Top10 | `docs/system-reconstruction/08-gaps/01-critical-gaps.md` | 同上 | P0-1 confidence producer / P0-2 cost carrier / P0-3 EconomicSample 三费；**与当前 WIP 的一致性需重验（本轮未验证代码现状）** |
| System Status / Issue Register | `docs/planning/system-wide-audit-2026-10-10/SYSTEM-STATUS.md`、`ISSUE-REGISTER.md` | 2026-10-10（HEAD 139eef6） | CI/依赖/Governance 快照（AUDIT_REPORTED，未查远端） |

**缺口：** 08-gaps 的 P0 断言（confidence/cost-carrier）与当前 36 tracked dirty WIP 的关系未在本轮重验；无法验证哪些已被 WIP 解决。

## 3. 开发节点清单

**评级：已交付且完整。** `docs/planning/master-engineering-roadmap-2026-10-11/development-node-registry.md`：25 节点（DEV-00..24），每节点含 primary milestone、deps、HD、Gate、Sprint、验收/退出、证据等级；Revision 3 维护（DEV-11/12/16 范围扩展）。本轮复算：状态 3 BLOCKED / 11 PARTIAL / 6 IMPLEMENTED_NOT_RUN / 4 HUMAN_DECISION_REQUIRED / 1 DEFERRED。

## 4. 里程碑及 Gate

**评级：已交付且完整。** `milestone-and-gate-registry.md`：9 MS（MS-00..08）、21 Gate（G-00..20）、Gate-to-Evidence closability 表、D8 八项谓词→权威映射表（含 `venue_valid`/readiness UNKNOWN）。

## 5. Sprint 映射

**评级：已交付且完整。** `sprint-sequencing.md`（10 Sprint 候选 + 偏序 + UNSCHEDULED 说明）+ `execution-scope-authorization-matrix.md`（逐 Sprint 范围矩阵 + Phase D 授权状态登记，全部 `NOT_AUTHORIZED`）。本轮 F2 修正 SP-00 前置 PAD 归属。

## 相互关系

- DEV 清单是 MS/Gate/Sprint 的唯一节点源；Gate 注册表引用 DEV 作为证据生产者；Sprint 矩阵引用 Gate/HD/PAD 作为前置；架构图/缺口矩阵为背景输入（多 vintage，未经本轮收敛）。
- 完整逐节点映射见 [CURRENT-DEV-SPRINT-MAPPING.md](CURRENT-DEV-SPRINT-MAPPING.md)。
