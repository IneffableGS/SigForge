# SigForge 文档体系总索引与治理规范（SSOT）

> **生效日期**：`2026-12-14`
> **核心原则**：以当前真实代码、运行配置和有效治理约束为唯一事实基准；每一类信息只保留一个权威维护位置（Single Source of Truth），禁止多处重复维护或无序堆叠过程文档。

---

## 1. 权威文档地图（SSOT Matrix）

| 信息类别 | 权威文档（SSOT） | 职责边界 | 维护规则 |
|---|---|---|---|
| **项目入口与快速开始** | [README.md](../README.md) | 当前系统定位、核心架构速览、环境启动、安全边界与文档导航 | 仅描述当前活跃主线，不堆叠已冻结/已退役命令 |
| **工程协作与治理红线** | [AGENTS.md](../AGENTS.md) | 保护边界（Frozen Zone / Evidence Freeze）、Human Gate、STOP 条件、测试与文档同步规范 | 治理规则变化时同步更新 |
| **CLI、环境与编码约定** | [CLAUDE.md](../CLAUDE.md) | `.venv`/ARM64 环境、CLI/API/前端鉴权契约、测试命令、离线恢复与 RC 运行入口 | 与 `AGENTS.md` 通过引用分工，不重复复制 |
| **系统架构与技术设计** | [DESIGN.md](../DESIGN.md) | 模块架构、源码路径、调用链、数据与验证合同、技术债及 Part II 前端视觉设计系统 | 架构/接口/数据合同变更时必须同步更新 |
| **产品定位与能力现状** | [PRODUCT.md](../PRODUCT.md) | 产品目标、核心用户工作流、按五态分级的能力现状清单 | 能力状态变化时必须同步更新 |
| **演进路线与未决事项** | [docs/ROADMAP.md](ROADMAP.md) | 统一项目路线图、里程碑、到期复核窗口（`2027-01-31`）与未决跟踪项 | 唯一路线图入口；禁止新建独立规划/OI 文件 |
| **重要变更与审批台账** | [docs/governance/CHANGE-LEDGER.md](governance/CHANGE-LEDGER.md) | Human Gate 决定、策略授权、冻结变更等只追加审计台账 | 仅追加，禁止改写历史行 |
| **里程碑版本记录** | [CHANGELOG.md](../CHANGELOG.md) | 面向人读的高层里程碑演进记录 | 随重要版本/阶段交付更新 |
| **领域知识库** | [docs/system-knowledge/README.md](system-knowledge/README.md) | Research/Production 双主线原则、边界矩阵、量化方法论目录 | 按任务按需阅读与局部同步 |
| **架构决策记录（ADR）** | [docs/adr/](adr/) | 不可静默覆盖的历史与现行架构决策 | 新增决策按编号追加，不删除有效历史 ADR |
| **术语与命名规范** | [docs/glossary.md](glossary.md) · [docs/architecture/naming-conventions.md](architecture/naming-conventions.md) | 领域术语表、命名与模块前缀约定 | 新概念先登记后使用 |

---

## 2. `docs/` 目录结构与保护级别

| 目录 | 定位与内容 | 保护级别 |
|---|---|---|
| `docs/README.md`、`docs/ROADMAP.md` | 全仓文档总索引、SSOT 规范与统一演进路线 | **活跃维护** |
| `docs/architecture/` | 核心架构宪法、执行真相、风控/安全控制平面、数据溯源与命名规范 | **活跃维护** |
| `docs/ops/` | 现役运维手册（离线恢复、部署安全清单、Lighthouse Ubuntu 部署手册、数据盘点、模型准入、晋级/HITL、可观测性等，14 份） | **活跃维护（部分被代码/CI 引用）** |
| `docs/system-knowledge/` | 分层领域知识库（23 份） | **活跃维护（部分被配置引用）** |
| `docs/history/` | 结构化历史总结（2026-07 加固、2026-10/11 重构与 OI、工作台规格演进、冻结与退役清单，4 份） | **只读归档/阶段补充** |
| `docs/research-notes/` | 文献调研与因子研究参考笔记（原根目录 `reports/` 与 `research_notes/` 合并归口） | **参考资料** |
| `docs/adr/` | 架构决策记录（46 份） | **只追加（不可删除有效历史决策）** |
| `docs/governance/` | Human Gate 决定、实验实盘范围 JSON、`CHANGE-LEDGER.md`（120 份） | **承重/受保护（代码按路径读取）** |
| `docs/research/` | 预注册、锁文件、研究单元证据与评估记录（218 份） | **不可变历史证据（严禁修改/移动）** |
| `docs/audits/` | 正式系统审计、P5 连续性链、就绪与 RC 交付验收记录（102 份） | **不可变历史证据（治理与测试按路径读取）** |
| `docs/registries/` | `confirmatory_tests.json` 等登记表（3 份） | **不可变历史记录（代码读取）** |
| `docs/system-reconstruction/` | A2 方向声明与 H03 统计合同锁（22 份） | **不可变历史证据（代码引用）** |
| `docs/hardening/` | 保留 `live_gate.py` glob 守护的 9 份加固验收报告与运行手册 | **承重保留（`tests/test_live_gate.py` 守护）** |
| `docs/audit/`、`docs/spikes/`、`docs/superpowers/specs/`、`docs/freqtrade/`、`docs/implementation/`、`docs/refactor/OPEN-ISSUES.md` | 仅保留被代码、脚本、配置或 `docs/registries/` 直接引用的最小承重文档集 | **承重保留（`test_docs_references.py` / `test_data_usage.py` 守护）** |

> 根目录保留文档：`docs/cli-command-manual.md`（CLI 命令参考）、`docs/glossary.md`（术语表，代码引用）、`docs/A2_Alpha_Research_Infrastructure.md`（代码引用）。

---

## 3. 文档长效治理规则（面向开发者与 Coding Agent）

1. **禁止无序新建碎片文档**：
   - 禁止在仓库根目录新建临时报告、计划、笔记目录（如 `reports/`、`research_notes/`、`report/`）。
   - 禁止新建独立 Roadmap、Open Issues 表或阶段性计划目录（如 `docs/refactor/`、`docs/superpowers/plans/`）；演进计划与未决事项统一更新至 [docs/ROADMAP.md](ROADMAP.md)。
   - 过程性草稿与一次性分析仅写入会话 artifact 或 `.scratch/`（已 gitignore），不提交入库。
2. **优先更新权威文档（SSOT）**：
   - 代码/架构/接口变化 → 同步更新 `DESIGN.md`；
   - 产品能力状态变化 → 同步更新 `PRODUCT.md`；
   - 路线与里程碑变化 → 同步更新 `docs/ROADMAP.md`；
   - 重要审批/范围/门禁变更 → 追加至 `docs/governance/CHANGE-LEDGER.md`。
3. **承重与不可变证据红线**：
   - 严禁修改、移动或重生成 `docs/research/`、`docs/audits/`、`docs/registries/`、`docs/system-reconstruction/` 既有证据与锁文件。
   - 删除或移动 `docs/` 下任何文件前，必须运行 `pytest -q tests/characterization/test_docs_references.py tests/test_live_gate.py` 验证零断链。
4. **结构化归档原则**：
   - 阶段性文档退出活跃期时，必须提炼核心结论、失败经验与约束边界并入 `docs/history/`，再删除冗余过程文件；不得仅把废弃文件批量搬运至归档目录。
5. **工作区、分支与外部目录收敛规范**：
   - `D:\SigForge` 为唯一权威开发主项目（默认分支 `integrated`）。
   - 临时实验或审计不得在 `D:\` 盘长期滞留一次性工作副本；凡已合入或已落盘正式审计报告的临时目录应立即清理。
   - 确需保留的外部只读证据/归档目录须明确用途与生命周期：当前仅保留 `D:\SigForge-V1`（RC.1 / HG-4 RC.2 正式研究与前向精度产物）、`D:\SigForge-archive`（市场流退役归档）与 `D:\sigforge_research`（历史 `exp0`/`h-bbo` 采集产物）。
   - Git Worktree 必须经 `git worktree add/remove/prune` 规范管理，已完成合并的临时分支及时清理。
