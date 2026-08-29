# M2 — Canonical Build 工程完善（contract 未批准前，仅离线）

* 日期：2026-08-30（UTC）
* 模式：实现 + 离线测试（synthetic fixtures）；**不使用真实窗口 acquisition**。
* 修正：zero-raw 下逐小时 resume 无法重建 canonical → **改为按天 resume**
  （canonical 文件存在才跳过；崩溃后整日重取 24 小时）；新增
  `event_time` disorder fail-closed 检测（排序不再掩盖乱序）。

## 失败路径测试覆盖（26/26 PASS）

| 路径 | 测试 |
|---|---|
| missing hour | `test_build_day_missing_hour_fails`（MissingHourError） |
| missing snapshot | `test_replay_requires_snapshot_anchor` |
| duplicate event | `test_replay_duplicate_update_id_fails` |
| out-of-order event | `test_replay_update_id_gap_fails` |
| crossed book | `test_replay_crossed_book_fails` |
| invalid qty | `test_replay_invalid_quantity_fails` |
| invalid price | `test_replay_invalid_price_fails` |
| zero-qty deletion | `test_replay_deletion_moves_best`（+ 未知 level 删除 fail） |
| timestamp disorder | `test_replay_timestamp_disorder_fails` |
| source hash change | `test_build_day_source_hash_change_fails` |
| API failure / 404 | `test_fetch_hour_raw_api_failure_and_404` |
| partial object | `test_decode_partial_object_fails` |
| resume（按天） | `test_cmd_build_resume_skips_completed_day` |
| crash recovery | `test_build_day_crash_recovery_resumes_partial`（24 次重取） |
| fingerprint mismatch | `test_finalize_fingerprint_mismatch_fails` |

* update-id gap 测试保持严格（未放宽逻辑）。

## Git / Frozen / WIP / 合规

* HEAD：`f6cf291…`（本阶段独立 commit）
* Frozen 0 diff；P5 0 touch；USER WIP 原样；acquisition/canonical（真实数据）/
  prereg/Discovery/OOS：NO；push/PR：NO。
