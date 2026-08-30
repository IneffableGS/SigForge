# M2-C Official Reply Review — 2026-08-30

* Raw reply: `official_reply_raw.md`（verbatim，未改写）
* Verdict: **`SEMANTICS_PARTIALLY_RESOLVED`**
* Completeness: **`COMPLETENESS_NOT_PROVEN`**（L3/L4 未达）
* M2-B: **BLOCKED（维持）**
* M2-J: **PROPOSED_NOT_APPROVED（维持）**
* 本轮动作：evidence 记录 + 只读 contract analysis；**未修改任何契约/代码/验证器**。

## 1. Q1–Q8 逐题分类

| # | 问题 | 官方回答要点 | 分类 |
| --- | --- | --- | --- |
| Q1 | 字段官方定义 | U/u/pu 原生映射；last_update_id=snapshot lastUpdateId；snapshot 行 final_update_id 为 last_update_id 的 schema 别名；小时起点局部 checkpoint 的 last_update_id=前一小时末接受的 u | **RESOLVED** |
| Q2 | span≫rows 原因 | ID 不按行分配；1 event → b 行 + a 行，同 event 重复同一 U/u/pu；大跨度为 Binance 原生 broad/shared ID domain；Binance 发布绝对最终数量；跨度≠行数 | **RESOLVED** |
| Q3 | event-to-event 关系 | U==pu+1 不是规则；正确链为 current.pu == previous.u（分组后），current.u 应前进；pu 不匹配才是 gap；跨小时文件同规则；已核 10 文件 pu 链全部有效，h11 final u == h12 first pu | **RESOLVED** |
| Q4 | 是否完整 raw stream | 是 normalized, sequence-validated replay dataset，**非 byte-for-byte raw archive**；订阅 depth@0ms；不合并事件；存在 replay-safety 变换（anchor 前缓冲、snapshot 覆盖后不再发、跳过 stale、断链/crossed→recovery、noop 行保留序列、retry 精确去重）；无法给出无条件 raw-frame 保证；保证的是 accepted sequence 的 replay correctness | **PARTIALLY_RESOLVED**（语义明确，但“完整捕获”被官方明确否定为无条件保证） |
| Q5 | snapshot→update 锚定 | snapshot.last_update_id 是锚点；接受 pu==X 或 bridging U<=X<=u；X+1 规则不应施加；AVAX/NEAR 首 update 均 pu==X 锚定；UNI/ADA/LINK 无起始 book state | **RESOLVED** |
| Q6 | 官方完整性机制 | 无公开 per-symbol/hour completeness certificate/manifest；/v1/status 仅对象计数 vs min_objects，不验证 pu/快照/replay/crossed/rows/level；最强公开检查=序列链（含小时边界）；内部质量审计为 post-publication，非硬发布门 | **RESOLVED（结论为“不存在该机制”）** |
| Q7 | ID 是否原生 | update 行原生（U/u/pu 直拷）；无 offset/renumber/hour reset/level 分配；snapshot 行 final_update_id 仅为别名；h11→h12 连续与原生一致 | **RESOLVED** |
| Q8 | 是否包含每个档位 | 每个 retained event 的 b/a 全部包含，非 best-level-only；绝对数量（0=删档）；限制：Binance 可能合并同价位内部变化；初始 REST 快照深度有限（通常 500），局部 checkpoint 是完整重建 book 但非全局穷尽证明 | **RESOLVED（附明确限制）** |

## 2. 决定性 A–H 检查

| # | 决定性提问 | 官方回答 | 状态 |
| --- | --- | --- | --- |
| A | update-id 是否 Binance 原生 sequence | 是（update 行直拷；snapshot 行仅别名） | **RESOLVED** |
| B | final-first+1 为何≫event rows | Binance 原生 broad/shared ID domain；非行级分配 | **RESOLVED** |
| C | 为何 u != pu+1 | U==pu+1 不是规则；正确规则是 pu==previous u | **RESOLVED** |
| D | 是否允许 batching/aggregation/transformation | 不合并 distinct events、不重映射；但存在 replay-safety 变换（buffer、skip covered/stale、noop、retry dedup），且明确“非 raw-frame archive” | **PARTIALLY_RESOLVED** |
| E | 官方历史缺失检测机制 | 公开层仅序列链（pu==prev u，含小时边界）；无 completeness certificate；内部审计 post-publication | **PARTIALLY_RESOLVED（无公开完整性证明）** |
| F | snapshot.last_update_id 能否锚定后续 update | 能；接受 pu==X 或 bridging U<=X<=u | **RESOLVED** |
| G | 是否保证完整捕获 Binance stream | 不能给出无条件 raw-frame 完整性保证；保证的是 accepted sequence 的 replay correctness | **NOT_PROVEN** |
| H | provider-side filtering/dedup/sampling | 无 best-level 过滤、无采样、无事件合并；但 retry 去重与 skip covered/stale 存在 | **PARTIALLY_RESOLVED** |

## 3. Evidence Level 重算（L0–L5）

| Level | 含义 | 状态 | 依据 |
| --- | --- | --- | --- |
| L0 | metadata | **SUPPORTED** | source 对象、官方文档引用、/v1/status 计数 |
| L1 | schema/parse | **SUPPORTED** | 字段映射官方定义；snapshot 别名；noop 行；event 分组规则 |
| L2 | book-state invariants | **SUPPORTED（条件性）** | 官方：broken pu 链/crossed book → recovery；bid<ask/qty>=0 仍需独立 replay 验证 |
| L3 | event completeness | **NOT_PROVEN** | 官方明确：无 raw-frame 完整性保证、无公开 per-symbol/hour certificate；pu 链仅证明 accepted sequence 连续性，无法证明发布事件被全量接收/落盘（anchor 前缓冲、retry 去重） |
| L4 | source completeness | **NOT_PROVEN** | 无公开完整性证书 |
| L5 | independent validation | **NOT_PROVEN** | 尚未执行独立交叉验证 |

**禁止项确认**：`event_time 单调 + bid<ask + qty>=0` 不得升级为 completeness evidence
（L2 仅支持 L2；L3/L4 需显式 proof——本轮未获得）。

## 4. M2 协议 Case 判定

* Case A（语义+完整性均可验证）：**不成立**——完整性未获证明。
* Case B（provider-side transformed/batched ID）：**部分成立**——ID 原生，但数据集是
  normalized replay（有 replay-safety 变换），且官方无法证明 no loss；source-native
  completeness contract 可定义（pu 链），但 no-loss 证明不存在 → L3/L4 NOT_PROVEN。
* Case C（官方无法证明历史完整性）：**成立**——必须保持 `COMPLETENESS_NOT_PROVEN`，
  不得把单调性/基本不变量升级为完整性证据。
* Case D（矛盾/含糊）：**不成立**——回复内部一致、与既有实证（pu==X 锚定、h11/h12 边界
  链有效）互相印证，无自相矛盾。

**最终 verdict：`SEMANTICS_PARTIALLY_RESOLVED`**（字段语义与正确验证规则已官方明确；
completeness 仍不足）。

## 5. PROPOSED CONTRACT CHANGE（仅记录，未应用）

> 依据 M2 协议：任何验证语义变更必须记录为 PROPOSED CONTRACT CHANGE 并等待人工批准。
> 本轮**没有**修改 M2-B 契约；以下为待批建议。

1. **连续性验证规则**：以“event 分组后 `current.pu == previous.u`（且 current.u 前进）”
   替换当前对 Binance diff-depth `u == pu+1` 的 gap 判定；检查必须覆盖小时边界。
2. **锚定规则**：snapshot.last_update_id(X) 接受首事件当 `pu == X` 或 bridging
   `U <= X <= u`；不得施加 X+1。
3. **noop/去重语义**：`side=noop` 行保留序列推进；retry 精确去重与 skip covered/stale
   为 provider 合法变换，重复/乱序判定需与之相容。
4. **小时文件可用性**：/v1/status min_objects 仅为 availability；per-symbol/hour
   completeness 不可证书化 → 未独立验证前，数据 evidence 上限 **L2**。
5. **UNI/ADA/LINK 起始状态**：这些 symbol 的 hourly 文件可能无起始快照，独立重建需
   前序小时或 checkpoint；M2-J dataset contract 必须规定跨小时重建链。
6. M2-B validator 的相应更新 + 重验证为**独立获批任务**；在此之前 M2-B 维持 BLOCKED、
   fail-closed 不变。

## 6. 结论

* 官方回复与 M2-C 提交的 Q1–Q8 完全对应；与既有实证（pu==X 锚定、h11/h12 边界链有效、
  span≫rows）互相印证；未发现矛盾。
* M2-B 维持 **BLOCKED**（当前 validator 基于被官方否定的 `u==pu+1` 前提；新语义需按
  PROPOSED CONTRACT CHANGE 批准后另行实现）。
* M2-J 维持 **PROPOSED_NOT_APPROVED**；候选契约（CryptoHFTData / binance_futures /
  {SOL, ADA, LINK, NEAR, UNI} / Latest-6M / 5s BBO / Model 2）未获批准，不写入正式 Master Guide。

## 7. 下一人工决策

`OFFICIAL_REPLY_REVIEW_COMPLETE → WAITING_FOR_HUMAN_DECISION`

待人工批准项：
1. 是否接受 `SEMANTICS_PARTIALLY_RESOLVED / COMPLETENESS_NOT_PROVEN` 结论；
2. 是否批准 PROPOSED CONTRACT CHANGE（pu 链 + 锚定 + noop/去重 + 跨小时重建链）；
3. 若批准，才可授权 M2-B validator 更新与重验证（新任务，独立 commit）；
4. M2-J 是否/何时进入正式批准流程。
