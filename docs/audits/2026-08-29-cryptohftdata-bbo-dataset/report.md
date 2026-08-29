# M2-B — CryptoHFTData API-First BBO Research Dataset：Phase 2 FAIL-CLOSED

* 状态：**`M2-B BLOCKED (update-id semantics contract conflict) →
  WAITING_FOR_HUMAN_DECISION`**
* 依据：Master Execution Guide（APPROVED）M2 / M2-B 人工批准范围 / M2-A.3 audit。
* 模式：仅 Phase 1 实现 + Phase 2 真实 E2E（内存级，未落盘数据）；
  未创建 prereg；未 Discovery/OOS；未改 Gate/evaluator/Master Guide/BBO
  contract；未触碰 P5 / Frozen Zone / USER WIP；未 push/PR。

## Phase 1 — 实现完成（代码 + 测试）

* `src/sigforge/research_data/orderbook_bbo.py`：bounded hourly fetch → zstd/parquet
  decode → snapshot/update replay（fail-closed 校验）→ 5s BBO canonical →
  manifest/fingerprint；
* `scripts/bbo_canonical_build.py`：per-symbol/day build + resume + finalize；
* `tests/test_orderbook_bbo.py`：**13/13 PASS**（snapshot 锚点、update 链、删除、
  crossed book、上一小时尾部跳过、5s as-of/carry 聚合、zstd/plain 解码、
  fingerprint 确定性）。
* 复用优先：SDK 元数据 + 既有 manifest/fingerprint 模式；未重写 L1 能力；
  未调用全量 `get_orderbook()`；零 raw 保留；单小时释放。

## Phase 2 — 真实 E2E（10 个真实 hourly 对象，内存处理）→ FAIL-CLOSED

窗口样本：2026-08-28 h11+h12 × {AVAX, NEAR, UNI, ADA, LINK}。

**发现（与 M2-A.3 假设不一致）**：CryptoHFTData orderbook 的
`first/final/prev_final_update_id` **不满足 Binance diff-depth 连续链语义**：

* 每事件行数 3–12，而 id span 870–4952（例：UNI 事件 3 行 / span 870；
  AVAX 首事件 4 行 / span 1276；次事件 12 行 / span 4952）；
* 相邻事件 `u == pu+1`：**AVAX h11 为 0/55,011，5 个 symbol 全部 0%**；
* `u` 随 event_time 单调递增（disorder 可查）；每小时存在整点 snapshot 锚点；
* M2-A.3 仅验证了**小时边界链**（h11.final == h12.prev_final），未验证小时内部
  连续性——该结论需修正。

**契约冲突**：M2-B 批准范围明确要求
“update-id gap / duplicate / disorder 必須 fail-closed”。当前数据语义下
**严格 gap 检测不可满足**（无法用 id 检测缺失事件）。按批准范围，E2E 发现与
M2-A.3 不一致 → **立即 FAIL-CLOSED**；放宽检查 = 改变契约/evidence 语义 →
必须人工批准（PROPOSED CONTRACT CHANGE），不由我自行决定。

## 可验证 vs 不可验证

* ✅ 可验证：整点 snapshot 锚点；event_time/u 单调；book 不变量（bid<ask、
  qty≥0、删除已知 level）；小时边界链；5s as-of BBO 提取。
* ❌ 不可验证（当前 id 语义）：严格 update-id gap 检测（缺失事件无法用 id 识别）。

## 结论

**M2-B 在 Phase 2 FAIL-CLOSED。未产生任何 canonical dataset；无 partial
publication；未向磁盘写入数据。** Phase 1 代码/测试保留为已完成证据。

## 需要人工决策（未执行）

* **A**：批准 PROPOSED CONTRACT CHANGE——以“snapshot 锚点 + event_time 单调 +
  book 不变量”替代严格 update-id 连续性（id 仅作 provenance）——当前 source
  唯一可满足的验证语义；
* **B**：维持严格契约 → M2-B 对该 source BLOCKED（不建数据集）；
* **C**：向 CryptoHFTData 索取 id 语义文档后重新验证；
* **D**：其它 source/设计（超出本批准）。

## Git / Frozen / WIP / 合规

* 未落盘数据；未改 production/Gate/evaluator；Frozen 0 diff；P5 0 touch；
  USER WIP 原样；未 push/PR。
* 代码文件（新增）：`src/sigforge/research_data/orderbook_bbo.py`、
  `scripts/bbo_canonical_build.py`、`tests/test_orderbook_bbo.py`；
  本 evidence（新增）：本目录 3 文件。将独立 commit。
