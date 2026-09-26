# Futures Measurement Identity & Scope — Gate 1 Decision Package

日期：2026-09-23
状态：`APPROVED 2026-09-23 / MATERIALIZED`（批准值见 §6；artifact 见
`docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/`）
基线核验：`HEAD=e458222b53bb6f26913bd720153457ba437afb7e`，branch `master`，
ahead origin/master 3，Frozen Zone diff = 0，
`REAL_MEASUREMENT_AUTHORIZED = FALSE`，`REAL_TRADING_ELIGIBLE = FALSE`，
`FUTURES_MEASUREMENT_AUTHORIZATION_APPROVED = FALSE`，
`CANONICAL_ACCOUNT_SCOPE_APPROVED = FALSE`，`FINAL_IDENTITY_APPROVED = FALSE`，
`BBO_CAPTURE_AUTHORIZED = FALSE`。

本包只记录已核验事实与待决事项。任何一项未获 Human 明确批准值之前，
不 materialize identity、不创建 BM-AUTH-2、不写 canonical account-scope
declaration、不启动 BBO capture、不改任何门禁常量。

## 1. 已核验仓库事实（不需要再决定）

* Phase 1 基础设施已存在并 fail-closed：
  `contracts/futures_measurement.py`、`application/futures_measurement_runtime.py`、
  `futures_account_scope.py`、`futures_provenance.py`、
  `futures_measurement_lifecycle.py`、`futures_bbo_deployment.py`、
  `futures_research_identity.py`、CLI 与 governance check。
* Spot `BM-EDGE-ROUNDTRIP-1` identity/lock/dataset fingerprint 保持 immutable，
  且 `BM-AUTH-1`（`maximum_notional=25`）不得迁移为 Futures 授权。
* identity builder 拒绝复用 `BM-EDGE-ROUNDTRIP-1` / `RG-05-SEQDIR-SOL-BTC-ETH`，
  并在 `FINAL_IDENTITY_APPROVED=False` 时拒绝 materialize。
* 契约常量 `GOVERNED_MIN_NOTIONAL`：BTCUSDT ≥ 50 USDT，ETHUSDT ≥ 20 USDT。
* execution-path arrival-BBO 已获 `CHG-2026-09-030 / f4710bf` Frozen Zone 授权
  （`execution_provenance_v0=true`，store = `data/orderbook_timeseries.db`），
  但 `arrival_bbo_observations = 0`，continuous collector 未部署。
* fee 只接受真实 fill commission（amount/asset/trade id）；declared rate 一律拒绝。
* funding 只接受 `binance_funding_income.py` 的 realized income 归因。
* `account_scope_declaration()` 当前恒为 `UNPROVEN`。
* 只读 preflight 事实：environment=MAINNET，`enableFutures=True`，`canTrade=True`，
  position mode=HEDGE，margin mode=CROSS，leverage=20x，BTC/ETH 均为 flat，
  BTCUSDT/ETHUSDT venue min notional = 50/20，wallet ≈ 120.04 USDT。
* 本轮验证：`pytest tests/governance/test_futures_measurement_governance.py
  tests/test_futures_research_identity.py tests/test_futures_measurement_lifecycle.py`
  = 33 passed。已有 `tests/test_experiment0_cli.py` 4 个失败为工作区原有
  EXPERIMENT0 改动，与本任务无关，未触碰。

## 2. Gate 1 决策项

### A1 — Futures Research Identity

已由指令明确的部分（不再猜测）：

```text
venue = Binance
market = USDT-M Futures
instrument = linear perpetual
settlement = USDT
symbols = BTCUSDT / ETHUSDT
不得复用 BM-EDGE-ROUNDTRIP-1
```

**HUMAN DECISION REQUIRED**

1. `research_unit_ref`（新 Futures unit 的正式 id；不得等于 Spot/RG-05 引用）。
2. `hypothesis_family_id` / `factor_family_ids` / `strategy_logic_fingerprint` /
   `research_timeframe` / `strategy_timeframe`（identity payload 必填字段）。
3. `measurement_procedure_identity`（procedure 契约 id）。

### A2 — Futures Authorization BM-AUTH-2

已由指令明确的部分：

```text
BTCUSDT minimum_notional >= 50 USDT
ETHUSDT minimum_notional >= 20 USDT
symbol allowlist ⊆ {BTCUSDT, ETHUSDT}
```

**HUMAN DECISION REQUIRED**

1. `maximum_notional`（BTC/ETH 分别或统一；必须 ≥ 各自 floor）。
2. `maximum_capital`。
3. `measurement window`（起止或规则）。
4. `attempt cap`。
5. `valid sample target`。
6. `procedure identity` 的正式登记值（与 A1.3 同源，需一致批准）。
7. BM-AUTH-2 的落盘位置/格式（沿用 `data/bootstrap_measurement/authorization.jsonl`
   语义还是新 Futures namespace）。

### A3 — Canonical Account Scope

当前事实：`account_scope_declaration = UNPROVEN`；API 权限与账户状态可读，
但专用 canonical measurement scope 未成立。

**HUMAN DECISION REQUIRED**

1. `account_scope = PROVEN` 的充分条件清单（environment、Futures permission、
   account/key fingerprint、wallet scope、position mode、margin mode、leverage、
   canonical account binding 各自如何要求）。
2. canonical account binding 的 authority 形式（谁/什么 artifact 可以宣布
   fingerprint `feb7613d5785bd62` 即 canonical measurement scope）。
3. 是否批准 `CANONICAL_ACCOUNT_SCOPE_APPROVED`（在条件被明确且证据齐备前
   默认保持 FALSE）。

### A4 — Protocol Metadata

候选事实（只读观测，未批准为 declared protocol）：

```text
leverage = 20x
margin_mode = CROSS
position_mode = HEDGE
```

**HUMAN DECISION REQUIRED**

1. 是否将以上三项固定写入 measurement protocol 的 declared metadata，
   并要求 runtime 对 declared/observed 一致性强制校验（不一致 → fail-closed）。
2. 若批准：observed 与 declared 不一致时的处置（拒绝 lifecycle vs 仅记录）。

### A5 — Arrival-BBO Attribution / Capture Policy

已由既有事实决定（不重设计）：

```text
B3 attribution authority clock = local_receive_time
execution-path B3 binding 已在 layer5 _record_fill 生效
BBO continuous capture = NOT STARTED（本阶段不启动）
```

**HUMAN DECISION REQUIRED**

1. continuous capture 是否必须覆盖整个 measurement window。
2. entry/exit 两腿各自的 minimum quote coverage 要求。
3. stale/missing quote 的处置（UNKNOWN → sample 不完整，还是其他规则）。
4. capture start boundary（与 entry submission 的相对关系）。
5. `BBO_CAPTURE_AUTHORIZED` 的批准时机与批准值（本阶段保持 FALSE）。

## 3. 明确不做（本阶段边界）

```text
不 materialize Futures identity（writer 本就未实现）
不写 BM-AUTH-2
不批准 canonical account scope
不启动 BBO continuous capture
不接线 runtime/CLI/lifecycle（Gate 1 通过后作为下一阶段）
不 commit / push
不下单、撤单、开平仓、转账
REAL_MEASUREMENT_AUTHORIZED = FALSE
REAL_TRADING_ELIGIBLE = FALSE
```

## 4. Gate 1 通过所需的最短人工输入

对 A1–A5 每个 `HUMAN DECISION REQUIRED` 给出明确批准值（或明确
`UNPROVEN`/推迟），即可进入实施：identity materialization + BM-AUTH-2 +
account-scope rule + protocol metadata + BBO policy 落地与测试。

## 5. STOP

~~本包仅为决策记录。未获批准值前，Gate 1 保持未完成，全部门禁常量保持关闭。~~

## 6. Gate 1 批准记录（2026-09-23，Human 明确批准）

```text
research_unit_ref      = BM-EDGE-FUTURES-ROUNDTRIP-1
hypothesis_family      = EXECUTION_ECONOMIC_EDGE
strategy_logic         = NOT_APPLICABLE（schema 允许非空字符串；不伪造交易策略）
procedure_identity     = bm-economic-edge-roundtrip-v1
authorization_ref      = BM-AUTH-2
symbol_allowlist       = BTCUSDT, ETHUSDT
maximum_notional       = BTC 50 / ETH 50 USDT
maximum_capital        = 50 USDT
concurrent open        = 1
valid_sample_target    = 50
attempt_cap            = 60
measurement window     = PENDING_GATE_2（真实窗口由 preflight / Gate 2 确定）
account scope          = rule approved; scope remains UNPROVEN
protocol metadata      = 20x / CROSS / HEDGE（declared/observed 必须一致，mismatch FAIL-CLOSED）
BBO policy             = local_receive_time；两腿 fresh 证据；missing/stale → UNKNOWN → 非 COMPLETE；
                         禁止任何 synthetic/current/fallback 补齐；capture 仍关闭
```

落地结果：`FINAL_IDENTITY_APPROVED = TRUE`，`FUTURES_MEASUREMENT_AUTHORIZATION_APPROVED = TRUE`；
`CANONICAL_ACCOUNT_SCOPE_APPROVED / BBO_CAPTURE_AUTHORIZED / REAL_MEASUREMENT_AUTHORIZED`
保持 `FALSE`。所有 artifact 指纹由 `tests/test_futures_gate1_artifacts.py` 确定性重算验证；
Spot `BM-EDGE-ROUNDTRIP-1` 逐字节未变。

---

## 7. Procedure semantics addendum — canonical slippage quantization（2026-09-26）

> **Human Decision:** `HG-R8-CANONICAL-MEASUREMENT-001`（approved_by `Lyn` ·
> approved_at_utc `2026-09-26T09:20:00Z` · effective_at_utc `2026-09-26T09:25:00Z`）
> 全量决策记录：`docs/governance/2026-09-26-r8-canonical-measurement-decision.md`

本节只追加 `bm-economic-edge-roundtrip-v1` 的 **Measurement Plane canonicalization 语义**，
不修改第 1–6 节已批准的 procedure identity、inclusion/exclusion、economic contract、
account scope、protocol metadata 或 BBO policy。

```text
rule / order（固定）：
    raw arrival-BBO / fill-derived slippage_bps
      → quantize(slippage_bps, 0.000001, ROUND_HALF_EVEN)     ← canonical slippage_bps
      → canonical slippage_usdt = canonical bps / 10000 × entry_notional
      → canonical net_pnl       = gross_pnl − fee − canonical slippage − funding
      → 既有 net_bps 量化        = (net_pnl / entry_notional × 10000).quantize(1e-6, ROUND_HALF_EVEN)

input             : raw arrival-BBO 与成交价推导出的 slippage_bps（全精度）
quantum           : 0.000001 bps（1e-6）
rounding mode     : ROUND_HALF_EVEN
适用范围          : Futures measurement calculation path
                    （src/sigforge/application/futures_provenance.py：
                     SLIPPAGE_BPS_QUANTUM / canonical_slippage_bps() / canonical_slippage_usdt()，
                     bind_trade_fill_arrival() 在换算 USDT 之前先 canonicalize bps）
identity semantics: 不改变 EconomicSample identity（身份不含经济数值）、不改变 net_bps 定义、
                    不改变全局 canonical_decimal / MAX_SIGNIFICANT_DIGITS（仍为 18）
raw/canonical     : RAW MEASUREMENT ≠ CANONICAL MEASUREMENT；raw 值以全精度保留在 append-only
                    measurement evidence，canonical 值可按上述固定规则从 raw 确定性重算
本附录不修改    : qualification threshold · sample target · candidate / certification /
                    authority / execution 语义 · 历史 measurement
```

```text
落地状态（2026-09-26）：
  · 规则已在 futures measurement 计算处实现；全局 canonical serialization 未改动
  · snapshot-4 为依本决策完成的 canonical re-materialization（非重新测量）：
    docs/audits/2026-09-26-r8-measurement-campaign-convergence/snapshot-4/
  · R8 campaign accounting 未变：consumed(R8) = 3/55 · unit-wide 8/60 · valid 4/50
  · 本决策不批准 R8 Attempt #4、任何新订单、真实资金动作或任何下游 Human Gate
```
