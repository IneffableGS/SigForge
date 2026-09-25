# SigForge Research → Authority → Real-Live Convergence

日期：2026-09-23  
结论：`STATE C — BLOCKED AT RESEARCH PROVENANCE`

本轮只做 Research canonical materialization 的聚焦核验。未生成
`ResearchResult`、`ResearchEvidence`、`QualificationResult`、Candidate、
Certification、Production Authority 或 StrategyDecision；未修改 Frozen Zone、
`REAL_TRADING_ELIGIBLE` 或 Binance/Mainnet 状态。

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
Frozen Zone = 0 diff
config/production/strategy_registry.json records = []
```

工作区存在既有 modified/untracked 内容。本轮没有执行 `reset`、`restore`、
`clean`、`stash`、删除未知文件、`commit` 或 `push`。

## 2. Research artifact inventory

### 最完整的候选：BM-EDGE-ROUNDTRIP-1

发现的真实研究绑定位于：

```text
docs/research/BM-EDGE-ROUNDTRIP-1/
```

已存在并可相互核对的内容：

```text
research_unit_ref = BM-EDGE-ROUNDTRIP-1
research_unit_identity_sha256 = 8381501d...e64e3f
research_unit_lock_sha256 = 3718e08f...356ee2
research_run_id = 3f9266c3...7618372
run_fingerprint = 1c60a656...cd75c94
dataset_identity_fingerprint = 14031bc8...3febec7
measurement procedure = bm-economic-edge-roundtrip-v1
hypothesis mapping = BM-EDGE-RT-1 → BM-EDGE-ROUNDTRIP-V1
measurement scope = BTC/USDT, ETH/USDT
valid sample target = 50
```

但其自身明确写明：

```text
run_kind = RESEARCH_DECLARATION
sequence_status = NOT_PERSISTED_PENDING_REAL_SAMPLES
```

当前没有与该 `research_run_id` 对应的 canonical `ResearchRun` +
`CanonicalSequence`，没有 validation trace、sample-bearing sequence、returns
artifact 或 measured result payload。`data/bootstrap_measurement/` 仅有人工批准
的 authorization，没有 measurement/fill/sample 记录可供无损转换。

因此该资产是“研究绑定与测量准备就绪”，不是可消费的 `ResearchResult`。

### RG-05 v2

```text
docs/research/rg-05/research_unit_lock.json
data/rg05_v2_research/research_results.json
```

该资产具有 preregistration/dataset fingerprint 与 18-cell 结果，但正式报告明确：

```text
QUALIFICATION = NO CELL QUALIFIED (0 of 18)
CERTIFICATION = NOT RUN
EvidencePackage = absent
```

它没有 canonical `ResearchRun`/validation trace pair，且不能把旧结果包装成新的
canonical identity。

### H-XSEC、OI-only 及其他历史研究产物

这些产物包含历史 preregistration、dataset 或结果报告，但存在以下至少一项：

```text
未执行/样本不足
旧版报告 schema
无 canonical ResearchRun
无 canonical validation trace
无可验证 measured result identity
明确 NOT_QUALIFIED / NOT_CERTIFIED
```

仓库唯一命名为 `certification_decision.json` 的 H-XSEC 文件仍是旧报告格式，
`CertificationDecision` canonical 校验缺少 9 个必填字段，且内容为
`final_state = NOT_CERTIFIED`。

## 3. Canonicalization result

只读 store 扫描结果：

```text
ResearchResultStore(data):
  JSON candidates = 85,365
  canonical ResearchResult = 0

ResearchRunStore(data):
  JSON candidates = 85,365
  canonical ResearchRun/Sequence pairs = 0

ResearchEvidenceStore(data):
  JSON candidates = 85,365
  canonical ResearchEvidence = 0

QualificationResultStore:
  qualification_result.json files = 0
```

结论：

```text
CANONICAL PROVENANCE PRESENT = NO
LOSSLESS RESEARCHRESULT MATERIALIZATION = NO
LEGACY IDENTITY GUESSING = FORBIDDEN
```

不能使用以下任何替代关系：

```text
filename / timestamp / report name / run declaration
→ ResearchResult ID

trace / hypothesis / window / historical AlphaEvidence
→ canonical ResearchResult
```

## 4. Mainline status

```text
Research = historical assets present; canonical runtime result absent
ResearchResult = MISSING
ResearchEvidence = MISSING
Qualification = MISSING
Candidate = MISSING
EvidencePackage = MISSING
Certification = MISSING
Production Strategy Authority = EMPTY
StrategyDecision = MISSING
TradeIntent = NOT REACHED
C07 = WIRED / FAIL-CLOSED
C08 = WIRED / FAIL-CLOSED
ExecutionPipeline / Policy / Risk / HITL / OMS = contract present, not reached by canonical artifact
Binance = no order
Execution Truth = NOT REACHED
EconomicSample = NOT REACHED
Evaluation / Evolution = NOT REACHED
REAL_TRADING_ELIGIBLE = FALSE
```

由于不存在可消费的 `ResearchResult`，不能进入 ResearchEvidence 或
Qualification，更不能形成 Candidate、Certification 或 Authority。

## 5. Verification evidence

本轮仅执行与 Research provenance 直接相关的只读核验：

```text
ResearchResult/ResearchEvidence/ResearchRun store inventory = PASS (0 canonical matches)
BM-EDGE binding/lock/dataset/hypothesis cross-check = PASS
RG-05 result report qualification status = NOT QUALIFIED
H-XSEC certification artifact schema check = INVALID / NOT_CERTIFIED
```

既有边界验证保持有效：

```text
83 passed
96 passed
19 governance passed
compileall = PASS
git diff --check = PASS
Frozen Zone = 0 diff
Full pytest = INCONCLUSIVE
```

## 6. Required human input

```text
STOP — HUMAN INPUT REQUIRED AT RESEARCH PROVENANCE
```

必须由人类提供或明确选择以下之一：

1. 一条已经包含真实 `ResearchRun`、`CanonicalSequence`、validation trace、
   dataset identity、measurement payload、producer provenance 和稳定 identity
   的研究结果；或
2. 明确批准并启动 `BM-EDGE-ROUNDTRIP-1` 的真实测量阶段，补齐真实样本与
   sequence artifact。该动作涉及人工测量授权、HITL 和真实交易环境，不能由本轮
   自动启动。

在获得上述输入前，不得：

```text
生成 synthetic ResearchResult
生成 QualificationResult
形成 Candidate
批准 Certification
授予 Production Strategy Authority
生成 StrategyDecision
开启 live_confirmation
发送 Binance/Mainnet 订单
```

一旦提供完整 canonical provenance，下一步可以自动执行：

```text
ResearchResult → ResearchEvidence → existing Qualification producer
→ Qualification validation → existing form_candidate()
```

并在首次需要 Certification approval 或 Authority grant 时再次停止进入对应
Human Gate。


---

## 2026-09-25 update pointer

本记录保持原样（append-only）。后续事实：

- `docs/audits/2026-09-25-drc01-identity-provenance-trace.md`（三字段 canonical provenance 溯源：仓内不存在）
- `docs/audits/2026-09-25-drc01-declaration-verification.md`（2026-09-25 Human 新声明 EXECUTION_ECONOMIC_EDGE_FUTURES_ROUNDTRIP / EXECUTION_ECONOMIC_EDGE_FUTURES / v1 → mapping_fingerprint 1399e22d… ≠ 工件声明值 186f2cde… ⇒ CASE B MISMATCH，未注册）
