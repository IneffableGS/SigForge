# M2 REMAINING ENGINEERING CHECKPOINT

* 日期：2026-08-30（UTC）
* HEAD（阶段起始）：`85fd048…`；本 checkpoint 为独立 commit。

## 状态汇总

| 阶段 | 状态 |
|---|---|
| M2-B（semantics） | **BLOCKED**（`SEMANTICS_UNRESOLVED`；update-id 语义未决） |
| M2-C（官方澄清） | **DONE（已提交）**：`POST api.cryptohftdata.com/support` HTTP 200，
  联系邮箱 `ineffable_gs@qq.com`；**WAITING_FOR_OFFICIAL_REPLY**（24h 内） |
| M2-D（contract reassessment） | DONE（只读；OOS 表：h12≥50 仅 ≥6M） |
| M2-E（source-neutral adapter contract） | DONE（`update-id_semantics=UNRESOLVED`；
  两层验证；17/17 tests） |
| M2-F（evidence L0–L5） | DONE（当前上限 **L2**；L3/L4 未证明） |
| M2-G（forward validation design） | DONE（设计；未执行；forward≠历史完整性） |
| M2-H（window/frequency sizing） | DONE（48-cell；canonical 0.15–3GB；free-tier
  runtime 22–204h 为约束；Pareto ≥6M×3–5sym×5s） |
| M2-I（universe optimization） | DONE（min-sufficient/recommended/expanded/backup；
  recommended {SOL,ADA,LINK,NEAR,UNI}） |
| M2-J（final contract candidate） | DONE（**PROPOSED_NOT_APPROVED**；completeness
  GATE 打开） |
| Canonical build engineering | DONE（26/26 失败路径测试；按天 resume 修正；
  update-id gap 保持严格） |
| M2-K Acquisition → M2-R | **NOT STARTED**（需批准） |

## 需要你批准的唯一事项

**M2-J Final Dataset Contract Candidate（PROPOSED）**，即：

* Source：CryptoHFTData orderbook API（binance_futures，0.7.0）
* Symbols：{SOL, ADA, LINK, NEAR, UNI}（backup {AVAX, NEAR, UNI}）
* Window：Latest-6M（备选 12M），UTC，终点=最新闭合小时（锚 2026-08-29T00:00Z）
* Frequency：event → 5s BBO canonical → 4h bar
* Evidence：Model 2；当前上限 **L2**
* **前置 GATE**：completeness 未证明（M2-B UNRESOLVED）→ 需选择：
  （a）等待官方回复后按官方语义确认；或
  （b）人工批准 PROPOSED CONTRACT CHANGE（新的完整性验证语义）。

## 批准后 Codex 将执行

1. 按批准的 contract 进入 **M2-K Acquisition**（hourly object → hash → decode →
   source-native validation → L2 replay → BBO → canonical → manifest → fingerprint；
   逐小时 release；缺 hour/hash 变化/校验失败 → FAIL-CLOSED）；
2. **Dataset Integrity Gate**（coverage/hour/symbol/单调性/BBO 不变量/5s 确定性/
   manifest/fingerprint）→ `DATASET_READY`；
3. 之后才进入 prereg → Discovery → candidate freeze → OOS（每步独立批准）。

## 明确未执行

* NO acquisition；NO canonical dataset（真实数据）；NO prereg；NO Discovery；
  NO OOS；NO forward validation 执行；NO contract 修改（全部仅 PROPOSED）；
  NO P5 触碰；NO Frozen Zone 修改；NO USER WIP 修改；NO push/PR；
  NO 放宽 update-id gap / fail-closed 条件。

## Commit 链（本大单元）

`feff6fc`（M2-D）→ `23daa1e`（M2-E）→ `9f5b5f6`（M2-F）→ `d27bd86`（M2-G）→
`841f341`（M2-H）→ `f66f46f`（M2-I）→ `f6cf291`（M2-J）→ `8935f8c`（canonical
build engineering）→ 本 checkpoint。
