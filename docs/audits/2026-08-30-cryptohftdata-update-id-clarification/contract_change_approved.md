# M2-B Contract Change — Approved (2026-08-30)

* Status: **CONTRACT_CHANGE_APPROVED（仅记录，validator 未修改）**
* M2-B: **BLOCKED（维持）**
* M2-J: **PROPOSED_NOT_APPROVED（维持）**
* 依据：官方回复 `official_reply_raw.md` + 逐题审查 `official_reply_review.md`
  （verdict `SEMANTICS_PARTIALLY_RESOLVED` / `COMPLETENESS_NOT_PROVEN`）。

## 1. 批准范围（用户 2026-08-30 指令）

1. **Event continuity**：event 分组（相邻行同 event metadata 合并）后
   `current.pu == previous.u` 为连续性规则，且 `current.u` 必须前进；检查
   必须覆盖小时边界。
2. **Snapshot anchoring**：接受 `pu == snapshot.last_update_id` 或 bridging
   `U <= X <= u`；不得使用 X+1 规则。
3. **Replay-safety 相容**：validator 必须与官方确认的 noop（`side=noop`
   保留序列推进）、retry 精确去重、covered/stale skip 语义相容。
4. **Evidence 上限 L2**：明确区分 accepted-sequence continuity 与 source
   completeness；L3/L4/L5 不得升级。
5. **无起始快照处理**：UNI/ADA/LINK 等无起始 snapshot 的 hourly object，
   独立 book reconstruction 必须要求前序小时/checkpoint，否则 fail-closed。
6. **独立任务**：M2-B validator 更新 + re-validation 仅以新建独立任务执行
   （`m2b_validator_update_task.md`），**本任务不直接修改 validator**。

## 2. 未批准 / 未改变

* M2-J（CryptoHFTData / binance_futures / {SOL, ADA, LINK, NEAR, UNI} /
  Latest-6M / 5s BBO / Model 2）：**PROPOSED_NOT_APPROVED**，不写入正式
  Master Guide。
* live / acquisition / canonical build / prereg / Discovery / OOS：
  **全部不变（NO）**。
* 不修改 Master Guide、Current Technical Direction、Gate/evaluator、
  Frozen Zone、P5、USER WIP。

## 3. 仍未 PROVEN 的 completeness claims

| Claim | 状态 |
| --- | --- |
| L3 event completeness（发布事件全量接收/落盘） | **NOT_PROVEN**（官方明确无 raw-frame 保证；anchor 前缓冲、retry 去重存在） |
| L4 source completeness（per-symbol/hour 完整性证书） | **NOT_PROVEN**（官方无公开证书；/v1/status 仅 availability 计数） |
| L5 independent validation | **NOT_PROVEN**（尚未执行独立交叉验证） |
| `event_time 单调 + bid<ask + qty>=0` 升级为完整性证据 | **禁止**（仅 L2） |

## 4. 下一人工 Gate

`CONTRACT_CHANGE_APPROVED → WAITING_FOR_HUMAN_APPROVAL_TO_RUN_VALIDATOR_UPDATE`

执行 `m2b_validator_update_task.md` 需另行人工批准。
