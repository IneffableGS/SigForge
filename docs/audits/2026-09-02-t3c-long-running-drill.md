# T3-C — Accelerated Long-Running Reliability Drill（Evidence）

> Date: 2026-09-02 · baseline HEAD: `5fff618`（T3-B）→ T3-C commit `7e9b82a`

## 覆盖（accelerated-time / synthetic，无真实等待）

- **Storage bounded**：400 合成日 ×10 rows decision_ledger → archive+trim 后 live 行
  限制在 ~365d 窗口（bounded ≤3660）；market_cache 1000 expired 全清、future 保留。
- **DB/WAL observability**：storage_snapshot row_count 在 trim 前后一致反映。
- **Task liveness**：registry 120 次加速 tick + 3 次异常 → running、exception_count=3、
  last_tick 更新。
- **Silent death 检测（真实缺口修复）**：原 done-callback 仅区分 cancelled/exception；
  loop 意外**正常返回**仍显示 running → 新增 registry `dead` 状态 + api `_observe`
  正常完成即标记 dead（测试锁定：正常 return → dead）。
- **Duplicate side-effect prevention**：submission ledger single-flight claim 两次 →
  第二次 False（无重复）。
- **Failure/recovery / restart / truth/safety**：既有机制覆盖
  （T1/T2/Wave-E startup-recovery、crash drills、ledger_recovery 套件）——
  T3-D 记录 covered，不重复造测试。

## 验证

- 新测试 5 passed；相关回归 46 passed（t3b/storage/wp08b/wp02/risk_halting/
  lifecycle_polling）
- governance 8/8（dead_code 18）；Frozen/P5/live_preflight/config 0 diff；
  `git diff --check` pass；USER WIP 未动
