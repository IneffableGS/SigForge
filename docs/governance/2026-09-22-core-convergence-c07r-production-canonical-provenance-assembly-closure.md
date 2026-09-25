# CORE-CONVERGENCE C07-R — Production Canonical Provenance Assembly Closure

> **Type:** Governance closure record (TYPE C)  
> **Date (UTC):** 2026-09-22  
> **Status:** MATERIALIZED — `C07-R CLOSED / VERIFIED`  
> **Decision ID:** `CORE-CONVERGENCE-2026-09-22-C07R-PRODUCTION-CANONICAL-PROVENANCE-ASSEMBLY-CLOSURE`  
> **Change Ledger:** `CHG-2026-09-045`  
> **Language:** 简体中文

## 1. Repository Snapshot

```text
HEAD:   e458222b53bb6f26913bd720153457ba437afb7e
Branch: master
master...origin/master: ahead 3 / behind 0
Staged: none
Working tree: pre-existing dirty and untracked content preserved
Frozen Zone diff: empty
Commit: not made
Push: not performed
```

## 2. Governance Baseline

依据：

```text
docs/governance/2026-09-22-core-convergence-c07-semantic-human-gate.md
docs/superpowers/plans/2026-09-22-c07r-production-provenance-assembly.md
docs/governance/2026-09-sigforge-development-constitution.md
docs/governance/2026-09-sigforge-development-roadmap.md
docs/governance/2026-09-ai-development-anti-drift-protocol.md
docs/governance/2026-09-research-audit-protocol.md
docs/governance/KNOWN-AMBIGUITIES.md
docs/governance/FORBIDDEN-SHORTCUTS.md
```

`CHANGE-LEDGER.md` 的最新既有编号为 `CHG-2026-09-044`；本记录使用连续编号
`CHG-2026-09-045`，未改写历史行。

## 3. EvidenceIdentity Verification

**FACT / VERIFIED**

`EvidenceIdentityStore`：

```text
src/sigforge/application/evidence_identity_store.py
```

验证结论：

- 只读；无 write API；不会创建目录或修改 artifact。
- `0 -> EVIDENCE_IDENTITY_NOT_FOUND`。
- `1 -> resolve`。
- `>1 -> EVIDENCE_IDENTITY_AMBIGUOUS`。
- 校验 `kind`、`version`、Pydantic schema、stored `identity_id` 和重算后的
  `EvidenceIdentityV1.identity_id`。
- malformed、version mismatch、missing、duplicate、tampered 均 fail-closed。
- 未根据 TradeIntent、legacy `strategy_id`、`model_version` 或 Candidate
  synthetic 构造 EvidenceIdentity。

## 4. Foundation Resolver Verification

**FACT / VERIFIED**

`FoundationProvenanceResolver` 仅消费 canonical substrate：

```text
StrategyDecisionStore
ProductionStrategyRegistry
DecisionStore
CandidateRegistry
CandidateProvenanceBindingStore
QualificationResultStore
EvidenceIdentityStore
ResearchRunStore
StrategyDefinitionRegistry
CandidateLifecycleStore
```

未发现 legacy-to-canonical mapping、synthetic authority、synthetic candidate、
synthetic certification 或 synthetic evidence。

## 5. Production Authority Verification

当前：

```text
config/production/strategy_registry.json
records = []
```

空 registry 被保持为空；不会自动生成 Authority。缺失、空、inactive、expired、
superseded、revoked、tampered、identity/version mismatch 均保持 fail-closed。

## 6. Strategy Definition Verification

`StrategyDefinitionRegistry` 通过 `strategy_identity + strategy_version` 和
`strategy_version_ref` exact-one 解析。未使用：

```text
strategy_id -> strategy_identity
model_version -> strategy_version
feature_version -> strategy_version
```

## 7. Composition Root Verification

新增：

```text
src/sigforge/application/production_provenance_assembly.py
```

默认链路：

```text
EvidenceIdentityStore
→ FoundationProvenanceResolver
→ TradeIntentProvenanceResolver
→ ProductionCanonicalTradeIntentGate
```

`build_live_app()` 与 `build_testnet_app()` 在未显式注入 gate 时默认装配该链路；
显式 `production_canonical_gate` injection 仍可用。paper/dry_run 非 canonical
语义保持不变。

## 8. Cold-start Verification

使用 `tmp_path`、空 production authority 和 fresh factory process 进行本地验证：

- assembly 成功构建；
- empty authority 保持 fail-closed；
- canonical root 不被 assembly 创建；
- live/testnet 默认 gate 均存在；
- 未启动 Binance、未提交 Mainnet/Testnet 订单、未发布真实生产 TradeIntent；
- 未修改生产 canonical artifact。

## 9. Canonical Graph

已验证的最大闭合链为：

```text
TradeIntent
→ StrategyDecision
→ Production Strategy Authority
→ CertificationDecision
→ Candidate
→ CandidateProvenanceBinding
→ QualificationResult
→ EvidenceIdentityV1
→ ResearchRun
→ Research
```

## 10. Negative-path Matrix

**VERIFIED / FAIL-CLOSED**

已覆盖并通过：

```text
EvidenceIdentity missing / duplicate / malformed / tampered
StrategyDecision missing or integrity failure
Authority missing / inactive / stale / superseded / revoked / tampered
Candidate / Binding / Qualification / ResearchRun missing
StrategyDefinition missing / ambiguous / collision
provenance mismatch
intent_id mismatch
non-C06 IntentSource in live/testnet
missing resolver
paper/dry_run non-canonical publication preservation
```

## 11. Focused / Cross-phase Tests

Fresh command：

```text
rtk pytest tests/test_c07r_production_provenance_assembly.py \
  tests/test_c07_production_canonical_gate.py \
  tests/test_c06_strategy_decision_to_trade_intent.py \
  tests/test_core_convergence_foundation.py \
  tests/test_core_convergence_remediation.py \
  tests/test_bootstrap_measurement_governance.py \
  tests/test_strategy_intent_resolver.py \
  tests/test_production_strategy_registry.py \
  tests/governance -q
```

结果：

```text
210 passed
```

Factory regression：

```text
17 passed
```

C07-R + factory cold-start combined check：

```text
23 passed
```

## 12. Governance Tests

```text
rtk pytest tests/governance -q
128 passed
```

`tests/test_bootstrap_measurement_governance.py` 已确认：

```text
BOOTSTRAP_MEASUREMENT = forbidden
STRATEGY_DECISION = allowed
```

聚合 governance command 返回 `exit_code=0`，但总体 verdict 为 `PENDING`；唯一
pending 是本轮之前已存在的 P5 continuity 缺口，与 C07-R 无关，未被修改。

## 13. Full pytest

```text
FULL SUITE = NOT COMPLETED
```

已按指令 fresh 尝试全仓 `rtk pytest -q`；约三分钟无汇总输出后停止。此前已有
一次更长时间尝试，同样未产生汇总。未修改测试、未降低 timeout、未跳过测试、
未将 `NOT COMPLETED` 写成 `PASS`。

## 14. Compile / Diff / Frozen Zone

```text
rtk python -m compileall -q src tests  → PASS
rtk git diff --check                    → PASS
Frozen Zone diff                        → EMPTY
```

Frozen Zone：

```text
src/sigforge/layer5_execution/
src/sigforge/core/config/binance_env.py
src/sigforge/core/secrets/
src/sigforge/application/live_preflight.py
config/small_live/
config/soak_demo/
```

## 15. Runtime Safety

```text
Binance API live trading: NOT RUN
Mainnet order: NOT RUN
Real production TRADE_INTENT publication: NOT RUN
ExecutionPipeline: unchanged
OMS / Policy / Risk / HITL: unchanged
```

## 16. Governance Drift

本轮未新增：

```text
bypass
producer
legacy mapping
authority
execution seam
fallback
```

## 17. C07-R Closure Decision

```text
C07 = IMPLEMENTED / VERIFIED
C07-R = CLOSED / VERIFIED
```

该 closure 证明 canonical provenance assembly，不证明 production trading readiness。

## 18. Explicit Non-authorization

```text
C08 = NOT AUTHORIZED
ExecutionPipeline = unchanged
OMS = unchanged
Policy = unchanged
Risk = unchanged
HITL = unchanged
Binance = unchanged
REAL_TRADING_ELIGIBLE = unchanged
```

## 19. CHANGE-LEDGER

本记录对应 append-only：

```text
CHG-2026-09-045
```

未修改 `CHG-2026-09-043`、`CHG-2026-09-044` 或任何历史记录。

## 20. Final State

```text
C06 = CLOSED / VERIFIED
C07 = IMPLEMENTED / VERIFIED
C07-R = CLOSED / VERIFIED
C08 = NOT STARTED / NOT AUTHORIZED
```
