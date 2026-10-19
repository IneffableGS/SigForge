# HG-L2-13 — NO_REPLAY Canonical Carrier / Replay Applicability Attestation

> **Type:** Additive governance decision（L2 contract semantics）
> **Date (UTC):** 2026-09-27
> **Decision ID:** `HG-L2-13`
> **Status:** **APPROVED**
> **Option:** **B — L2 Canonical-Entry Derived Attestation**
> **Precedence:** unchanged — Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-research-unit-admission-contract-v1.md` > this document.
> Prior decisions stay in force: `HG-L2-1` … `HG-L2-12`（不重开）。

## 1. Question

```text
当 ResearchRequirement.required_replay_semantics == False
AND ResearchDataAdmission.replay_manifest_ref is None 时，
canonical L2 是否必须携带显式、machine-readable 的 NO_REPLAY 声明？
若必须，该声明由哪一层承载？
```

## 2. Decision

```text
HG-L2-13 = APPROVED
Option   = B — L2 Canonical-Entry Derived Attestation

L2 可以承载 NO_REPLAY 声明，但**不得成为独立的 Replay Applicability Authority**。
NO_REPLAY 被定义为：由 L1 `ResearchRequirement.required_replay_semantics == False`
推导出的 **canonical-entry attestation**。

L2 只能声明 NO_REPLAY；
不得自行决定 "Replay is not applicable"；
其语义来源始终是 L1 Requirement。
```

## 3. Semantic Contract（锁定）

```text
L1 ResearchRequirement
    └── required_replay_semantics
            ├── True  -> REPLAY_REQUIRED
            └── False -> NO_REPLAY eligible -> L2 explicit attestation
```

### REPLAY_REQUIRED

```text
requirement.required_replay_semantics == True
AND admission.replay_manifest_ref != None
AND ReplayManifest 可解析
AND ReplayManifest 与 admission / requirement / dataset truth 一致
任一失败 => FAIL-CLOSED
```

### NO_REPLAY

```text
requirement.required_replay_semantics == False
AND admission.replay_manifest_ref == None
AND canonical L2 entry 存在显式 NO_REPLAY declaration
AND declaration.reason 为 machine-readable
任一失败 => FAIL-CLOSED

missing replay  !=  explicit NO_REPLAY
replay_manifest_ref == None 不得被自动解释为 NO_REPLAY
```

## 4. Contradiction Matrix（不得弱化）

| Requirement `required_replay_semantics` | Replay Ref | NO_REPLAY Declaration | Canonical State |
|---|---|---|---|
| True | present | absent | `REPLAY_REQUIRED` |
| True | present | present | FAIL-CLOSED / contradiction |
| True | missing | absent | FAIL-CLOSED |
| True | missing | present | FAIL-CLOSED |
| False | missing | present | `NO_REPLAY` |
| False | missing | absent | FAIL-CLOSED |
| False | present | absent | FAIL-CLOSED / contradiction |
| False | present | present | FAIL-CLOSED / contradiction |

## 5. Authority Boundary

```text
L1 Requirement           = replay applicability semantic source
L1 ReplayManifest        = market-data replay identity / binding authority
L2 NO_REPLAY declaration = canonical-entry attestation only
```

明确禁止：

```text
L2 independently deciding replay applicability
L2 overriding required_replay_semantics
L2 creating replay identity / replay fingerprint / new replay namespace
L2 modifying ReplayManifest / ResearchRequirement / ResearchDataAdmission
命名或设计成 ReplayApplicabilityAuthority / ReplayAuthority / ReplayPolicyAuthority
```

允许的语义措辞：`NO_REPLAY declaration` · `NO_REPLAY attestation` ·
`replay applicability attestation`。具体 symbol 名称留待 implementation planning。

## 6. Governance Record（§7 要求字段）

```text
HG-L2-13
Status:                                APPROVED
Decision:                              Option B — L2 Canonical-Entry Derived Attestation
Semantic Source:                       L1 ResearchRequirement.required_replay_semantics
L2 Role:                               Derived attestation only
Replay Identity Authority:             L1 ReplayManifest
Invariant:                             L2 MUST NOT create or redefine replay identity.
NO_REPLAY Rule:                        required_replay_semantics == False
                                       AND replay_manifest_ref == None
                                       does NOT by itself constitute NO_REPLAY.
Canonical NO_REPLAY requires:          explicit machine-readable declaration + reason.
Contradictory states:                  FAIL-CLOSED.
Identity Impact:                       NONE.
L1 Contract Mutation:                  NONE.
ReplayManifest Mutation:               NONE.
ResearchRun Identity Mutation:         NONE.
Result/Evidence Identity Mutation:     NONE.
New Identity Namespace:                NONE.
Frozen Zone:                           UNCHANGED.
Implementation:                        DEFERRED.
Next:                                  Re-run B1/B2/B3 readiness audit.
```

## 7. Facts that motivated the decision（只读核验，2026-09-27）

```text
FACT HEAD = a7cc4d14207d0f7cce3aff591dc2daf1c5cea919 · branch master ·
     tracked diff = 0 · git diff --check = PASS · Frozen Zone = ZERO-DIFF
FACT rg "NO_REPLAY|no_replay|ReplayApplicability|replay_applicability|replay_reason"
     在 src/ 与 tests/ 命中 = 0（不存在任何载体）
FACT required_replay_semantics 仅有 2 处生产使用：
     src/sigforge/contracts/l1_research_requirement.py:65（定义）
     src/sigforge/application/l1_eligibility.py:166（唯一判定分支）
FACT 该分支在 required_replay_semantics == False 且 replay ref 为 None 时
     不追加任何 reason、不要求任何声明（missing replay 与 explicit NO_REPLAY 机器不可区分）
```

## 8. Explicit Non-Actions（本轮未做）

```text
未实现 Slice 1–6；未修改 ResearchRun / ResearchRunRequest / ResearchRequirement /
ResearchDataAdmission / ReplayManifest / run_identity_payload / compute_research_run_id /
Result identity / Evidence identity / 任何 loader semantics；
未新增 NO_REPLAY 字段 / enum / reason-code；未新增 replay fingerprint 或 identity namespace；
未修改 L1 evaluator / Frozen Zone / R8 / legacy replay / wave2x / CLI；
未实现 canonical producer；未接入 L3；未 commit；未 push。
```

## 9. Next Step

```text
不得因 HG-L2-13 已批准而直接进入 Slice 1。
下一步 = 重新执行 B1/B2/B3 readiness re-check，
确认实施载体可在不违反本契约的前提下落地。
只有重新得到 Phase 2.0A = READY 之后，才允许进入 Slice 1。
```

## 10. Rollback

```text
删除本文档与 CHANGE-LEDGER 中对应的 CHG-2026-09-063 行即可撤回本决策；
不涉及任何代码、identity、artifact 或历史数据的回滚。
```
