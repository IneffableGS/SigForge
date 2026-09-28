# VS-02C.1 Claim Plane Panel Real Contract Audit

## 1. Verdict

```text
VS-02C.1 Verdict = PASS
```

数字全部有主：10/210/200/4h 均出自 Approved ADR-0513（D2/D4）并在代码中有
一一对应的常量/默认值；panel_unavailable 的失败点唯一且已定位；
无 STOP 触发（§22 全通过）；VS-02D NOT READY（缺的不是 contract，而是数据）。

## 2. Baseline

- HEAD=b8edb20（VS-02C delivery 后），branch=master；本轮前 dirty 为 BASELINE（他轮）。
- Frozen ZERO-DIFF（开工；收工复验见 §24 要求）。
- 12-vs02c1/ 开工前不存在。

## 3. Executive Answer（10 问）

1. panel canonical owner：`_panel_summary` + `_MIN_SYMBOLS/_MIN_TIMESTAMPS`（`layer7_evolution/alpha/claim_evidence.py:38-39,175-176`）+ panel DB schema（`factor_values` 表）。
2. universe canonical owner：`_universe_contract`（同文件；读 `data/universe/{version}.json`）+ ADR-0513 D3（whitelist 版本化）。
3. timestamp canonical owner：panel WRITER（factor_lab 引擎实时快照 / D10 backfill 待建）；validator 为 `_panel_summary`（gap 众数必须恰为 4.0h）。
4. `10 symbols` 来源：ADR-0513 D2（R0 最低门槛）→ 代码 `_MIN_SYMBOLS = 10`。
5. `210 timestamps` 来源：ADR-0513 D2（≥210 有效 timestamp）→ 代码 `_MIN_TIMESTAMPS = 210` + `SourceSpec.window_days = 210` 默认值。
6. 粒度：4h（ADR-0513 D4：与 horizon=4h forward 语义一致；`SourceSpec.for_factor` 默认 horizon 4h；panel 校验众数 gap 恰 4.0）。
7. 210 timestamps ≠ 210 天：210 × 4h = 35 天最小跨度（数学解释；系统结论是 210 个 4h panel timestamps）。
8. panel 不要求每 ts 完整 universe：检查的是 DISTINCT symbols 总数与 DISTINCT timestamps 总数（两个独立计数），无 10×210=2100 完备性规则（全仓无此检查）。下游靠 `len(forward)>=3`（measure.py:124）逐 ts 过滤 + sample_n≥200（judgment）保证统计有效。
9. panel_unavailable 原因：`summary["symbols"]=1 < _MIN_SYMBOLS=10`（`claim_evidence.py:175` → `ClaimInsufficiency("panel_unavailable")` → `evaluate_claim` → `ClaimVerdict(status=INSUFFICIENT)` → VS-02B 链 INSUFFICIENT）。
10. VS-02D：NOT READY。UNKNOWN 零项（contract 全查清）；缺的是真实数据（10 symbols × ≥210 ts 4h panel + universe 覆盖 + 210 天窗口证据），即 ADR-0513 §10 的 backfill 前置工作。

第 6 问选项：B（每 4 小时一个 panel observation，210 个），但精确表述为 F：panel timestamp = factor panel 4h 快照 ts（DISTINCT ts 计数 ≥210），不等价于“210 天”，等于最小 35 天跨度。

## 4. Claim Plane Contract

- Owner：`evaluate_claim`（`claim_verdict.py:92`，READ-ONLY audit）。
- 链：submission → claim-type 短路 → load_claim_evidence（trace/universe/panel/factor/sample 层层 Insufficiency）→ cycles/windows + bootstrap CI（HG-3）→ ClaimPolicy AND 门 → CLAIMED（需 lifecycle_db + submissions_dir + record）/ NOT_CLAIMED / FALSIFIED / INSUFFICIENT。

## 5. Panel Contract

- Shape：sqlite `factor_values(symbol, ts, factor_id, value)` 行集 + `forward_returns`；`_panel_summary` 只读聚合（PRAGMA query_only）。
- Key：(symbol, ts, factor_id)；Value：factor 值；Identity：panel_db 路径 + 内容；Coverage：counts；Completeness：不要求（见 §3-Q8）。
- ts：ISO 字符串；等间隔由众数 gap==4.0 强制；来源：引擎快照 / backfill（D10 待建）；非 candle 对象本身，是 panel observation ts。

## 6. Universe Contract

- `data/universe/binance_spot_v1.json`（fingerprint 973815b94920，20 symbols，静态快照）。
- Universe ≠ Panel：universe 是成员白名单（静态/版本化，D3）；panel 是成员上的测量行。关系：panel symbols ⊆ universe symbols（`panel_symbol_mismatch` 检查）。
- Universe(t)：不存在时变成员机制 → 情况 D（固定 identity per version）。fingerprint ≠ 每 ts 成员。

## 7. Timestamp Contract

- 类型：ISO-8601 字符串；单位：4h 快照点；生成：panel writer；持久化：factor_values.ts；求值：DISTINCT 计数 + gap 众数。
- 210 起源链：ADR-0513 D2（治理）→ `_MIN_TIMESTAMPS`（claim 门）+ `window_days=210`（SourceSpec 测量窗口）+ `list_timestamps(limit=max(window_days,10))`（measure 路径）。

## 8. The Meaning of "210 Timestamps"（§5/§11/§12）

- 210 = DISTINCT panel ts 计数下限（4h 粒度，D4）。
- 产生者：panel writer（引擎实时累积 / D10 backfill；后者待建）。
- 210 timestamps ≠ 210 天；210×4h = 35 天（数学）；系统不设“35 天”门（35d OOS 日历窗口系另一 legacy 语义，不混用）。
- 与 200 IC 的关系：D-1（factor 路径每 panel ts 1 IC）→ 210 ts 最多 210 IC；judgment 要 ≥200 有效 IC（`judgment_min_samples=200`，`policy.py`）。

## 9. The Meaning of "10 Symbols"（§8/§15）

- 来源：ADR-0513 D2 → `_MIN_SYMBOLS = 10`（R0 最低门槛，非固定数据集）。
- 性质：cross-sectional minimum（同一 ts 下 pearson 需 n≥3，`measure.py:124` + `computation_min_samples=3`；10 是治理充足性线）。
- Hard gate YES：`summary["symbols"] < 10` → `panel_unavailable` → INSUFFICIENT（`claim_evidence.py:175`）。

## 10. Panel Completeness Rules（§16）

| Condition | Allowed? | Verdict |
|---|---|---|
| missing symbol（总数<10） | NO | panel_unavailable → INSUFFICIENT |
| missing timestamp（总数<210） | NO | panel_unavailable → INSUFFICIENT |
| duplicate timestamp/symbol | 未单独处理（DISTINCT 计数消化） | — |
| partial panel（某 ts 缺 symbol） | 允许进入（counts 只看总数） | 下游逐 ts `len<3` 跳过 + sample_n 门 |
| stale observation | 无 staleness 检查（panel 侧） | — |
| empty panel | NO | panel_unavailable（summary None） |
| 非 4h 粒度 | NO（隐式：timeframe_hours≠4 后续 mismatch） | panel_timeframe_mismatch |

## 11. VS-02C panel_unavailable Exact Failure Path（§14）

```text
evaluation.db（1 真实行，trace 可解析 ✓）
→ universe binance_spot_v1 指纹命中 ✓
→ _panel_summary(run panel.db)：symbols=1，timestamps=1000，factors=[ma-crossover-h03]
→ symbols=1 < _MIN_SYMBOLS=10（claim_evidence.py:175，owner：claim plane panel 门）
→ ClaimInsufficiency("panel_unavailable")
→ evaluate_claim → ClaimVerdict(status=INSUFFICIENT)
→ build_qualification_result（claim INSUFFICIENT 规则）→ INSUFFICIENT
```

## 12. Real Binance Data Requirements（§17，只写已证明）

- 源：CcxtOHLCVSource（D1 Approved，C-A）。
- 粒度：4h（D4）。symbols：固定 whitelist ≥10（D3）。ts：≥210 有效（D2）。
- universe：版本化白名单文件（既有 binance_spot_v1.json 可读；新 whitelist 按 D3 记录版本）。
- PIT：forward 严格 (ts, ts+horizon]（D6）。门：R0（D11）→ R1/R2。
- 不写：具体“下载 10 币×210 天”实施方案（那是 VS-02D 的 backfill 设计，非本轮）。

## 13. Legacy / Fixture / Synthetic Shortcut Audit（§18）

- Loader 无 fallback：所有失败路径返回 ClaimInsufficiency（NO FALLBACK 确认）。
- tests/test_claim_evidence.py 用真实 universe 指纹 + 10-symbol 元组（fixture DB，test-only； Adapter 未复用）。
- 旧 bench/ep1 脚本为 synthetic（ADR-0513 §2.1 已定性）；VS-02C adapter 未 import 其中任何。
- bench 的 `ics=` 注入通道存在但仅测试/验收门用（HR-6）；canonical run 未使用。

## 14. FACT / INFERENCE / UNKNOWN Matrix（§13/§21）

| Statement | Status | Evidence |
|---|---|---|
| 4h | FACT | ADR-0513 D4 + SourceSpec horizon + panel gap 众数 4.0 |
| 10 symbols | FACT | ADR-0513 D2 + _MIN_SYMBOLS=10 |
| 210 timestamps | FACT | ADR-0513 D2 + _MIN_TIMESTAMPS=210 + window_days=210 |
| 210 days | 否定（见 §8） | — |
| one panel per day | 否定 | 粒度 4h |
| one panel per 4h | FACT（panel observation 语义） | D4 + gap 校验 |
| universe changes over time | 否定（无此机制） | 静态快照 + 指纹 |

UNKNOWNS：无（本轮范围内）。INFERENCES：无（结论均有代码/ADR 证据）。

## 15. VS-02D Readiness（§19）

```text
NOT READY
```

contract 侧 READY（panel/universe/timestamp/symbol/ts 门/完备性/数据源/身份/provenance 全查清）；
数据侧缺 ADR-0513 §10 backfill（whitelist + 10×210 4h panel + PIT + R0 门）。
无 UNKNOWN，无需新 Gate。

## 16. Evidence Index

- ADR-0513：docs/adr/0513-real-factor-panel-measurement-acceptance.md（D2/D4/R0-R2/HR-1..8/D10）。
- `_MIN_SYMBOLS/_MIN_TIMESTAMPS`：claim_evidence.py:38-39；门：:175-176。
- `SourceSpec`（horizon 4h/window 210）：spec.py:30；`ValidationPolicy`（3/200）：policy.py。
- `len(forward)<3`：measure.py:124；D-1 IC 口径：governance D-1 + measure.py:72 factor path。
- panel schema/只读聚合：claim_evidence.py `_panel_summary`；universe 读：`_universe_contract`。
- universe 实物：data/universe/binance_spot_v1.json（fp 973815b94920，20 symbols）。
- tests 侧：tests/test_claim_evidence.py（UNIVERSE_VERSION/PANELS_SYMBOLS/fixture DB）。

## 17. Final Conclusion

VS-02C 的 `panel_unavailable` 是 claim plane 对真实单 symbol panel 的真实求值；
本轮把 10/210/200/4h 全部钉到 Approved ADR + 代码常量；VS-02D 差的只是数据，
contract 已无 UNKNOWN。可以开始的是 backfill 设计，不是更多的语义讨论。
