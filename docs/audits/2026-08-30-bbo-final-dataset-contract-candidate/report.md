# M2-J — Final Dataset Contract Candidate（PROPOSED，未批准）

* 日期：2026-08-30（UTC）
* 状态：**PROPOSED**；不构成任何 acquisition 授权。
* 汇总 M2-D（contract audit）、M2-E（source-neutral adapter）、M2-F（evidence
  L0–L5）、M2-G（forward validation）、M2-H（sizing）、M2-I（universe）。

## 1. Candidate Dataset Contract

* **Source**：CryptoHFTData orderbook API（binance_futures，hourly parquet）；
  source version 0.7.0；**update-id semantics = UNRESOLVED（GATE）**。
* **Symbols（candidate）**：{SOLUSDT, ADAUSDT, LINKUSDT, NEARUSDT, UNIUSDT}（5）
  ——recommended（M2-I）；backup {AVAX, NEAR, UNI}；expanded 7。
* **Window（candidate）**：Latest-6M（备选 12M）；UTC；终点=最新完整闭合小时
  （锚 2026-08-29T00:00Z）。
* **Frequency**：event → **5s BBO canonical** → 4h research bar。
* **Canonical schema**：bucket_start_ms int64；best_bid/best_bid_qty/best_ask/
  best_ask_qty decimal128(30,12)；mid_price/spread_bps/microprice/imbalance float64。
* **Aggregation semantics**：5s bucket `[t,t+5s)` as-of 最后事件；空桶 carry；
  首个事件前无 book → fail-closed；整点 snapshot 锚点；`event_time<hour_start`
  尾部跳过；UTC。
* **Missing-data semantics**：缺 hour / 缺 snapshot / hash 变化 / 校验失败 →
  FAIL-CLOSED；不 partial publication。
* **Source integrity requirements**：source-object sha256 捕获于取数时；
  /v1/status 仅为 exchange-hour 弱信号；**L3/L4 未证明**。
* **Evidence model**：Model 2（source-object hash + BBO canonical manifest/
  fingerprint）；当前证据上限 **L2**。
* **Fingerprint model**：canonical manifest sha256；deterministic rerun 需
  相同 source manifest + 相同 transformation contract。
* **Reproducibility model**：offline rebuild 需保留 source 对象（网络重取）；
  或 store-only 指纹（新语义，PROPOSED）。
* **OOS requirements**：primary h12 OOS ≥50（6M=68 legs 可达；3M=30 不可达）。

## 2. Architecture（候选）

```text
API → bounded hourly fetch → streaming decode → L2 replay → BBO extraction
    → compact canonical → manifest → source-object hash → canonical fingerprint
```

* 禁止 full-window `get_orderbook()`；禁止 raw L2 长期保留（除非人工批准）。

## 3. GATE（关键）

本 candidate 的 **completeness 前置条件未满足**：M2-B `SEMANTICS_UNRESOLVED`
（update-id 语义），官方澄清已提交（M2-C）待回复。在官方确认（或人工批准
PROPOSED CONTRACT CHANGE 验证语义）之前：

```text
NO ACQUISITION / NO CANONICAL / NO PREREG / NO DISCOVERY / NO OOS
```

## 4. 需要人工决策

1. 批准 candidate contract（含 completeness 处理：等官方回复 / 批准新验证语义）；
2. 批准 acquisition（API key 配置或接受 free-tier 运行时间 ~44–73h @6M×5s）；
3. 批准 window/symbols/frequency 固定。

## 5. Git / Frozen / WIP / 合规

* HEAD：`f66f46f…`（本阶段独立 commit）
* Frozen 0 diff；P5 0 touch；USER WIP 原样；acquisition/canonical/prereg/
  Discovery/OOS：NO；push/PR：NO。
