# HG-BATCH-1026C — 持续开发授权（Santiment 恢复、爆仓监听器、import 循环第二轮）

> **类型：** 治理决定记录（把会话中所有者的决定落成文件）+ 实施授权
> **日期（UTC）：** 2026-10-26
> **变更台账：** CHG-2026-10-034
> **状态：** **已批准** — 所有者 2026-10-26 原话："1、批准合并 PR #27 2、已填入新的 Santiment key 3、继续未完成的工程，非严重阻塞，请一直开发，将不重要的阻塞项记录下来，后期再进行修复和全量测试。"
> **approved_by：** IneffableGS（仓库所有者）。本文由 AI 助手起草，只负责记录决定。
> **不在范围内（不变）：** 冻结区；受保护阈值（22/50/200/35/3）与 `PRODUCTION_MIN_EDGE_BPS`；D7 / C06–C08 / HITL；真实下单；已冻结的预注册及其锁文件；历史证据。

## 实施记录

| # | 事项 | 结果（事实） |
| --- | --- | --- |
| 1 | 合并 PR #27 | 已合并（`503a29e`） |
| 2 | Santiment（OI-33） | 新 key 带 key 探测通过；`santiment.enabled` 改回 `true`。`sf admin santiment-sync` 拿到 9/12 项：BTC、ETH 的交易所流入 / 流出、鲸鱼交易量、社交量，以及 SOL 的社交量。SOL 的 3 个链上指标服务端返回空，推断为该币种不支持这些指标。免费套餐的数据滞后 30 天，缓存标为 `restricted`，按 `max_lag_days_for_primary: 0` 不作为主数据源使用 |
| 3 | 爆仓监听器重连（OI-23） | 断线证据：10-26 10:17（本地时间）一次 20 秒 ping 超时后，进入约 3 分钟的重连循环，日志错误信息为空。修改：握手超时 30 秒、ping 超时 60 秒（ping 保留，因为该流稀疏，ping 是唯一的存活检查）；断线日志带异常类型，恢复时记录中断时长。只改 `layer1_data/sources/liquidation/binance_ws.py`，不在冻结区 |
| 4 | import 循环第二、三轮（OI-13） | 8 → 5 → 4，上限下调为 4，详见下文 |

import 循环第二轮移动了以下内容，行为不变：

- `layer2_forecast/risk_metrics` → `contracts/risk_metrics`（全系统唯一的 Sharpe 定义，只依赖 math）；
- `FactorEngine`（编排服务，含深度 analyze 与白名单同步）→ `application/factor_engine`；
- 收盘价的动量、波动、RSI 三个辅助函数 → `layer1_data/close_features`；
- `layer2_factor` 的 daily / leaderboard 改用结构类型 `FactorApp`，不再引用 `application`；
- CIO 叙事 → `layer4_decision/reports/narrative`；
- 插件开关 → `core/config/plugin_flag`（`plugins.flag` 原样再导出）；
- 内置插件 → `application/plugin_builtins`。

结果：layer2_factor、layer3_research、plugins 离开循环（8 → 5）。

第三轮：规范晋级闸门（registry / stages / evidence / gate）只依赖 contracts、persistence、core，却放在 layer7_evolution 里，导致 layer2_forecast 的准入与验证代码把 forecast 层拉进循环。

- 晋级闸门移为顶层包 `sigforge.promotion`，治理平面映射记为 Evolution；
- `walk_windows` 移到 `layer1_data`；
- 所有引用以及 copilot / 评估边界测试里的禁止导入清单同步改写，不留转发模块。

layer2_forecast 离开循环（5 → 4），上限 4。晋级数据库路径与晋级记录不变；实跑 `vol_model_qualify.py advance` 正常（仍在等待前瞻数据）。

剩下 4 个包：application、layer4_decision、layer5_execution（冻结区）、layer7_evolution。

- layer4_decision 有 5 处在运行时调用 L7（编排器里的 alpha 运行时、影子对比、组合、离线仓位、漂移控制），继续拆需要依赖反转，有行为风险；
- 冻结区不动时，下限为 3。

## 记录的非严重阻塞（后期处理）

见 `docs/refactor/OPEN-ISSUES.md`：OI-13 剩余部分、OI-33 免费套餐限制与 SOL 指标、OI-35 Santiment 无定时同步。
