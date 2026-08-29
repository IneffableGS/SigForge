# M2-G — Forward Validation Design（设计，不执行）

* 日期：2026-08-30（UTC）
* 模式：设计文档；不采集 live 数据；不执行任何验证。

## 1. 目标

验证 CryptoHFTData orderbook → replay → BBO 重建与 **Binance live BBO
（WS bookTicker）** 的一致性，仅用于 **forward 窗口**。

## 2. 架构

```text
Binance WS bookTicker (live best bid/ask/qty)
        ↓
  forward capture (event_time, best_bid, best_ask, bid_qty, ask_qty)
        ↓
CryptoHFTData orderbook hourly object (same clock hour, after close)
        ↓  replay → BBO (per-event)
        ↓  5s canonical BBO
Alignment (timestamp matching / as-of)
        ↓
Comparison (exact / latency-adjusted / tolerance / distribution)
        ↓
Success/Failure Gate
```

## 3. 比较维度

* best bid、best ask、bid qty、ask qty、mid、spread、timestamp、update frequency。

## 4. 匹配模式

| 模式 | 定义 |
|---|---|
| Exact match | 同一 event_time 的 BBO 逐字段完全相等（bid/ask/qty） |
| Latency-adjusted match | 以本地 capture 时间为基准，允许对方时间差 ≤ τ 后 as-of 对齐 |
| Tolerance match | 字段差 ≤ 阈值（如 bid/ask 价格 0 档、qty 相对误差 ≤ ε） |
| Distribution comparison | 分位数/频率分布（如 spread 分布、更新频次）K-S/比率对照 |

## 5. 成功 / 失败 Gate

* PASS：同一 forward 窗口内 exact/latency-adjusted 对齐率 ≥ 阈值，tolerance
  匹配 100%，无结构性偏差；
* FAIL：对齐率低于阈值、出现 crossed/缺漏、字段系统性偏差 → FAIL-CLOSED；
* 阈值与窗口长度须在**执行前**冻结（写入 contract），不得事后调整。

## 6. 边界（关键）

> **forward validation 只能证明 forward 窗口内的一致性；不能证明历史完整性
> （L4/L5 historical）。** 不得用 forward validation 替代历史 completeness proof。

* 若 forward 窗口通过：仍不能把 CryptoHFTData 的历史 completeness 标为
  PROVEN；M2-B 语义问题仍须官方回复或人工批准。
* 执行前置条件：live WS 授权、采集审批、时间同步/时区（UTC）、对象发布延迟
  （hourly object 在 hour 结束后才可用）。

## 7. Git / Frozen / WIP / 合规

* HEAD：`9f5b5f6…`（本阶段独立 commit）
* 未执行任何 live 采集/验证；Frozen 0 diff；P5 0 touch；USER WIP 原样；
  push/PR：NO。
