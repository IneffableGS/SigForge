# BM-EDGE-ROUNDTRIP-1 — Real Measurement Execution Fact Audit

日期：2026-09-23  
结论：`BLOCKED — HUMAN GATE RECEIVED, PREFLIGHT NOT SATISFIED`

本轮只做只读核验和审计记录。没有执行 entry、exit、fill binding、sample
evaluation、Binance/Mainnet 订单或任何资金动作；没有创建 canonical artifact。

本轮收到并核对 `HG-BM-EDGE-REAL-MEASUREMENT`。该 Human Gate 只授权
Research Measurement，不授权 Production Trading、`REAL_TRADING_ELIGIBLE`
promotion、StrategyDecision、TradeIntent 或 Mainnet production trading。

## 1. Baseline

```text
HEAD = e458222b53bb6f26913bd720153457ba437afb7e
Branch = master
HEAD...origin/master = 3 0
M2 = CLOSED
C06 = CLOSED / IMPLEMENTED
C07-R = CLOSED / VERIFIED
C08 = AUTHORIZED / IMPLEMENTED
REAL_TRADING_ELIGIBLE = FALSE
Frozen Zone diff = 0
```

工作区存在既有 modified/untracked 内容。本轮未执行 `reset`、`restore`、
`clean`、`stash`、删除未知文件、`commit` 或 `push`。

## 2. BM-EDGE binding

来源：`docs/research/BM-EDGE-ROUNDTRIP-1/`。

```text
research_unit_ref = BM-EDGE-ROUNDTRIP-1
research_unit_identity_sha256 = 8381501d...e64e3f
research_unit_lock_sha256 = 3718e08f...356ee2
research_run_id = 3f9266c3...618372
run_fingerprint = 1c60a656...cd75c94
dataset_identity_fingerprint = 14031bc8...3febec7
measurement procedure = bm-economic-edge-roundtrip-v1
measurement procedure identity = 47e217b3...6c541b
hypothesis mapping = BM-EDGE-RT-1 → BM-EDGE-ROUNDTRIP-V1
measurement scope = BTC/USDT, ETH/USDT
valid sample target = 50
attempt cap = 60
maximum open measurement = 1
sequence_status = NOT_PERSISTED_PENDING_REAL_SAMPLES
```

`research_run_binding.json` 明确要求等真实 COMPLETE samples 存在后，才持久化
sample-bearing `ResearchRun`/`CanonicalSequence`；没有为零样本状态写入占位
sequence。

## 3. Runtime and measurement facts

现有 `data/bootstrap_measurement/authorization.jsonl` 包含 `BM-AUTH-1`。只读
状态查询结果：

```text
authorization_status = ACTIVE
attempt_count = 0
valid_complete_sample_count = 0
guards(BTC/USDT, notional=25) = PASS
guards(ETH/USDT, notional=25) = PASS
```

这只是 measurement scope authorization，不等于代码层真实测量授权。当前代码
仍为：

```text
REAL_MEASUREMENT_AUTHORIZED = False
```

`BootstrapMeasurementService` 只接受 `paper` profile；`live` profile 会
fail-closed 为 `REAL_MEASUREMENT_NOT_AUTHORIZED`。因此 paper/FakeExchange
不能产生本任务要求的 `REAL_EXCHANGE_FILL`，本轮没有调用 paper 路径来制造
“测量样本”。

## 4. Human-Gate preflight

只读主网凭据解析成功，未输出 secret：

```text
environment = mainnet
credential_source = BINANCE_MAINNET_API_KEY
api_key_fingerprint = feb7613d5785bd62
```

使用现有 spot Binance adapter 做了只读账户/市场探针：

```text
available USDT = 0.0
nonzero free asset = TLM 0.00838
BTC/USDT market = available
ETH/USDT market = available
BTC/USDT open orders = []
ETH/USDT open orders = []
```

研究前置事实仍未满足：

```text
account_scope = UNPROVEN
fee_unit = DECLARED_USDT_BY_RUNTIME_STORE
funding_truth = UNKNOWN
REAL_MEASUREMENT_AUTHORIZED = FALSE
```

通用 live preflight（`config/small_live`, `data/small_live`,
`confirm_live=True`）为 `passed=True`，但该 profile 是 `market_type=future`
且 `symbols=[SOL/USDT]`；它不是 BM-EDGE 要求的 Binance spot、
`BTC/USDT`/`ETH/USDT` measurement profile，不能据此宣称 BM-EDGE 已 ready。

由于可用 USDT 为 0、account scope 未证明、funding truth 未具备，且当前
Bootstrap runtime 仍只允许 paper profile，本轮没有启动真实 measurement。

## 5. Canonical artifact resolution

只读 exact lookup 结果：

```text
ResearchRunStore(data/research_runs).files() = 0
research_run_id 3f9266c3...618372 = RESEARCH_RUN_NOT_FOUND
data/canonical/*.json = 0
ResearchResultStore.find_by_id(probe) = RESEARCH_RESULT_NOT_FOUND
ResearchEvidenceStore.find_by_result_id(probe) = RESEARCH_EVIDENCE_NOT_FOUND
```

因此不存在可消费的 validation trace、measurement payload、producer provenance
或 stable ResearchResult identity。历史报告和 legacy research asset 不满足
无损 canonicalization 条件，不能按 filename、timestamp、trace、hypothesis、
window 或旧 AlphaEvidence 猜测 identity。

## 6. Required final state

```text
BM-EDGE-ROUNDTRIP-1 = BLOCKED — PREFLIGHT FAILED

ResearchRun = MISSING
CanonicalSequence = MISSING
ValidationTrace = MISSING
MeasurementSamples = 0
ResearchResult = MISSING
ResearchEvidence = MISSING

Qualification = NOT MATERIALIZED
Candidate = NOT MATERIALIZED
Certification = NOT MATERIALIZED
Authority = EMPTY
StrategyDecision = MISSING
TradeIntent = NOT REACHED

C07/C08 = WIRED / FAIL-CLOSED
REAL_TRADING_ELIGIBLE = FALSE
Frozen Zone = 0 diff

Mainnet order = NONE
Funds movement = NONE
```

没有自动形成 Qualification、Candidate、Certification、Authority、
StrategyDecision 或 TradeIntent。

## 7. Verification

本轮 BM measurement、ResearchResult、ResearchEvidence 相关 focused suite：

```text
103 passed, 7 failed
```

7 个失败均来自 `tests/test_bootstrap_measurement_e2e.py`。失败链的共同原因是
测试 helper 固定创建 `2026-09-20` 至 `2026-09-21` 的 authorization，而当前
日期为 `2026-09-23`；guard 正确返回 `AUTHORIZATION_EXPIRED` 与
`WINDOW_EXPIRED`，后续断言因 measurement 未创建而连锁失败。本轮没有为通过
测试而放宽窗口、修改治理语义或改动无关代码。

其他已知验证事实保持不变：

```text
compileall = PASS
git diff --check = PASS
Frozen Zone = 0 diff
Full pytest = INCONCLUSIVE
```

## 8. Adversarial answers

```text
A1 real measurement samples exist?          NO
A2 canonical ResearchRun exists?            NO
A3 canonical sequence exists?               NO
A4 validation trace exists?                 NO
A5 ResearchResult exact find_by_id()?       NO — NOT_FOUND
A6 ResearchEvidence explicit result ID?     NO — no ResearchResult exists
A7 legacy identity guessing performed?      NO
A8 synthetic sample/result generated?       NO
A9 Candidate/Certification/Authority made?  NO
A10 Binance/Mainnet side effect?            NO
```

## 9. Exact blocker and required human action

```text
NEXT BLOCKER = satisfy BM-EDGE real-measurement preflight
```

需要补齐/确认专用 measurement account 的 scope 与至少每次 `25 USDT` 的可用
资金，提供可审计的 funding truth，并提供适用于 Binance spot、
BTC/USDT、ETH/USDT 的真实 measurement runtime（含 normal exit、arrival-BBO、
fill reconciliation 和 HITL）。当前代码和治理状态仍未将
`REAL_MEASUREMENT_AUTHORIZED` 置为 TRUE；不得自行修改它、开启
`live_confirmation` 或发送 Binance/Mainnet 订单。

获得授权并取得完整真实 provenance 后，才可沿既有 canonical path：

```text
real measurement samples
→ canonical ResearchRun / CanonicalSequence
→ validation trace
→ ResearchResult
→ ResearchEvidence
→ STOP
```
