# UI Batch Improvements — Implementation Record — 2026-10-20

> Plan: `docs/plans/2026-10-20-ui-batch-improvements-plan.md` · Commit: see git log

## Implemented

1. **UniverseScanner page input** — "Page X / Y" where X is an editable number input,
   clamped to 1..totalPages (`UniverseScannerView.tsx`).
2. **Alert-center number input** — SMTP port in SettingsChannelCenter no longer
   self-fills on delete: empty input stays empty while typing, commits clamp to a
   positive integer, blur restores default 587 if left empty.
3. **Adjustable MACD** — new sub-panel under the candlestick: show/hide toggle,
   Fast/Slow/Signal periods editable (12/26/9 defaults), histogram + MACD/Signal
   lines, computed from visible closes via new `calculateMACD()` in `utils/math.ts`.
4. **Adjustable RSI** — period editable 2..50 (default 14); sub-panel path and the
   hover readout both recompute from the selected period (`calculateRSI`).

## Verification (actual runs)

- `tsc --noEmit`: no errors.
- `vite build`: success (chunk-size warning pre-existing).
- Frozen Zone (`layer5_execution`, `binance_env.py`, `core/secrets`, `live_preflight.py`,
  `small_live`, `soak_demo`): zero-diff.
- Not run: backend pytest (frontend-only change), browser E2E click-through.

## Answers (no code change)

**#2 杠杆与波动率百分位挂钩是什么意思？**
`volatilityPercentile` 是把当前波动率与历史分布对比得到的百分位（0-100）。
「严格挂钩」= 决策管线给出的 recommendedLeverage 不是固定值，而是随这个百分位调整：
波动率百分位低（市场平静）→ 杠杆上限上调；百分位高（市场剧烈）→ 杠杆被压低。
前端展示的 5x~6x 只是当前 mock/默认语境下的推荐值，不是平台上限。能否 50x/100x：
本地仓库 `leverageBrackets.ts` 有 Binance 官方分级表（BTC 可到 125x），技术上可以放大，
但 SigForge 的治理边界要求杠杆建议经过 risk/authority 门控——提高上限属于风控参数变更，
需要单独授权，不应由前端直接放开（HUMAN-DECISION）。

**#4 RUN 显示 HOLD，HITL TARGET 却是 BUY/SELL？**
两条链路的数据源不同：Consensus Stance 来自 L1→L4 分析管线的 `councilConsensus`
（compositeScore 映射 LONG/SHORT/NEUTRAL→显示 HOLD）；而 HITL TARGET 来自
`generateTradeIntent(direction, …)`，DecisionCouncil 的调用是
`compositeScore >= 0 ? 'BUY' : 'SELL'`。当分数在 0 附近（NEUTRAL/HOLD）时，
`>= 0` 仍会产生 BUY——这是一个真实的语义不一致（分界点重合）。
正确修法是 HOLD/NEUTRAL 时禁止 formulate intent（fail-closed），这属于决策语义变更，
建议单独任务处理（涉及 C06 decision→intent 契约，不在本次 UI 批次内）。

**#6 Models & Compute Engine 是什么？**
它是模型注册/实验追踪视图（AIModelRegistryView）：展示已注册预测模型
（如 MOD-BASIS-SSM、CHRONOS2 等）、对比基准、P0 基线校验与实验运行记录。
作用是把外部 AI/时序模型纳入 SigForge 的资格化治理：模型输出只能作为 L2 预测候选，
必须经过 ensemble/regime governance 与研究评估，不能直接变成交易指令。
TimesFM / Jev 可以作为候选接入（项目目标本就包含评估 Kronos/TimesFM-3/Jev），
路径是：实现各自的 inference adapter → 注册进模型 registry → 走 train/serve 一致性
与回测评估 → 由 governance 门控。需要后端新增推理端点，属独立任务。

**#7 Unrealized PnL / Tier 6 / Open Positions**
- Unrealized PnL：当前持仓按标记价计算的浮动盈亏（未平仓实现）。
- Tier 6 (14 Pairs)：universe 分层里的第 6 梯队（流动性/评分最低的 14 个交易对），
  来自 `/api/binance/symbols/stats` 的 tierCounts。可以删——它只是展示，不影响功能；
  但它是真实数据，删除属产品取舍（你确认后我再删）。
- Open Positions 更好的位置建议：移到 Trading Cockpit 顶栏与 Unrealized PnL 并列，
  或并入 ExecutionPanel 顶部（HITL 卡上方），避免顶栏拥挤。未实施，等你选定。

## Blocked / Open

- **#3 toast 700ms**：全代码检索不到任何 700ms 定时器（`setTimeout(…, 700)`、CSS
  animation 0.7s 均不存在）。ExecutionPanel 的 syncToast 无自动消失、HITL 倒计时是
  600s。需要你指认具体 toast 文案或截图，才能定位修改点。
