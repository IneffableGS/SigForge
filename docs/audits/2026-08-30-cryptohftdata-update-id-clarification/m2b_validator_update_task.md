# M2-B Validator Update + Re-validation — Task Definition

* Status: **CREATED / NOT EXECUTED / WAITING_FOR_HUMAN_APPROVAL_TO_RUN**
* 目标文件：`src/sigforge/research_data/orderbook_bbo.py`
  （`CRYPTOHFTDATA_ADAPTER_CONTRACT`、`source_native_validation`、
  `replay_to_bbo` 及其 update-id gap/anchor 判定）
* 依据：`official_reply_raw.md` + `official_reply_review.md` +
  `contract_change_approved.md`

## 1. 任务范围（唯一目标）

按已批准 contract change 更新 M2-B validator 语义并重新验证：

1. `CRYPTOHFTDATA_ADAPTER_CONTRACT.update_id_semantics` 从 `"UNRESOLVED"`
   更新为官方确认语义（update 行 Binance 原生；snapshot 行 final_update_id
   为 last_update_id 别名；小时起点 checkpoint 语义）。
2. `replay_to_bbo` 连续性判定改为：event 分组（相邻同 event metadata 行）后
   `current.pu == previous.u`，且 `current.u` 前进；gap 判定按 pu 不匹配；
   检查覆盖小时边界。
3. 锚定判定：接受 `pu == snapshot.last_update_id` 或 bridging
   `U <= X <= u`；移除 `u == prev_final + 1`（X+1）判定。
4. 与 replay-safety 相容：`side=noop` 保留序列推进；retry 精确去重不视为
   异常；covered/stale skip 不视为 gap。
5. 无起始 snapshot 的 hourly object（如 UNI/ADA/LINK）：无前序小时/checkpoint
   时独立重建 fail-closed。
6. `source_native_validation` 保持 L3/L4=False；evidence 上限 L2。

## 2. 验收测试（预期新增/修改）

* 官方 Q5 锚定示例（AVAX X=11412769769975 / U=11412769774325 /
  u=11412769774742 / pu=X；NEAR 同理）：pu==X 锚定必须通过，X+1 必须不适用。
* 跨小时链：h11 final u == h12 first pu 通过；pu 不匹配 → fail-closed。
* noop 行序列推进；retry 精确去重容忍；covered/stale skip 容忍。
* 无锚 hourly object（无前序/checkpoint）→ fail-closed。
* 既有 orderbook_bbo 相关测试全量回归；`problems=[]` 语义不变。

## 3. 执行纪律

* 仅修改 `orderbook_bbo.py` 及其测试；不触碰 canonical BBO、M2-J、Master
  Guide、Gate/evaluator、Frozen Zone、P5、USER WIP。
* TDD；独立 commit；跑 targeted + 相关全仓库回归；Frozen diff 检查；
  evidence checkpoint。
* 不 acquisition、不 canonical build、不 prereg/Discovery/OOS、不 live、
  不 push/PR。
* **执行前必须获得人工批准（当前未批准）。**
