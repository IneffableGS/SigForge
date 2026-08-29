# M2 Canonical Build Engineering Self-Audit

* 所有新增测试为 offline synthetic fixtures（无网络、无真实数据）。
* 按天 resume 修正源于 zero-raw 重建正确性（逐小时 skip 会导致 canonical
  无法重建）——是工程正确性修正，非契约放宽。
* update-id gap 校验保持严格（未改宽松逻辑）。
* 只读约束：Frozen 0 diff；P5 0 touch；USER WIP 原样；无 acquisition/canonical
  (real)/prereg/Discovery/OOS；无 push/PR。
