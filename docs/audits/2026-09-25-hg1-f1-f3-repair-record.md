# HG-1 F1–F3 REPAIR RECORD（venue projection + regression coverage + protective flatten）

> **Date (UTC):** 2026-09-25T15:25Z · **HEAD:** `2e0bae4f137ac7dd5e846f7772abbe05134ccf66`（未变）
> **Human Decision:** `F1 = 修复 venue userTrades → internal TradeFill projection` ·
> `F2 = 真实 venue row schema regression tests` · `F3 = entry fill 后任何后续失败的 immediate protective flatten`
> **F4 = NOT AUTHORIZED**（无新 attempt、无 r4、无重新下单）

本文件是对 **Incident #1**（`docs/audits/2026-09-25-hg1-attempt1-incident-record.md`）的代码修复记录。
Incident #1 的 venue truth 未被改写：ATTEMPT #1 仍然是 ABORTED，EconomicSample 仍未产出。

## 1. F1 — venue 行 → canonical TradeFill 投影

```text
FACT 根因：run_measurement 把真实 /fapi/v1/userTrades 行直接交给
     futures_provenance.trade_fill_from_execution_row()
     而该函数的契约是内部 execution_fills 行
     （fill_id/venue_trade_id · filled_at · venue_filled_at · amount · price · fee_usdt · fee_source）
     ⇒ 缺 filled_at/amount/fee_usdt ⇒ EXECUTION_FILL_ROW_MALFORMED

FIX src/sigforge/application/futures_provenance.py（非 Frozen Zone）新增：
     VENUE_USER_TRADE_FIELDS      = 真实 venue 行的显式字段契约
     validate_venue_row_schema()  = schema-only 投影校验（无需本地接收时间）
     trade_fill_from_venue_row()  = 真实 venue 行 → canonical TradeFill

映射（不新造第二套 schema）：
     fill_id           = id
     order_id          = orderId
     symbol            = symbol          side = side · position_side = positionSide
     quantity          = qty             price = price
     venue_timestamp   = time（毫秒 → canonical UTC ISO-8601）
     local_timestamp   = 实际收到该行的本地接收时间（显式传入，不许伪造/后补）
     commission_amount = commission      commission_asset = commissionAsset
     fee_source        = venue execution truth（真实成交行本身）

FACT reconcile_fill / reconcile_fee 语义未改动；fee 规则保持 fail-closed：
     缺 commission / commissionAsset            ⇒ FEE_PROVENANCE_MISSING（绝不当 0）
     commissionAsset != USDT                    ⇒ FEE_ASSET_CONVERSION_MISSING（绝不换算）
     side ∉ {BUY,SELL} / positionSide ∉ {LONG,SHORT} / 缺 qty|price|id|orderId ⇒ ROW_MALFORMED
     time 缺失 / 非整数 / <= 0                  ⇒ EXECUTION_FILL_VENUE_TIMESTAMP_MISSING
```

## 2. F2 — 真实 venue schema 回归覆盖（含“入场前发现 mismatch”）

```text
FACT 新增 tests/test_hg1_venue_projection_and_flatten.py（21 passed）
     输入使用 Incident #1 记录的真实两行（含 realizedPnl 等真实字段形态）
     Test A 真实行 → canonical fill（venue 毫秒时钟 → 15:11:45.890000Z / 15:12:18.661000Z）
     Test B/C/D 缺 qty / price / id(+orderId) ⇒ FAIL CLOSED
     Test E 缺 / 畸形 time ⇒ FAIL CLOSED
     Test F 缺 commission / commissionAsset ⇒ FAIL CLOSED；BNB 计费 ⇒ FAIL CLOSED
     Test G 真实行 → projection → reconcile_fill → reconcile_fee 全通过（两腿）
     PIN 旧解析器 trade_fill_from_execution_row() 读真实 venue 行必须失败（根因回归钉）

FACT 入场前校验（pre-order probe）：run_measurement 在下单前读取该 symbol 的最近
     venue 成交行并做 validate_venue_row_schema()；不符 ⇒
     VENUE_ROW_SCHEMA_MISMATCH:<reason>，且一单未发（测试断言 payloads == []）
     probe 结果写入 LiveMeasurementResult.projection_probe
        VERIFIED / SCHEMA_UNVERIFIED_NO_HISTORY / PROBE_UNAVAILABLE

LIMIT（诚实声明）probe 只能证明“venue 行 schema 与投影一致”；账户无历史成交行时
     probe 只能是 advisory（SCHEMA_UNVERIFIED_NO_HISTORY），真实行只在成交后出现。
     因此 F2 的硬覆盖是“真实记录行 + 投影契约测试”，probe 是额外的入场前防线。
```

## 3. F3 — entry fill 后失败原子性

```text
FACT run_measurement 形成结构不变量：
     ENTRY 已提交/已成交 → 任何后续 application-level failure → IMMEDIATE PROTECTIVE FLATTEN
     覆盖：fill projection · reconcile_fill · reconcile_fee · arrival-BBO 绑定（ENTRY/EXIT）·
           funding provenance · position-read · lifecycle · sequence 构造
     连“order 已下但未观察到成交行”（ENTRY/EXIT_FILL_AMBIGUOUS）也进入该路径——
     未观察到行 != 无敞口，由 venue position 决定是否平仓。

FACT 平仓使用同一个 canonical order client seam：runtime.submit_entry(...) →
     client.submit_entry → submit_market_hedge_order（HEDGE MARKET；无第二套 client、
     无脚本直连 HTTP、不绕过既有 runtime 的授权门）。
     close side 不硬编码：hedge_close_side(position_side)（LONG→SELL / SHORT→BUY），
     与 build_normal_exit 共用同一映射（single source of truth）。

FACT 数量与是否平仓由 venue truth 决定：position_reader.fetch_position(symbol, side)
     仓位已为 0（本次事故形态：exit 腿已成交）⇒ 记 CONFIRMED 且不发平仓单
     仓位非 0 ⇒ 平 |positionAmt|；平仓后再读一次确认 0 才算 CONFIRMED

FACT 单次保证（无第二套状态机）：NONE → SUBMITTED → CONFIRMED | UNRESOLVED 守卫，
     一个 measurement 内绝不会发出第二张平仓单。

FACT 平仓自身失败（读仓失败 / 平仓单失败 / 平后仍非 0 / position side 冲突 / 无 reader）：
     ⇒ UNRESOLVED_EXPOSURE 异常（fail closed，绝不继续生成 EconomicSample）
     报告字段：reason · entry_order_id · entry_trade_id · position_side · close_side ·
               close_client_order_id · close_order_id · close_fill_rows · quantity ·
               last_known_position_amt · flat_confirmed · flatten_failure

FACT 成功后仍不产出样本：抛 POST_ENTRY_FAILURE_FLATTENED:<原因>:<报告>
     ⇒ 无 EconomicSample / ResearchRun / ResearchResult / ResearchEvidence
```

## 4. Verification（本轮实际执行）

```text
PASS tests/test_hg1_venue_projection_and_flatten.py     21 passed（F1/F2/F3 + 真实 runtime 端到端回放）
PASS tests/test_hg1_live_branch_mock_matrix.py          19 passed（mock 行已换成真实 venue schema）
PASS tests/test_futures_measurement_provenance.py       72 passed（含 runtime/契约同批）
PASS tests/test_futures_declaration_runner.py           50 passed（含 dataset / gate1 工件）
PASS tests/test_futures_measurement_order_client.py      5 passed（probe 为只读 symbol 查询）
PASS 目标集合（11 文件）                                189 passed
PASS 关联集合（12 文件 hg12/hg13/bbo/funding/cost 等）   277 passed
PASS tests/governance（architecture_boundary + frozen_zone_integrity 等）133 passed
PASS python -m sigforge.governance check --check frozen_zone_integrity --check architecture_boundary
       verdict=PASS · frozen_zone_integrity violations=0（findings 全部是 __pycache__ ignored 工件）
PASS git diff --check（无输出）
ZERO-DIFF Frozen Zone：layer5_execution / core/config/binance_env.py / core/secrets /
       application/live_preflight.py / config/small_live / config/soak_demo 无 status、无 diff
FULL SUITE = INCONCLUSIVE（本轮按 Human 指令只跑直接相关验证）
KNOWN PRE-EXISTING FAILURE（与本轮修复无关）：
       tests/test_futures_preflight.py::test_offline_preflight_is_fail_closed_everywhere
       失败断言是本地 BBO store（data/orderbook_timeseries.db）coverage 为 OBSERVED 而非
       INSUFFICIENT；本轮未触碰该数据与 preflight 代码路径。
```

## 5. 本轮未做 / 仍禁止

```text
NO ORDER ENDPOINT CALLED AFTER FIX（本轮仅离线 mock 与只读测试，无任何真实下单）
ATTEMPT #1 = ABORTED · POSITION = FLAT · ECONOMIC SAMPLE = NOT PRODUCED
R4 = NOT CREATED · NEW ATTEMPT = NOT AUTHORIZED · attempt_cap 仍为已消耗的 1/1
未修改：Frozen Zone · REAL_TRADING_ELIGIBLE（FALSE）· production registry ·
        HG-1 r1/r2/r3 声明 · mapping registry · 历史 sample/identity · Incident #1 记录
未 commit · 未 push
STATE — F1/F2/F3 PASS → STOP — HUMAN GATE
```
