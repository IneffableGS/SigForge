# HG-EVOLVE-1103 — 证据驱动改进第一轮的待决事项 D1–D5

> **类型：** 治理决定记录（把会话中的所有者决定落成文档）+ 实施授权
> **日期：** 2026-11-03
> **状态：** **已批准**。所有者 2026-11-03 的原话："D1-D5 全部按你的最优推荐去执行"。
> **approved_by：** IneffableGS（仓库所有者）。由 AI 助手起草，只负责记录决定。
> **依据：** `docs/refactor/2026-11-03-evidence-driven-evolution.md` §3（每一项的"推荐"即本次批准的内容）。

## 批准内容与边界

| 项 | 批准内容 | 边界（不在本次批准范围内） |
|---|---|---|
| D1 | `measure.factor_long_short_returns` 改为与收益无关的分数加权并列处理（默认），作为证据版本 `factor_long_short_q30_v2`；`v1` 行为保留为显式选项，只用于复现。H-XREV-4H 与 H-NEWINFO 族在单次评估之前按修订文档使用 v2 | 不改原预注册文档、锁文件、被锁定的源码、门槛、单元定义；已记录的 v1 证据不重算 |
| D2 | 建立最小范围的发现层：探索性因子筛选与探索卡，每次运行自动写入 `exploration_accounting`。第一批用途：复现 `l2_xs_ranker_scan.py` 的单因子反转结果（作为工具验收）；在 Data Vision 一年历史上筛选衍生品因子 | 发现层的结论只是"是否值得预注册"的参考，不是证据，不进入任何门禁；新预注册仍需所有者批准 |
| D3 | 只对支撑预注册单元的面板（`factor_panels_v2`）开启本地故障的邮件告警，沿用 `data.source_health` 事件（P2） | 其他本地采集器保持只在界面上可见 |
| D4 | 量化幸存者偏差：建立研究用的按时点成员资格（每月按过去成交额取前 N，含已下架交易对），在静态 universe v2 与按时点 universe 上运行同一扫描并比较 | 新成员资格只用于发现层和历史研究；不替换 v1 / v2 合同，不进入 claim / 前瞻单元 |
| D5 | S1：OI-27 的 LLM A/B 结束（2026-11-13）后，没有正向证据的 LLM 组件从代码库归档。S2 / S3：核实 bandit、PPO / 离线仓位、情景仿真、Freqtrade 集成的调用方，没有运行时调用方的直接归档，有依赖的先给出迁移方案 | 归档不涉及冻结区、D7 / C06–C08 和任何下单路径；改变 CLI 命令集时同步更新 golden |

## 执行记录（2026-11-03）

| 项 | 结果 | 台账 |
|---|---|---|
| D1 | 已实施：`measure.py` 默认分数加权，新增 `long_short_leg_weights`；`validation_runner` 证据标识升为 `v2`；修订文档 `docs/research/2026-11-03-long-short-tie-handling-amendment.md`。10 个锁定文件哈希复核全部一致。冻结前 181 期 `funding` short 毛收益：v1 −16.35 → v2 −2.47 bps/期 | CHG-2026-11-001 |
| D3 | 已实施：`source_health.ALERTING_LOCAL = ("factor_panels_v2",)` | CHG-2026-11-002 |
| D2 | 已实施：`factor_screen.py`、`vision_derivative_factors.py`、`scripts/research/factor_screen_batch.py`。工具验收复现了 `l2_xs_ranker_scan.py` 的反转结果。首批 10 个 Data Vision 衍生品候选（4h、1d × 5 个因子），扣成本后没有一个有优势，没有值得预注册的候选 | CHG-2026-11-003 |
| D4 | 已实施：`pit_membership.py`、`scripts/research/pit_universe_survivorship.py`。静态 v2 的幸存者偏差约 +8 bps/天（下限）；横截面反转的结论不变 | CHG-2026-11-004 |
| D5 | 已核实：Freqtrade 集成是在用的执行后端，不归档；bandit、离线仓位、情景仿真的迁移方案登记为 OI-45，2026-11-13 后执行 | CHG-2026-11-005 |

验证：新增测试均先失败后通过；全量测试 8874 passed、21 skipped、0 failed（`-n 4`，4 分 55 秒）；冻结区零 diff。
