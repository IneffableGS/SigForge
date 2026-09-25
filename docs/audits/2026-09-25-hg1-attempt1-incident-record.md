# HG-1 ATTEMPT #1 — INCIDENT RECORD（真实执行 + 保护性平仓）

> **Date (UTC):** 2026-09-25T15:14Z · **HEAD:** `2e0bae4f137ac7dd5e846f7772abbe05134ccf66`（未变）
> **Authorization:** `APPROVE REAL SOLUSDT FUTURES MEASUREMENT ORDER`（本轮 Human 授权，对应 fresh preview 2026-09-25T15:07Z）
> **Declaration:** `hg1-solusdt-roundtrip-3.json` · fp `40a56014…04705` · direction LONG · window OPEN

## 1. 执行前只读预检（全部通过）

```text
FACT credentials resolved ✔ · futures_permission True · can_trade True
FACT position_mode = HEDGE ✔（与声明一致）· leverage = 20 ✔ · margin_mode = CROSS ✔
FACT wallet_usdt = 119.99564157（所需 margin ≈ 2.5 USDT + 手续费）
FACT venue filter SOLUSDT：min_notional 5 · min_qty 0.01 · qty_step 0.01 · status TRADING
FACT fresh preview：reference 120.3400 → quantity 0.41 SOL → estimated_notional 49.3394 USDT（cap 50）
```

## 2. 真实执行结果（venue truth，未改写）

```text
ENTRY  order 244405184774 · trade 3552680183 · BUY / LONG · 0.41 SOL @ 120.5000
       fee 0.02470250 USDT · realizedPnl 0 · time 1790349105890（≈2026-09-25T15:11:45.890Z）
       ⇒ 状态：已成交（持仓 LONG 0.41）
FAILURE  runner 在 entry fill 投影步骤抛出 FuturesProvenanceError: EXECUTION_FILL_ROW_MALFORMED
       ⇒ exit 腿未被 runner 提交（持仓一度裸露）
FLATTEN（保护性平仓，使用同一 canonical order client；同一授权 round-trip 的 exit 腿）
       order 244405309261 · trade 3552682854 · SELL / LONG · 0.41 SOL @ 120.7300
       fee 0.02474965 USDT · realizedPnl +0.09430000 · time 1790349138661（≈2026-09-25T15:12:18.661Z）
```

## 3. 事后状态（venue truth）

```text
FACT SOLUSDT LONG positionAmt = 0.00 · SHORT positionAmt = 0.00 ⇒ **FLAT**（双边）
FACT account totalUnrealizedProfit = 0.00000000 ⇒ 无未平敞口
FACT wallet 119.99564157 → 120.04048942（Δ = +0.04484785 USDT）
     校验：gross +0.09430000 − fees (0.02470250 + 0.02474965 = 0.04945215) = **+0.04484785** ✔ 与钱包差一致
FACT funding：持仓仅约 33 秒，无 8h 资金费事件；**未做 canonical funding provenance 验证**（measurement 未完成）
      ⇒ funding 状态记为 NOT VERIFIED（不得当作 verified zero）
FACT openOrders 端点不在只读 allowlist 内 ⇒ 未能列出挂单；但 MARKET 单不挂单 + position 0 + uPnL 0
      ⇒ 无残留敞口
```

## 4. 根因（实现缺陷，非契约缺陷）

```text
FACT run_measurement 将 **venue 原始 /fapi/v1/userTrades 行**直接交给
     futures_provenance.trade_fill_from_execution_row()，而该函数期望的是**内部 execution_fills 行 schema**
     （fill_id / venue_trade_id · filled_at · venue_filled_at · amount · price · fee_usdt · fee_source）
     venue 行字段为 id / qty / time / commission / commissionAsset / realizedPnl ⇒ 解析失败（缺 filled_at/amount/fee_usdt）
FACT 历史 runner（scripts/bm_edge_futures_sample1_execute.py）曾用自有 `_fill_from_row()` 做该映射；
     我实现的声明驱动 runner 缺这一步
FACT 我的 mock 矩阵使用 internal-schema 的假行 ⇒ 该不匹配在离线测试中不可见（仅真实执行暴露）
⇒ 缺陷定位：src/sigforge/application/futures_declaration_measurement.py 的 fill 投影（run_measurement/_leg）
```

## 5. 影响与当前状态

```text
FACT attempt_cap = 1 已由本次 entry 消耗 ⇒ **不得重试/补单/第二次 attempt**（HG-1 scope）
FACT 未产出 EconomicSample / CanonicalSequence / ResearchRun / ResearchResult / ResearchEvidence
     ⇒ 下游链条未启动（Qualification 等未触碰）
FACT 未产出 canonical measurement 证据：arrival-BBO 未绑定（失败发生在绑定之前）
FACT 未修改 Frozen Zone（ZERO-DIFF）· REAL_TRADING_ELIGIBLE = FALSE · production registry = [] ·
     live_confirmation 未开启 · 无生产 Authority/Candidate/Certification 动作
STATE C — BLOCKED（ATTEMPT #1 ABORTED MID-FLIGHT；POSITION FLATTENED；MEASUREMENT NOT COMPLETE）
```

## 6. 重试前必须完成（需新的 Human 授权，因 attempt cap 已耗尽）

```text
F1 修复 fill 投影：venue userTrades → （fill_id=id · order_id · symbol · side · position_side ·
   quantity=qty · price · venue_timestamp=time(ms→ISO) · local_timestamp=接收时间 ·
   commission_amount=commission + commission_asset（fee_source 取 venue execution truth））
   或直接构造 TradeFill，并保留 reconcile_fill / reconcile_fee 语义不变
F2 增加“真实 venue 行 schema”回归测试（至少覆盖缺字段时必须 fail-closed，而不是在入场后才失败）
F3 失败原子性：entry 成交后任何投影/绑定失败都必须**立即自动平仓**（本次由人工/本轮补救完成；
   应固化为 runner 行为，避免裸持仓）
F4 由于 attempt_cap=1 已消耗：需要 Human 授权新的 attempt（新 declaration/新窗口，例如 r4），
   本轮不生成 r4、不重试
```
