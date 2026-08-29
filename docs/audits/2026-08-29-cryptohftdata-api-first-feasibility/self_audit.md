# M2-A.3 Self-Audit

## 证据可追溯性

* SDK 行为：读取 `cryptohftdata==0.7.0` 源码（client.py：缓存/下载/路径生成、
  data_types、candles 的 sequence 语义）——非文档转述。
* Range/缓存：实测 HTTP 206/Accept-Ranges；读 SDK `_file_cache` 实现确认内存 LRU。
* Schema/重放：内存级读取 UNI/AVAX/NEAR/ADA/LINK/SOL 2026-08-28 h12 + BTC
  首个覆盖文件；验证 snapshot 行（NaN update_id）与跨小时 update 链。
* Sizing：内存重放 → 逐事件 BBO parquet 序列化测字节（未落盘）；6 个 symbol
  实测 ratio 0.125–0.201；窗口值为估算（expected/conservative/worst 已给）。

## 稳健性

* 结论（API-first 可行 + BBO-only 6.7–10 GB @3s×6M）对 sizing 估算误差稳健
  （worst 10 GB 仍远小于 19.9 GB）。
* 关键依赖（snapshot 锚点 + update 链）已实测；全量小时完整性列为采集期
  fail-closed 验证。

## 约束核验

* 未向磁盘写入数据（仅内存探测）；未改 production code；未创建 prereg；
  未 Discovery/OOS；未改 Gate/evaluator/evidence semantics/Master Guide/
  BBO contract；未删除迁移数据；Frozen 0 diff；P5 0 touch；USER WIP 原样；
  未 push/PR。
* Verdict 选择：API_FIRST_FEASIBLE_WITH_ADAPTER（技术可行需 adapter）+ 明确
  PROPOSED CONTRACT CHANGE（evidence/rebuild 语义）——未自行选择新语义。
