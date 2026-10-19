# HG-MOM-1-IC-FALSIFIABILITY — MOM-1 IC Falsifiability Design / Governance Record

> **Type:** Additive governance decision（Research Unit pre-admission contract + Human Gate closure）
> **Date (UTC):** 2026-09-27
> **Decision ID:** `HG-MOM-1-IC-FALSIFIABILITY`
> **Status:** **APPROVED** (Human Decision `APPROVED`, approver `Lyn`, decided_at_utc `2026-06-27T10:45:00Z`)
> **Machine-readable artifact:** `docs/governance/2026-09-27-mom-1-ic-falsifiability-design.json`
> **Precedence:** unchanged — Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-research-unit-admission-contract-v1.md` > this document.
> Prior decisions stay in force and are not reopened: `HD-1` / `HD-2` / `HD-3`（本轮已 CLOSED）、
> `HG-L2-13`、`HG-R8-CANONICAL-MEASUREMENT-001`、ClaimPolicy thresholds、Frozen Zone boundary、Track P HOLD。

## 1. Human Decision（不可变输入）

```text
① falsifiable_ic_range = (-0.020, +0.020)
② ic_method            = directional_pearson
③ tests_conducted_max  = 1
④ human_decision       = APPROVED
⑤ approver             = Lyn
⑥ decided_at_utc       = 2026-06-27T10:45:00Z      # 原始输入：2026-06-27 北京时间 18:45
⑦ admitted_at_utc      = NOT YET ADMITTED

HD-1 Direction semantics = APPROVE identity / raw-directional semantics
HD-2 Timestamp authority = Require bar timestamp
HD-3 ε_practical         = ACCEPT 0.020
```

三层归属：

```text
A. Design Parameter            : ① falsifiable_ic_range · ② ic_method · ③ tests_conducted_max
B. Human Governance Decision   : ④ human_decision · ⑤ approver · ⑥ decided_at_utc
C. Lifecycle / Admission       : ⑦ admitted_at_utc  = NOT YET ADMITTED
```

`decided_at_utc` ≠ `admitted_at_utc`。本记录是一次 **设计 + Human Gate 批准**，
不是 Research Unit Admission。

## 2. Artifact type determination（为什么不创建 `admission.json`）

```text
本记录不是 admission.json，也不是 lock.json。
```

依据（既有治理条款，逐条）：

```text
FACT  Artifact Schema v1 §6 I1: "a Research Unit directory is created ONLY after a
      Human Admission decision"  ⇒ docs/research/STRAT-MOM-1-SOLUSDT-1H/ 现在不得创建
FACT  Artifact Schema v1 §4 / §4.1: admission.json 的 `admitted_at_utc` 是
      REQUIRED / derived，模板中的 <TBD-...> 必须在创建 admission record 前替换为真实值
      ⇒ 无法在 schema 合法前提下表达 "NOT YET ADMITTED"
FACT  Artifact Schema v1 §4 / §6 I6: admission.json 必须 **不包含 Tier 2 键**
      （hypothesis identity triple / timeframe / dataset / evaluation contract）
      ⇒ 本记录必须表达的 `direction_scope` / `ic_method` 属 Tier 2，禁止写入 admission.json
FACT  仓库既有 convention: Human 决策先落在 docs/governance/<date>-<slug>-decision.md (+ .json)，
      再由 admission.json 以 human_decision_source / prereg_spec_path 引用它
      （先例: docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/admission.json 的
       human_decision_source = docs/governance/2026-09-23-futures-measurement-gate1-decision-package.md）
```

结论：本记录 = **pre-admission governance decision record**，遵循仓库既有
`docs/governance/` 决策记录 convention；未发明新 schema，未创建 Research Unit 目录，
未创建 / 修改 `admission.json`、`lock.json`、`preregistration.md`。

## 3. Direction semantics — implemented exactly

```text
raw directional IC  ->  canonical IC  ->  identity
canonical_ic_value("both", ic) == ic
normalize_ics(series, "both") == series
```

最小 contract extension（只扩展 alpha claim direction vocabulary）：

| 文件 | 变化 |
|---|---|
| `src/sigforge/layer7_evolution/alpha/canonical.py` | `Direction` / `VALID_DIRECTIONS` 增加 `both`（identity；仅 `short` 带符号变换） |
| `src/sigforge/layer7_evolution/alpha/hypothesis_registry.py` | `AlphaHypothesis.expected_direction` 字面量增加 `both` + 文档 |
| `src/sigforge/layer7_evolution/alpha/spec.py` | `ValidationSpec.expected_direction` 返回类型增加 `both` |
| `src/sigforge/layer7_evolution/alpha/draft.py` | `DraftHypothesis.expected_direction` 字面量增加 `both`（V1 contract 校验经 `VALID_DIRECTIONS` 自动接受） |
| `src/sigforge/cli/alpha.py` | `alpha draft --direction` 与 `alpha claim assess --direction` 的 choices 增加 `both`（MOM-1 contract 授权 / claim 审计的阻塞点） |

```text
未改变: long · short · neutral · ClaimPolicy · H01–H05
未改变: layer4_decision schema/fusion/agents 的 bias 词汇
未增加: 隐式 sign normalization · ic_method 派生 sign · abs(IC) · force-positive
未修改: Frozen Zone · SignalStore · measure.py · claim_stats.py · claim_verdict.py
```

范围边界（明确记录）：`alpha graph neighbors --direction`（只读 advisory 邻居查询，
非 MOM-1 contract 阻塞点）与 `research_agent.py` 的 LLM 提示词字符串**未修改**，
以遵守"只修改真正阻塞 MOM-1 contract 的位置"。

## 4. Timestamp authority — implemented minimally

```text
market observation -> existing authoritative bar timestamp -> MOM-1 signal -> SignalStore/evidence -> daily bucket
```

| 文件 | 变化 |
|---|---|
| `src/sigforge/layer7_evolution/research/evaluator.py` | `TradeRecord` 增加 `bar_timestamp`（= 产生该 signal 的 bar `bars[index].timestamp` 的 ISO 8601 UTC）；`evaluate_window` / `evaluate_signal_array` 在构造记录时填充；`_with_mae` 透传；新增 `_bar_timestamp_iso()` |
| 同上 | 只读 duck-type bridge: `created_at` → `bar_timestamp`、`bias` → `long`/`short`、`return_pct` → **未被方向调整的 raw forward return**（`gross_bps * direction / 10000`，与 `analysis_signals.return_pct` 同一单位约定） |

传播链（既有函数，未改语义）：

```text
evaluate_signal_array / evaluate_window (records=...)
    -> TradeRecord(bar_timestamp = bars[index] 的 UTC bar 开盘时间)
    -> alpha.measure._signal_buckets   (key = str(created_at)[:10])   # bucket_width 仍为 "1d"
    -> alpha.measure.signal_ic_series_with_returns / alpha.decay.information_coefficient
```

为什么 `return_pct` 必须是 raw（unsigned）而不是方向调整后的 P&L：

```text
RELATION  directional_pearson = Pearson(sign(bias), forward_return)   (alpha/decay.py:17-41)
          若暴露方向调整后的 P&L，则 s·r 与 s 的相关性塌缩（正确方向的交易全部同号），IC 失真。
```

```text
未改变: bucket_width=1d · IC 数学定义 · research window · prediction horizon · ClaimPolicy
未改: SignalStore · 未新增 time abstraction / namespace
```

## 5. ε contract

```text
ε_stat      = VALID              # identity 下 normalized_ic_mean == raw_directional_ic_mean
ε_practical = 0.020  (ACCEPTED)  # Human approved
ε_final     = CONDITIONAL → 由本决策的 ① 正式声明为 (-0.020, +0.020)
```

```text
FACT  claim plane 的 falsifiable_ic_range 默认值已经是 (-0.02, 0.02)
      （src/sigforge/layer7_evolution/alpha/claim_verdict.py）⇒ 无需修改运行时代码，
      由本 Governance Record 正式声明 MOM-1 满足该 contract。
未修改: ClaimPolicy · 任何阈值（22 / 50 / 200 / 35 / 3）· falsification 语义 · abs/force-positive 禁令不变。
```

## 6. Test budget

```text
tests_conducted_max = 1
MOM-1 = ONE hypothesis / ONE declared test cell
```

本轮新增的测试是 **contract 验证**，不是新的研究试验：不拆分 long/short，
不增加 multiplicity budget，不改变 hypothesis identity。

## 7. Gate A Material

| # | 要求 | 证据 | 状态 |
|---|---|---|---|
| A | Governance: identity / direction_scope / range / ic_method / tests_conducted_max / human_decision / approver / decided_at_utc / admitted_at_utc | §1、§2、machine-readable artifact | **READY** |
| B | Direction: raw directional IC / identity canonicalization / no double normalization | §3 + `tests/test_mom1_falsifiability_contract.py`（both identity、long/short/neutral regression） | **READY** |
| C | Timestamp: authoritative bar timestamp / daily bucket alignment | §4 + 同测试（bar timestamp 保留、daily bucket 与 bar 日期一致、不使用 wall-clock） | **READY** |
| D | Evidence: factor_id provenance / claim evidence compatibility | 见下 | **BLOCKED** |
| E | Tests: focused tests pass / no unrelated expansion | 见 §9 | **READY** |
| F | Boundary: Frozen Zone ZERO-DIFF / no ClaimPolicy change / no new gate / no new phase / no admission | 见 §9 | **READY** |

### D. Evidence blocker（STOP — 只报告事实，不发明解决方案）

```text
1. 当前对象
   MOM-1 = signal-path 单元（单标的 SOL/USDT、1h、time-series sign、direction_scope="both"）
   SourceSpec.for_signal(...)  =>  ic_method = directional_pearson，factor_id = None
   （ValidationEvidence.from_validation 取 factor_id = spec.source_spec.factor_id，
     signal 路径下恒为 None：src/sigforge/layer7_evolution/alpha/memory.py）

2. 缺失字段
   claim evidence 的 REAL-PROV 要求每条 measured 记录携带 factor_id 且
   factor_id ∈ panel factor 集合（P2-1 binding，无 signal 例外分支：
   src/sigforge/layer7_evolution/alpha/claim_evidence.py 的 factor_mismatch 分支）

3. 已有可复用字段
   现有 factor panel factor ids = ("ret_4h", "ret_24h", "vol_24h")，HORIZON = "4h"
   （src/sigforge/layer2_factor/panel.py）
   REAL-PROV 另有硬要求：panel >= 10 symbols、>= 210 timestamps、timeframe 必须为 4h、
   且 panel 符号必须落在 universe contract 内（claim_evidence.py）

4. 最小阻塞点
   仓库中不存在 MOM-1 的合法 factor identity：
   · `ret_24h` / `return_1d` 等在 4h 横截面 panel 上测量，与 MOM-1 的
     单标的 1h time-series 语义不是同一个研究对象
   · `momentum_24` 只是 research/experiments 的特征名，从未注册为 panel factor id
   ⇒ 绑定任何一个都会改变 hypothesis identity（§0 禁止）或伪造 panel membership（§7 禁止）

5. 为什么无法继续
   §7 明确：不得修改 REAL-PROV 既有要求、不得降低 factor panel 要求、不得使用 placeholder
   factor_id、不得伪造 panel membership、不得绕过 Claim Evidence validation。
   在"不得改变研究问题"的约束下，本轮无法产出合法的 factor_id provenance
   ⇒ Gate A Readiness = BLOCKED（仅此一项）。
```

分类：`POST-GATE IMPLEMENTATION PREREQUISITE`（不升级为 Human Gate、不创建 HD-4、
不创建新 phase / 审计循环）。

## 8. Post-Gate Auditability Note

```text
POST-GATE AUDITABILITY NOTE: expected_direction 目前不进入 ClaimSubmission / ClaimVerdict artifact。
本阶段不为"完整性"扩展 artifact schema（§8）。仅当 MOM-1 的正式 admission contract
要求保存该字段时才做最小扩展。
```

## 9. Verification（实际执行的证据）

```text
基线        HEAD = a7cc4d14207d0f7cce3aff591dc2daf1c5cea919 · branch master
            working tree 起始 = 18 项（staged 0 / unstaged 4 / untracked 14），未清理未重排
Frozen Zone git status --porcelain -- src/sigforge/layer5_execution = 空（ZERO-DIFF）
Track P     HOLD（Slice 1/2 未提交；Slice 3–5 未启动）
focused     pytest tests/test_mom1_falsifiability_contract.py -q -p no:cacheprovider  => 8 passed
回归        pytest tests/test_canonical_normalization.py tests/test_claim_stats.py
            tests/test_claim_verdict.py tests/test_phase12_claim_guards.py tests/test_cli_claim.py
            tests/test_research_evaluator.py tests/test_research_validation.py
            => 65 passed, 8 skipped
回归        pytest tests/test_alpha_hypotheses.py tests/test_draft_pipeline.py
            tests/test_strategy_hypothesis.py tests/test_wave2b.py
            tests/test_alpha_traceability_hardening.py tests/test_research_features.py
            tests/governance => 192 passed（不含 test_alpha_research_pipeline）
环境说明    .venv312ci 缺 sklearn ⇒ tests/test_alpha_research_pipeline.py 4 failed
            （ModuleNotFoundError: sklearn，非本变更回归）；同一文件在 .venv (3.11.9,
            sklearn 1.9.0) 下 6 passed
副作用      测试以 PYTHONDONTWRITEBYTECODE=1 + -p no:cacheprovider 运行（无 pyc / 无 .pytest_cache）
未执行      Admission · LOCK · Claim Validation · Qualification · Candidate · Certification ·
            Production Strategy Authority · commit · push
```

## 10. Non-goals and prohibitions（本轮未做 / 仍然禁止）

```text
未创建 docs/research/STRAT-MOM-1-SOLUSDT-1H/（I1: 只有 Human Admission 之后才创建）
未创建 / 未修改 admission.json · lock.json · preregistration.md · amendments/
未修改 ClaimPolicy · 任何阈值 · evaluate_window · decide_falsified · bucket_width
未修改 SignalStore · 未新增 timestamp / direction abstraction 或 namespace
未修改 Frozen Zone · 未 commit · 未 push · 未执行任何 Binance / Mainnet 动作
REAL_TRADING_ELIGIBLE 不变
```

## 11. Rollback

```text
撤回本决策 = 删除本文档、machine-readable artifact 与 CHANGE-LEDGER 中对应的
CHG-2026-09-064 行，并回退 §3/§4 列出的最小实现文件改动（direction vocabulary 的
`both` 与 TradeRecord 的 bar_timestamp/bridge）。
不涉及 identity、admission、lock、dataset、历史 measurement 或 Claim Policy 的回滚。
```
