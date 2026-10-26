# HG-BATCH-1026B — 第二批"现在就能做的工程"与待所有者事项

> **类型：** 治理决定记录（把会话中所有者的决定落成文件）+ 实施授权
> **日期（UTC）：** 2026-10-26
> **变更台账：** CHG-2026-10-033
> **状态：** **已批准** — 所有者 2026-10-26 原话："2、“4. Engineering work available now ”，该项内容全部批准开发。 3、“1. Waiting for you”，该项内容全部批准。"
> **approved_by：** IneffableGS（仓库所有者）。本文由 AI 助手起草，只负责记录决定。
> **不在范围内（不变）：** 冻结区；受保护阈值（22/50/200/35/3）与 `PRODUCTION_MIN_EDGE_BPS`；D7 / C06–C08 / HITL；真实下单；超出证据的晋级；已冻结的预注册及其锁文件。

## 一、批准的工程（"现在就能做的工程"）

| # | 事项 | 范围 / 边界 | 结果 |
| --- | --- | --- | --- |
| 1 | 修复 bookTicker（`/public`）反复重连 | 只改采集脚本与 `layer1_data/stream_accumulation.py`；健康阈值（120 s / 600 s）不变 | 报价覆盖率约 72% → 约 99%（见第三节） |
| 2 | 进一步缩小 import 循环（当前 11） | 只拆反向依赖、不改行为；上限只按实测值下调 | 11 → 8，上限改为 8 |
| 3 | 订单流面板改为增量构建 | 不得改变已冻结的因子定义 | **推迟**：`derivative_panels.py` 在 H-NEWINFO 锁文件中按字节哈希，冻结期内不能改（见第三节） |
| 4 | 继续 L2 方向模型（OI-11） | 探索性扫描不是治理证据；只有明显优于基线才预注册 | 价格因子多因子排序器扣成本后为负，不预注册 |

## 二、批准的待所有者事项（"Waiting for you"）

| 事项 | 决定 | 落实 |
| --- | --- | --- |
| 合并 PR #26 | 批准 | 已合并（`a3342b3`） |
| OI-33 Santiment | 关闭该源直到有新 key | `config/sigforge.yaml` 中 `santiment.enabled: false`（`8c10b03`）；所有者拿到新 key 后改回 `true` |
| OI-32 CryptoQuant | 移除 | 从 `data_providers.onchain.providers` 删除（`8c10b03`） |
| 电池供电下休眠 | 改为"从不" | `powercfg` 直流睡眠 / 休眠均为 0（已核对） |
| OI-02 年化门槛 | 批准方向 | 需要证据（OI-26）才能定门槛，本批无可执行内容 |

## 三、实施记录

**bookTicker 重连（事实）。** 10-26 09:07 唤醒后，`/public` 连接约每 15 秒断开一次（"no close frame received or sent"），`/market` 稳定，CPU 负载低。经同一本机代理做对照试验：

- 20 个币放在一条连接上（约 1300 条/秒），9.4 秒断开；
- 4 条连接各 5 个币，60 秒不断，总吞吐约 2300 条/秒；
- 每条连接 2 个币时，断线仍集中在 BTC、ETH 所在的连接上（这两个币各约 700 条/秒，无法再拆）；
- 独立连接的断线时刻不同。

实施方案：bookTicker 按轮转分成 4 个分片；BTC、ETH 所在的两个分片各加一条冗余连接；同一秒内按（事件时间，update id）保留最新报价，迟到或重复的报价不会覆盖新报价。aggTrade 仍走一条连接（重复会使成交量翻倍）。健康状态取所有连接中最差的一条，重连按连接分别计数。

线上结果（事实）：有报价的秒数占比由约 72%（单连接，01:20–01:35 UTC）升至 98.6%–100%（01:56–02:09 UTC，BTC 98.8%、ETH 98.6%、SOL 100%、XRP 98.8%）；13 分钟内重连 5 次（原约 4 次/分钟）。剩余缺口来自多条连接同一时刻断开（代理层面），冗余连接无法覆盖。

**import 循环（事实）。** 移动了五类代码：

- `derivative_history` 移到 `layer2_forecast/training`；
- bookTicker spike 审计移到 `layer7_evolution/research/bookticker_spike_audit.py`，原 `audit` 子命令改为提示新命令，并以 2 退出；
- `PANEL_SYMBOLS` 移到 `layer1_data/panel_symbols.py`，`wave2a` 原样再导出；
- `indicators` 移到 `layer1_data`；
- `news_features` / `news_llm` 移到 `intelligence`。

layer1_data、intelligence、layer3_scenario 因此离开循环，最大循环 11 → 8。剩下的 8 个包里，layer5_execution（冻结区）与 application、layer7_evolution 相互引用，冻结区不能改，所以继续缩小需要另行授权。

**订单流面板（事实 + 推断）。** 当前全量重算 23 个时点用时 8.1 秒（约 0.35 秒/点）。推断：到 H-OFLOW-1H 单次评估（720 期，约 2026-11-25）时约 4 分钟一次、每天两次，可以接受。评估完成后再改为增量构建，届时需同步说明锁文件的处理。

**L2 方向模型（事实，非治理证据）。** 用 `scripts/research/l2_xs_ranker_scan.py` 做 walk-forward 扫描，结果写入 `data/research/l2_xs_ranker_scan_20261026.json`：

- 方法：横截面秩特征做岭回归；目标为相对横截面均值的收益；扩展窗口，每 30 天重拟合；多空各 30%；成本按全换手每期 34 bps。
- 4h 面板（1 年）：排序器毛收益 −3.4 bps/期，单因子反转 +0.8 bps/期。
- 1d 面板（4 年）：排序器 +2.6 bps/期，反转 −1.7 bps/期。
- 扣成本后四者均显著为负；1d 排序器样本外 IC 为负（−0.030，t −3.7），说明系数不稳定。

结论：只用价格因子的排序器没有可交易的优势，不预注册。方向能力继续寄望于新信息假设族（H-NEWINFO、H-HLPOS）。

推断：H-XREV-4H 的历史毛优势远低于成本，前瞻评估大概率为 FAIL。该预注册已冻结，不做任何改动。
