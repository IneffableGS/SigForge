# RG-05 — Attempt Enumeration + Multiplicity Governance Implementation

> **Type:** TYPE D implementation evidence (RG-05 Human Gate decisions HG-QR-01..13)
> **Date (UTC):** 2026-09-17
> **Baseline HEAD:** `e3bf715a25bba1b21e29080193a45e7120312fbc` / master
> **Status:** IMPLEMENTED — RESEARCH_START = BLOCKED（前置条件未满足）

## A. Baseline

* HEAD `e3bf715`（QualificationResult canonical implementation 已提交）
* worktree 104 entries（Gate-1/Gate-2/研究文档既有 WIP，未触碰）
* `TESTED_AND_VALIDATED = []`；无 LOCKED Research Unit；无正结果

## B. Scope

实现 RG-05 治理基础设施：Attempt Identity、Attempt Ledger、Strict Fixed Grid
Enumeration（LOCK 绑定）、Closed-Experiment Revival Protection、Multiplicity
Governance 数据模型与 Qualification 绑定。

不实现：Alpha Discovery、真实 Research 执行、LOCK、R7/I4/I6、Mainnet、
multiplicity correction method（OPEN）。

## C. Attempt Identity（canonical）

* 契约：`src/sigforge/contracts/research_attempt.py`（frozen）
* ATTEMPT_IDENTITY = `asset × family × feature_set × parameterization ×
  transformation × conditioning/regime × label_horizon × dataset 实例`
  （绑定 research_unit_ref + evaluation_contract_ref + prereg/spec/admission sha）
* `attempt_id = SHA256(canonical serialized identity payload)`；
  fingerprint target = `research_attempt_v1`
* `status`（DECLARED/EXECUTED/PASSED/FAILED/BLOCKED）与
  `produced_at_utc/producer_identity` 不进入 identity payload
* 测试：同 payload 同 id；key order 无关；parameter/asset/horizon/dataset
  变化 → id 变化；status 变化 → id 不变

## D. Enumeration（Strict Fixed Grid）

* 契约：`application/attempt_enumeration.py`
  （`DeclaredSearchSpace` + `enumerate_attempts` + `EnumerationResult`）
* 输入：Human 决策的 cells（family × asset × horizon × feature_set ×
  parameterization）+ unit/admission/spec/dataset 身份
* 完整性：每个 family × asset 组合必须有 cell；缺失 → `INCOMPLETE/BLOCKED`
  + `missing_decisions`（绝不自动补值）
* 重复 attempt identity → 拒绝
* 枚举指纹 = `SHA256(canonical{...attempt_ids...})`（target
  `attempt_enumeration_v1`）
* BLOCKED 枚举仍保留全部已声明 attempts（可审计），仅阻断下游使用

## E. Attempt Ledger

* `application/attempt_ledger.py`：append-only；同 id 同 payload → 幂等；
  同 id 异 payload → CONFLICT fail-closed；FAILED/BLOCKED attempt 保留
* 绑定 Enumeration 后：未注册 attempt 写入即拒（`UNREGISTERED_ATTEMPT`）
* 已知边界：runtime attempt-ledger 强制未实现（`evaluate_claim` 不校验）；
  本 ledger 是治理侧 evidence 机制（implementation prerequisite 的对象）

## F. Multiplicity Governance

* `application/multiplicity_governance.py`
* `correction_required = tests_conducted > 1`（E1 实现；h-xsec 先例一致）
* `tests_conducted ≤ 1 → NOT_REQUIRED`
* `> 1` 且未声明 method → **BLOCKED**（MULTIPLICITY_CORRECTION_METHOD = OPEN，
  Bonferroni/Holm/FDR 等仅为 E3 文档语句，未实现、未采纳）
* DECLARED（声明 method）/ COMPUTED（+adjusted statistics）/ VERIFIED
  （独立验证）分层；历史 H-XSEC 的 correction 仅 DECLARED 层
* Reconciliation fail-closed：executed>declared / unregistered attempt /
  duplicate attempt identity → 拒绝

## G. Search Grid 状态

* C1/C2/C4 新构造参数网格 = **OPEN（Human Decision）**
  （Exp1/1B grid 为已关闭 triple 的 HISTORICAL_PRECEDENT，禁复用为复活）
* Infrastructure 接受任意 Human 声明的 grid，不硬编码、不自动补值

## H. Attempt / Multiplicity Identity

见 §C/§F；Attempt fingerprint 独立于 QualificationResult /
EvidencePackage / CertificationDecision / candidate 身份。

## I. Qualification / Certification Binding

* `build_qualification_result(multiplicity_governance=…)`：
  VERIFIED/NOT_REQUIRED → criterion multiplicity = PASS；
  BLOCKED → FAIL；DECLARED/COMPUTED → NOT_RUN（未独立验证不得 PASS）
* Certification Authority（`evaluate_certification`）未变；RG-05 仅提供
  Qualification 输入，绝无 candidate/certification 旁路

## J. Closed Experiment Protection

`check_closed_revival(enumeration, closed_experiments)`：declared cell 命中
（family, asset, horizon）即拒绝（保守 fail-closed）；参数恰同但无当前
preregistration identity 的 attempt 不得自动视为合法。

## K. Tests

* `tests/test_rg05_attempt_governance.py`：31 passed
  （fingerprint/canonicalization/ledger/conflict/status preservation/
  enumeration/cartesian/INCOMPLETE-BLOCKED/duplicates/LOCK binding/
  post-LOCK expansion/closed revival/multiplicity statuses/reconciliation/
  Qualification binding）
* 关联回归：QualificationResult / qualification runtime chain /
  CertAuth runtime chain 套件通过（57 passed）

## L. Governance Verification

`python -m sigforge.governance check`：architecture_boundary / config_invariant /
coverage / frozen_zone_integrity(144) / security_boundary / dead_code /
trend_report = PASS；governance_state PENDING 仅因既有 P5 FAIL_CLOSED。

## M. Skills / MCP

Skills: using-superpowers, brainstorming(scope classification), TDD(RED→GREEN),
verification-before-completion。MCP: code-review-graph 可用并用于 impact review
（`evaluate_evidence_package`/`EvidencePackage` blast radius；新增模块为纯增量、
无 execution-spine reverse-edge）。

## N. Remaining OPEN Items

* C1/C2/C4 新构造参数网格（Human）
* Multiplicity correction method / family / adjusted 形态（Human）
* 通用 ATTEMPT_IDENTITY 公式采纳（asset/horizon 恒计入与否）（Human）
* attempt/multiplicity evidence mechanism 的 runtime 强制（implementation，
  需授权）

## O. Research Start Status

```text
RESEARCH_START = BLOCKED
原因：attempt/multiplicity evidence mechanism 未实现且未验证；
      C1/C2/C4 网格未圈定；multiplicity method OPEN；Research Unit 未 LOCK
```

## P. Human Gate Required

① C1/C2/C4 参数网格 ② multiplicity correction method/family/adjusted 形态
③ 通用 ATTEMPT_IDENTITY 公式 ④ mechanism 实现授权（TYPE D/E）
