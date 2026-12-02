# 撤回四项前瞻研究单元（H-OICONF-4H、H-FUND-4H、H-HLPOS-24H、H-LOWVOL-1W）

> 状态：**已撤回**，2026-12-03（修订编号 `UNIT-WITHDRAWAL-2026-12-03`）。不做评估，不计入确认性检验次数，不重新分配显着性水平。
> 授权：所有者 2026-12-03 `DG-3`（台账 `CHG-2026-12-005`）：正式撤回全部 4 个单元，写入撤回记录、更新 `confirmatory_tests.json`、走规范 `LATER_WITHDRAWALS` 替代静默过滤，并停用仅为 `H-HLPOS-24H` 服务的 Hyperliquid 两个采集任务。
> 标记：**FACT** 已核实；**推断** 有依据但未验证。

## 1. 撤回对象

1. `H-OICONF-4H`（持仓量增长确认，4h 面板）：`docs/research/2026-10-26-h-newinfo-family-preregistration.md` → `2026-11-04` 分阶段修订（`UNIT-AMENDMENT-2026-11-04`）。
2. `H-FUND-4H`（资金费率逆向，4h 面板）：同上 `H-NEWINFO` 家族。
3. `H-HLPOS-24H`（Hyperliquid smart 群体净持仓变化，24h）：`docs/research/2026-10-25-h-hlpos-24h-preregistration.md` → `UNIT-AMENDMENT-2026-11-04`。
4. `H-LOWVOL-1W`（加密 20 指数周度风险平衡低波动多空）：`docs/research/2026-11-04-h-lowvol-1w-preregistration.md`。

## 2. 不改动与锁完整性核验（FACT）

五份预注册与修订锁文件全部保持原样、逐字节未动，2026-12-03 运行 `single_evaluation.lock_mismatches` 校验全部通过（`mismatches=[]`）：

- `docs/audits/2026-10-26-h-xrev-4h-preregistration-lock.json`
- `docs/audits/2026-10-26-h-newinfo-family-preregistration-lock.json`
- `docs/audits/2026-10-25-h-hlpos-24h-preregistration-lock.json`
- `docs/audits/2026-11-04-unit-amendment-lock.json`
- `docs/audits/2026-11-04-h-lowvol-1w-preregistration-lock.json`

对应冻结源码、原始预注册文件、先前已撤回记录及各自既有锁定的显著性边界（`H-OICONF-4H` / `H-FUND-4H` 为单侧 `0.025 / 3`，`H-HLPOS-24H` / `H-LOWVOL-1W` 为单侧 `0.025`）均不做修改，也不向任何保留或新设单元重新分配 alpha。

## 3. 撤回事实与盲态核查（FACT）

- `data/research/single_evaluations/runs.ndjson` 自 `2026-11-23T02:40:03Z`（提交 `a3874737` 在 `scripts/research/run_single_evaluations.py` 写入 `RETIRED_WAITING_UNITS` 静默过滤列表）起停止记录这 4 个单元的进度。
- 停跑前最后一次记录的累计期数均未达到各自第 1 次查看点（`look 1`）：
  - `H-OICONF-4H`：`166 / 360`
  - `H-FUND-4H`：`167 / 360`
  - `H-HLPOS-24H`：`16 / 60`
  - `H-LOWVOL-1W`：`14 / 90`
- `data/research/single_evaluations/` 下从未生成这 4 个单元的任何结论文件（`<unit_id>.json`），也从未输出过任何均数、置信区间、Sharpe 或 z 统计量。
- 依据已确立先例（`H-XREV-4H`、`H-OFLOW-1H` 于 2026-11-04 撤回；`H-EXITINFO-1` 于 2026-11-10 撤回）：在到达首次查看之前撤回且未查看过前瞻收益对照统计量，不计入 `docs/registries/confirmatory_tests.json` 的 `entries` 计数（计数仍为 `22`）。

## 4. 与实盘 S1 及计划任务的关系

- 实盘试验组 `S1` 已在 `DG-2`（`CHG-2026-12-004`）中与 `H-LOWVOL-1W` 正式脱钩，规则重命名为 `S1-COUNCIL-LOWVOL-1W`，且移除旧 `crypto_index_20` 阶梯收益预期。
- `scripts/research/run_single_evaluations.py` 移除静默过滤常量 `RETIRED_WAITING_UNITS`，改由规范 `LATER_WITHDRAWALS` 登记这 4 个单元为 `WITHDRAWN`（`UNIT-WITHDRAWAL-2026-12-03`），使每日状态文件 `data/research/single_evaluations/status.json` 如实列出全部 7 个已撤回单元。
- 仅服务于 `H-HLPOS-24H` 的两个本机计划任务 `SigForge-Hyperliquid-Positioning` 与 `SigForge-Hyperliquid-Decision-Backup` 按 `DG-3` 停用（见 `CHG-2026-12-005` 实操结果）；`SigForge-Factor-Panels-V2` 等多用途或保留数据采集不在停用之列。
