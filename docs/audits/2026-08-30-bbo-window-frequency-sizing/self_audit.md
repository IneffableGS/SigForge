# M2-H Self-Audit

* bytes/row 为离线实测（合成 canonical frame → parquet zstd），非估算。
* runtime 使用实测 free-tier 区间（11–42s）取 12s 保守中值，已标注为估算。
* 未修改估算模型以得到“漂亮数字”；3M h12=30 如实报告（gate50=false）。
* 只读：Frozen 0 diff；P5 0 touch；USER WIP 原样；无 acquisition/canonical/
  prereg/Discovery/OOS；无 push/PR。
