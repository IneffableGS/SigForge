# 基线与保护清单

> **DRAFT — NOT APPROVED — AUDIT OUTPUT**

## 目的和边界

保存本轮审计开始时的仓库状态和保护范围。审计时点：2026-10-10 17:47:11 +08:00。该快照记录不代表所有 dirty 文件 owner 已识别，也不是提交建议。

## Git 与工作区基线

| 项目 | 观察 | 状态/说明 |
|---|---|---|
| 仓库 | `D:\SigForge` | 本地工作区 |
| 分支 | `master` | 工具输出 `## master...origin/master` |
| 本地 HEAD | `139eef6ea6acc46680540503c587b11ab99b99c9` | 本轮复核 |
| `origin/master` | `139eef6ea6acc46680540503c587b11ab99b99c9` | 既有只读远程核验，本轮未 fetch |
| tracked 修改 | 28 paths | 均已是 unstaged dirty 状态；不是本轮改动 |
| untracked 文件路径 | 242 paths | 快照时已存在；本轮未逐文件判定归属 |
| ignored 文件 | 未计数 | 可能含本地数据与缓存，不在能力判断内 |

本轮初始 `git status --short --branch` 显示大量 dirty/untracked 项，包括 `.codex/`、`artifacts/`、`data_runs/`、配置/合同/治理/系统重建文档、脚本、源码和测试路径。详细快照仍由当时 Git 状态/旧审计 handoff 保留；此处不复制全路径清单，以免再造一个易过期清单。任何 WIP 内容均不自动属于本地 HEAD、`origin/master`、CI checkout 或获批决策。

## 已有审计与目标目录

- 先前目录 `docs/planning/system-wide-audit-2026-10-10/` 已存在，包含旧轮 DRAFT 审计和新增校准材料；禁止覆盖。
- 本轮目录 `docs/planning/system-wide-foundation-review-2026-10-10-01/` 开始时不存在。本轮所有写入限于该目录 Markdown。
- 项目文档与历史 DRAFT 本身均受保护；被 Git 显示为 untracked 不代表可以删除或替换。

## 冻结区和禁止变更

既有审计记录并经本轮 `git status` 路径状态核对，以下冻结/敏感路径没有报告本轮开始时的 dirty 修改：

- `src/sigforge/layer5_execution/`
- `src/sigforge/core/config/`
- `src/sigforge/core/secrets/`
- `src/sigforge/cli/live_preflight.py`
- `src/sigforge/cli/small_live.py`
- `soak_demo/`

此路径状态只说明相对于 HEAD 未见 Git dirty 项；不能证明其内容正确、覆盖完整或可运行。H03 历史数据/研究产物、`data_runs/`、已有研究工件和所有其他 WIP 均继续保留。不得重跑 H03，不得回填/重写冻结历史。

## 本轮保护行为

- 未运行写入外部状态的研究、行情采集、交易所连接或交易操作。
- 未运行测试/build/lint/自动生成/格式化。
- 未 stage、commit、push、stash、reset、restore、checkout、清理或重命名任何已有路径。
- 未将任何 dirty/untracked 代码计作 HEAD 能力。
- 新增范围仅限本目录审计文档；最终文件清单见 [FINAL-DELIVERY-AND-CHANGE-MANIFEST.md](FINAL-DELIVERY-AND-CHANGE-MANIFEST.md)。

## 未确认

工作区修改/新增的真实 owner、批准状态、是否互相依赖以及是否可安全提交均 `INSUFFICIENT_EVIDENCE`。不通过全量打开、移动、归类、暂存或清理这些文件解决该不确定性。后续应由维护者/作者按路径认领，并用自己的基线和变更边界处理。

## 证据来源和更新责任

来源：本轮 `git status --short --branch`、`git rev-parse HEAD`、`Test-Path` 目标目录、旧审计 `AUDIT-CALIBRATION.md` 与当前项目边界说明。仓库维护者负责下一次快照；如 HEAD/WIP 状态变化，应创建新时间点记录而不改写历史快照。

相关文档：[AUDIT-METHODOLOGY.md](AUDIT-METHODOLOGY.md)、[CODEX-ENGINEERING-GUIDE.md](CODEX-ENGINEERING-GUIDE.md)。
