# 研究可信度运行手册

| 字段 | 值 |
|---|---|
| **范围** | 回测可信度标签、研究验证路径、研究可信度门禁开关 |
| **读取方** | `sf admin live-gate`（`application/live_gate.py` 按文件名检查本文件是否存在） |
| **版本** | 2026-11-04 恢复并更新（OI-49）。原版在 2026-10-20 的文档精简中被删除（`2024f41a`），原文见 tag `pre-refactor-baseline` |

原版第 2 节介绍的 `sf walk-forward` 命令已在 2026-10-25 删除（OI-10，`0885e1c`）。本版只描述当前代码里实际存在的东西。

---

## 1. 加仓与实盘的依据

回测可信度标签（`contracts/backtest_disclosure.py` 的 `BacktestDisclosure.trust_label()`）只是**披露**，不能单独作为加仓或下单的依据：

| 标签 | 条件 |
|---|---|
| `TRUSTED` | 第 3 节的必填字段齐全，且 `walk_forward_passed=True` |
| `INDICATIVE` | 必填字段齐全 |
| `UNVERIFIED` | 必填字段不全；**不得**作为任何加仓证据 |

能授权真实下单的只有生产授权链：策略通过认证（CERTIFIED）→ 人工授予生产策略授权（`granted_by`）→ 持久化的标准生产决策 → 人工签发的生产执行授权（`approved_by`）→ 生产执行资格（8 项条件合取）→ 人工批准。边界说明见 `docs/system-knowledge/41-research-to-production-boundary.md`。

## 2. 研究验证路径

- 已删除：`sf walk-forward` 命令与 `application/walk_forward.py`（OI-10）。
- 配置项 `research_trust.walk_forward_spine_v0` 与 `live_comparison_v0` 仍在 `core/config/settings.py` 中，但已经没有实现模块。`config/sigforge.yaml` 把它们设为 `true`，所以 live-gate 对 `walk_forward_spine_v0` 报 pass，**但这个 pass 不对应任何实际验证**（OI-49 记录在案，是否移除这两个开关待定）。
- `walk_forward_passed` 目前的来源：
  - `layer2_forecast/validation.py` 从模型验证报告中读取；
  - `sf admin model-validation`、`model-health-check`、`model-revalidation-status` 的 `--walk-forward-passed` 开关。这是**人工声明**，不是计算结果，不能当作研究证据。
- 现行研究验证路径：
  1. 预注册并冻结规则（锁文件记录哈希）；
  2. 数据到期后只评估一次；
  3. 2026-11-04 之后预注册的单元用周期无关研究门槛判定（`layer7_evolution/research/period_invariant_gate.py`；依据见 `docs/governance/2026-11-03-research-gate-frequency-invariance-proposal.md`）；之前已冻结的单元按各自锁定的规则判定；
  4. 依次经过 Claim → 资格审查 → 候选 → 认证。

## 3. BacktestDisclosure 字段填写规范

| 字段 | 说明 | 示例 |
|---|---|---|
| `assumptions` | 回测假设列表 | `["zero slippage", "full fill"]` |
| `live_gap` | 与实盘的定性差距 | `"回测无滑点；实盘实际滑点约 0.05%"` |
| `slippage_model` | 滑点模型 | `"zero"` / `"fixed_bps:5"` / `"pct:0.001"` |
| `funding_included` | 是否含资金费率 | `False` |
| `partial_fill_model` | 部分成交模型 | `"full"` / `"none"` |
| `data_period` | 数据时间范围 | `"2024-01-01/2026-01-01"` |
| `walk_forward_passed` | 是否通过滚动样本外验证（见第 2 节） | `None`（未验证） |
| `live_comparison_available` | 是否有实盘对照 | `False` |

## 4. 研究可信度门禁开关

开关有两处，彼此独立：

- **配置项** `research_trust.research_trust_v0`：
  - 代码默认 `false`；
  - `config/sigforge.yaml` 与 `config/sigforge.example.yaml` 设为 `true`；
  - 只被 live-gate 读取（`true` 报 pass，`false` 报 warn）。
- **工作流节点参数** `alpha_gate` 节点的 `research_trust_v0`（`workflow/nodes/alpha_gate.py`）：
  - 只有节点参数设为 `true`、且上下文带有 `research` 信息时才检查；
  - 缺 `assumptions`、`live_gap` 或 `data_period` 时，拒绝并写入 audit 告警 `research_trust_gate`；
  - 截至本版，仓库内没有任何工作流定义设置这个参数。
