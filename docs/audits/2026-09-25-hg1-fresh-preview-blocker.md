# HG-1 FRESH REALTIME PREVIEW — BLOCKER RECORD (2026-09-25)

> **Type:** Read-only preview attempt (no order endpoint called, no state changed)
> **Date (UTC):** 2026-09-25（window 已 OPEN：now ≥ 2026-09-25T14:50:29Z）
> **HEAD:** `2e0bae4f137ac7dd5e846f7772abbe05134ccf66` · branch `master`（本轮未改任何文件）

## 1. 预览尝试与结果

```text
FACT declaration 校验通过（r3 40a56014… · direction LONG · dataset 6387afe9… · mapping 1399e22d… ·
     authorization HG-1-SOLUSDT-1 · window OPEN）
FACT 随后调用 canonical order client 的 fetch_venue_filter("SOLUSDT") 失败：pydantic ValidationError:
     VenueFilter.symbol → UNSUPPORTED_FUTURES_SYMBOL (input 'SOLUSDT')
⇒ 预览无法生成（fail-closed，未继续；未调用任何 order endpoint、未下单）
```

## 2. 阻断根因（canonical 契约硬编码符号集）

```text
FACT src/sigforge/contracts/futures_measurement.py
   · L30-31   VENUE_MINIMUM_NOTIONAL = {"BTCUSDT": 50, "ETHUSDT": 20}
   · L78-84   VenueFilter._symbol：symbol not in {"BTCUSDT","ETHUSDT"} → UNSUPPORTED_FUTURES_SYMBOL
   · L108/117 授权/scope 契约默认 symbols = ("BTCUSDT","ETHUSDT")，并要求 subset ⊆ 该集合
⇒ 当前 canonical 契约不支持 SOLUSDT；HG-1 已批准 scope（symbol = SOLUSDT）与之冲突。
FACT 历史真实测量使用 ETHUSDT（在该集合内）⇒ 旧路径从未暴露此约束。
FACT 本轮 mock 矩阵使用 fake venue-filter 对象，未触发该真实契约校验 ⇒ 只有真实 preview 才暴露此缺口
     （这正是本轮要求"真实实时 preview"的价值）
```

## 3. 未执行 / 不可变式

```text
FACT 未调用任何 order endpoint（仅公共 GET /fapi/v1/*）· 未下单 · 未开启 live_confirmation
FACT 未修改：contracts/futures_measurement.py · Frozen Zone · REAL_TRADING_ELIGIBLE(FALSE) ·
     production registry([]) · declarations r1/r2/r3 · registry · 历史工件
FACT 未删除/覆盖任何文件；scripts/bm_edge_futures_declaration_execute.py 的 --execute 仍显式 raise
STATE C — BLOCKED（CANONICAL SYMBOL CONTRACT DOES NOT SUPPORT SOLUSDT）
```

## 4. 需要 Human Decision（三选一；agent 不自行选择）

```text
(A) 授权对 futures_measurement 契约做最小 additive 扩展，把 SOLUSDT 纳入支持集合
    （需同时给出 SOLUSDT 的 policy minimum notional；venue 实测 MIN_NOTIONAL = 5 USDT，
     而现有 BTC=50 / ETH=20 看起来是 policy 值 ⇒ 属决策而非测量）
(B) 维持契约不变，改用已支持 symbol（BTCUSDT / ETHUSDT）执行本次 measurement
    ⇒ 与已批准的 SOLUSDT scope 冲突，需你修订 scope 并生成新 declaration（r4）
(C) 保持 BLOCKED，不执行 SOLUSDT measurement
附：无论选哪项，历史链（186f2cde… / sample1）与 r1/r2/r3 保持不动；若选 (A)/(B)，我会先生成新的
    superseding declaration，再回到 fresh preview → STOP → 等新的 APPROVE 才可能下单。
```
