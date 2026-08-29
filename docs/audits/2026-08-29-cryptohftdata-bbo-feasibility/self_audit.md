# CryptoHFTData BBO/L2 Feasibility — Self-Audit

## 数据来源与可追溯性

* SDK 元数据：`CryptoHFTDataSource.list_symbols(exchange, data_type="orderbook")`
  （no-key，实测 856/1996 symbols，7+1 全部存在）。
* 覆盖边界：headers-only GET（Content-Length）逐日探测
  （2025-06-27 404 / 06-28 存在 → start=06-28；2026-08-29 存在 → latest）。
* Schema：4 个对象内存级读取（UNI/ETH 2026-08-28 h12、BTC 2025-06-28 h12、
  UNI h11/h12 链检查）；未落盘。
* 尺寸：2026-08-28 四小时采样 × 8 symbol + BTC 全天 24 小时实测（562.1 MB）
  校准系数 1.18；6M/12M 用 0.85×/0.75× 增长调整 —— **估算已明确标注**。
* D: 空间：`Get-PSDrive D` 实测 24.91 GB。

## 结论稳健性

* 全 7-symbol 不可行（任何窗口 123-367 GB vs 19.9）——对估算误差高度稳健。
* L2→BBO 确定性结论依赖“snapshot 存在 + 小时链连续”，二者均已实测验证；
  全量小时级完整性列为采集期 fail-closed 验证项。
* SDK 文档（“snapshots”）与实测（update 流）不一致已明确记录，不按文档假设。

## 约束核验

* 未大规模下载（~90 个 headers-only + 4 个内存对象，未写入磁盘）；
* 未创建 prereg / 未 Discovery/OOS / 未改 Gate/evaluator/evidence semantics /
  未改 Master Guide / 未改 BBO contract / 未删除迁移数据 / 未 push/PR；
* Frozen Zone 0 diff；P5 0 touch；USER WIP 原样。
