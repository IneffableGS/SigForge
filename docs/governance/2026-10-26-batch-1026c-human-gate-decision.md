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
| 4 | import 循环第二轮（OI-13） | 8 → 5，上限下调为 5，详见下文 |

import 循环第二轮移动了以下内容，行为不变：

- `layer2_forecast/risk_metrics` → `contracts/risk_metrics`（全系统唯一的 Sharpe 定义，只依赖 math）；
- `FactorEngine`（编排服务，含深度 analyze 与白名单同步）→ `application/factor_engine`；
- 收盘价的动量、波动、RSI 三个辅助函数 → `layer1_data/close_features`；
- `layer2_factor` 的 daily / leaderboard 改用结构类型 `FactorApp`，不再引用 `application`；
- CIO 叙事 → `layer4_decision/reports/narrative`；
- 插件开关 → `core/config/plugin_flag`（`plugins.flag` 原样再导出）；
- 内置插件 → `application/plugin_builtins`。

结果：layer2_factor、layer3_research、plugins 离开循环。剩下的 5 个包是 application、layer2_forecast、layer4_decision、layer5_execution、layer7_evolution。

- layer2_forecast 有 10 处引用规范晋级闸门 `layer7_evolution/promotion`；
- layer4_decision 有 5 处引用 L7 的 alpha 运行时；
- 冻结区 layer5_execution 与 application、layer7_evolution 互相引用。

不动冻结区时，理论下限是 3 个包。移动规范晋级闸门牵涉面广，记为后续事项（见 OPEN-ISSUES OI-13）。

## 记录的非严重阻塞（后期处理）

见 `docs/refactor/OPEN-ISSUES.md`：OI-13 剩余部分、OI-33 免费套餐限制与 SOL 指标、OI-35 Santiment 无定时同步。
