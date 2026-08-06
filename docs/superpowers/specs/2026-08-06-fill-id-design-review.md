# Fill ID 设计评审（WP-01 · NF-P1-2）

| Field | Value |
|---|---|
| 状态 | **DESIGN REVIEW ONLY**（不改 Fill Truth contract） |
| 日期 | 2026-08-06 |
| 范围 | `ExecutionPipeline._allocate_fill_id` / `_fill_seq_by_order` / `fill_immutable_v0` |
| 结论 | 当前实现不构成 P0 安全风险（见 §5），但存在低概率数据丢失窗口；WP-01 **不修改**，方案列入后续 CAUTION 评审 |

---

## 1. 现状（代码事实）

```python
# pipeline.py
def _allocate_fill_id(self, intent, result) -> str:
    if result.trade_id:
        return str(result.trade_id)          # ① 优先 venue trade id
    legacy = result.order_id or result.client_order_id or f"fill-{intent.intent_id}"
    if not (self.fill_immutable_v0 or self.oms_lifecycle_v0):
        return str(legacy)                    # ② flags OFF: 稳定 id
    order_key = result.order_id or result.client_order_id or intent.intent_id
    seq = self._next_fill_seq(str(order_key)) # ③ flags ON: order_key:seq（内存计数器）
    return f"{order_key}:{seq}"
```

持久化侧：`execution_fills.fill_id TEXT PRIMARY KEY`；`record_fill(immutable=True)` 对重复 fill_id 幂等 no-op。

---

## 2. 七个问题逐一回答

### Q1. `_fill_seq` 是否真的可能产生 collision？

**可能，但仅限 flags ON + 无 `trade_id` + 重启后同 order 再次成交**：

- `_fill_seq_by_order` 是进程内存 dict（`pipeline.py` 构造时初始化），重启归零；
- 重启后同一 order（`client_order_id` 稳定）再次 fill 时，seq 重新从 1 计 → 与重启前的 `order_key:1` 相同；
- `fill_id` 是 PRIMARY KEY + immutable no-op → 第二个真实 fill 被**幂等忽略**，仓位/对账缺失该成交。

触发概率低（要求：flags ON、venue 不返回 trade_id、同一 order 跨进程重启再次成交），因此**不是 P0**。

### Q2. fill_id 是否应该持久化？

fill_id **本身已持久化**（DB 主键）。问题在于生成它的 seq 计数器不持久。若保留 `order_key:seq` 方案，seq 应持久化（例如存 `oms_orders` 或独立序列表）；若改用 venue trade_id / UUID，则无需持久化计数器。

### Q3. 能否改为稳定的 exchange execution id？

**能，且代码已优先**：`_allocate_fill_id` 第一分支就是 `result.trade_id`。问题在于 OMS 执行路径未必总是拿到 trade_id（`OrderResult.trade_id` 多数路径未填充——见 `oms.py` 返回的 `OrderResult` 未设 `trade_id`，只有 `exchange_order_id`/`order_id`）。修复方向：OMS 捕获交易所返回的 `trades[].id`（如 ccxt `order["trades"]`），但这属于 OMS 执行语义，需 CAUTION 评审。

### Q4. order_id + exchange_trade_id 是否足够？

**足够**（当两者都可得）：`order_id` 区分订单，`trade_id` 区分该订单的每次成交（partial fill 每笔一个 trade）。`f"{order_id}:{trade_id}"` 稳定、跨重启唯一、天然幂等。

### Q5. 是否应使用 DB sequence / UUID / monotonic persistent counter？

推荐顺序：

1. `trade_id`（venue 提供，最优，天然跨重启唯一）；
2. `order_id:exchange_trade_id`（trade_id 缺失时组合）；
3. UUID（兜底，保证唯一但不可复现——对账时需以 venue 数据重建）；
4. 持久化 per-order seq（仅在必须复现确定性 id 时）。

不推荐继续用**内存**计数器。

### Q6. restart / crash / recovery 语义？

- flags OFF：legacy 稳定 id；重复 fill 会写重复行（fill_id 主键冲突 → `record_fill` 非 immutable 路径会 `INSERT` 失败？—— 见 §4 风险 R3）；
- flags ON + trade_id：重启/崩溃后同一成交重放 → 同 trade_id → 幂等 no-op，正确；
- flags ON + 内存 seq：重启后可能碰撞（Q1），需要修复；
- Startup Recovery 应优先以 venue 数据（fetch_order + trades）重建 fill，而不是重放本地内存序列。

### Q7. 哪一种方案不会破坏 frozen Truth？

**方案：优先 `result.trade_id`；无 trade_id 时用 `order_id:uuid4`（而非内存 seq）；保留 flags OFF 的 legacy 行为。**

该方案：
- 不改变 `execution_fills` 表结构、`record_fill` 语义、Position projection 逻辑；
- 只改 `_allocate_fill_id` 的生成策略（CAUTION 级，不动 contract）；
- 与现有「trade_id 优先」代码方向一致，是收窄而非新增路径。

---

## 3. 评审结论

1. 当前实现**不构成 P0**（低概率 + 触发条件苛刻）；
2. WP-01 **不修改** Fill Truth contract；
3. 后续 WP（建议与 WP-03/WP-08 一起）实施：`_allocate_fill_id` 改为 trade_id 优先 + UUID 兜底，并让 OMS 尽力填充 `OrderResult.trade_id`（CAUTION，需设计评审 + 测试）；
4. 测试补充：跨重启同 order 二次 fill 场景（模拟 trade_id 缺失）应证明 fill_id 唯一、position 正确。

---

## 4. 附带发现（记录，不处理）

- R3：`record_fill` 非 immutable 路径对重复 fill_id 直接 `INSERT` → SQLite `IntegrityError`（主键冲突）会冒泡。当前默认 testnet profile 已开 `fill_immutable_v0`；soak 全开。flags OFF 时该路径风险存在（重复执行同一 order → 崩溃在 record_fill）。已由 WP-01 Intent Submission Ledger 从上游收敛（同一 intent 至多提交一次）。

