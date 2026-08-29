# SigForge Master Execution Guide

* 日期：2026-08-29（UTC）
* 状态：**APPROVED — 2026-08-29T12:19:34Z（人工批准）**。本文件是后续所有
  Codex 工程工作的上位指导文件；批准后生效，但 §11 所列动作仍需逐 Gate
  单独人工批准。
* 性质：**Architectural Planning / 治理文档**。不是技术架构重构，不是功能
  增量，不创建新 Research Family，不修改任何 Frozen Zone / Gate / evaluator /
  evidence semantics。
* 依据：仓库真实 evidence（本文件各节均以 evidence 路径引用，不依赖记忆）。

---

## 1. Current State（2026-08-29 只读核验）

### Git / Frozen / WIP

* HEAD：`32988a7d0359447544c9ee1e92ee58b56b5e6008`（branch `master`，
  ahead origin/master 17，未 push）
* staged：空；unstaged：仅既有 USER WIP 3 件（
  `docs/audits/2026-08-27-cryptohftdata-e2e/e2e_report.json`、
  `docs/ops/native-soak-incident-log.md`、`scripts/chd_build_canonical.py`），
  原样保留、不 stage、不 commit。
* Frozen Zone：0 diff（R1 prereg/lock、evaluator、validation、gate、
  governance、data/r3_window）。

### Research

* 已测试并 CLOSED/REJECTED（evidence 逐项核对）：
  R3（RSI MR，27 cells）、R4（MOM/RGMOM/VOLB，9 cells）、wave2c（funding
  carry）、SOL/USDT 6h（3 个搜索空间，`NO_CERTIFIED_CANDIDATE`）、
  H-XSEC-4H（NOT CERTIFIED）、H-XSEC-4H-CHD-2026-08-R1（
  `R1_NOT_CERTIFIED_CLOSED`）、H-FUNDREV / H-VOLX / H-LIQX / H-OFLOW
  （均 `HONESTLY_REJECTED_CLOSED`）。
* `TESTED_AND_VALIDATED = []`；无任何 CERTIFIED_CANDIDATE。
* Alpha Source Landscape Audit：`docs/audits/2026-08-29-alpha-source-landscape-audit/`
  （10 families closed；BBO/OI/basis 为下一可行 source；liquidation/cross-venue
  DATA_MISSING）。

### Candidate / Certification / Production

* `CERTIFIED_CANDIDATE = NONE`；`REAL_TRADING_ELIGIBLE = FALSE`。
* P1–P4 execution spine：LIVE VERIFIED（
  `docs/audits/2026-08-28-p5-pilot-readiness/p5_pilot_readiness.json`）。
* R2：COMPLETE（probe-day venue verification，官方 bookTicker 57 天/137M rows；
  全窗口 BBO 未采集，见 `docs/audits/2026-08-22-r2-official-evidence/`）。
* R3：COMPLETED-NO-CANDIDATE；R4–R7：NOT REACHED。

### P5

* `P5_IN_PROGRESS`；day-0 `2026-08-28T14:43:25Z`；qualifying days
  [2026-08-28, 2026-08-29]；pending [08-30..09-03]；failed/missing=[]；
  target `2026-09-04T14:43:25Z`（
  `docs/audits/2026-08-28-p5-continuity/p5_continuity_state.json`）。

---

## 2. Project Objective（可收口，禁止“无限找 alpha”）

当前阶段目标是**可终止的**：

```text
1) P5 连续 soak 满 7×24h → 独立 P5 verifier PASS → Post-P5 Production
   Readiness Audit（真实、可审计、不伪造连续性）；
2) 完成唯一剩余 Research Unit：BBO/bookTicker 报价侧微观结构
   （Capability → Real Data Verification → Prereg → Discovery →
   PASS/CLOSED）；
3) 若 Discovery PASS → 按 prereg 连续执行 Robustness → Replication →
   Certification → 只由既有 governance 决定是否产生 CERTIFIED_CANDIDATE；
   若 FAIL → HONESTLY REJECTED / CLOSED，Research 默认 STOP；
4) 阶段终点 = PROJECT STAGE COMPLETE（见 §13），不是“MORE RESEARCH
   REQUIRED”。
```

禁止以“持续寻找 alpha”作为目标；任何超出本 Guide 的 Research 必须人工批准。

---

## 3. Completed / Closed（COMPLETE ≠ TODO，禁止未来重复）

### COMPLETE（有 evidence，不得重做）

| 模块 | evidence |
|---|---|
| P1–P4 execution spine（主网 market/notional 入场、STOP/TP reduceOnly、truth/recovery、flat/safety） | `p5_pilot_readiness.json`（live_verified） |
| R2 probe/venue verification（官方 bookTicker 57 天/137M rows） | `docs/audits/2026-08-22-r2-official-evidence/` |
| canonical OHLCV/funding 数据集（cryptohftdata 2026、r3_window 2023-06..2024-03、SOL 6y） | `data/cryptohftdata_long_window_s3`、`data/r3_window`、`data/production_alpha` |
| order-flow aggTrades 数据集（1159/1159 + funding 38/38，366 公共 bar） | `data/orderflow/aggtrades_v1`、`docs/audits/2026-08-28-orderflow-data-capability/evidence_full.json` |
| Alpha Source Landscape Audit | `docs/audits/2026-08-29-alpha-source-landscape-audit/` |

### CLOSED / REJECTED（Research，禁止复活、调参、改 primary、事后挑 winner）

R3、R4、wave2c、SOL-6h、H-XSEC-4H、H-XSEC-4H-CHD-2026-08-R1、
H-FUNDREV、H-VOLX、H-LIQX、H-OFLOW（10 个，evidence 见 §1）。

---

## 4. Remaining Mandatory Work

每项含 Purpose / Preconditions / Inputs / Deliverables / Verification /
Exit Condition / Stop Condition。

### M1 — P5 Continuity Soak 收口

* **Purpose**：产出真实、连续、可独立验证的 7×24h production soak evidence。
* **Preconditions**：现有 approval（day-0 `2026-08-28T14:43:25Z`）有效；P5 日检机制运行。
* **Inputs**：每日主网只读 runtime 状态（heartbeat/truth/recovery/reconciliation/
  safety/flat/orders/approvals/SEV-1）；`scripts/pilot_soak_daily_check.py`。
* **Deliverables**：08-30..09-03 每日正式日检 evidence；独立 P5 verifier；
  Post-P5 Production Readiness Audit。
* **Verification**：7 个 qualifying UTC 日全部 PASS；verifier problems=[]；
  day-0/qualifying dates 不变；无 backfill。
* **Exit Condition**：独立 verifier PASS + readiness audit 完成。
* **Stop Condition**：任一日 failure/missing evidence → FAIL-CLOSED，不自动
  重启新链；任何真实交易授权节点 → 停止并请求人工批准。

### M2 — BBO/bookTicker Research Unit（唯一 Research Unit）

* **Purpose**：验证报价侧微观结构（spread/报价不平衡）是否存在可认证 edge；
  为 Research 收敛提供最终结论。
* **Preconditions**：人工批准本 Guide（及 BBO Capability/下载）；Frozen Zone
  0 diff；P5 隔离。
* **Inputs**：官方 `data.binance.vision` bookTicker daily archive；既有
  `BinanceOfficialBookTickerProvider` + `l1_acquisition` +
  `MicrostructureStore`；R2 窗口 `2023-06-01..2024-03-29`。
* **Deliverables**：真实 BBO 数据集（确定性 archive + sha256 + manifest +
  fingerprint）→ 独立 prereg + lock → Discovery（3 cells，PRIMARY_ONLY）→
  PASS/CLOSED evidence + 独立 verifier。
* **Verification**：数据重建 F1==F2；fingerprint 与 prereg 一致；verifier
  problems=[]；Gate/CI/cost/funding 语义冻结复用。
* **Exit Condition**：Discovery 完成并独立验证；PASS 则进入 M3 认证链，FAIL
  则 CLOSED 且 Research 默认 STOP。
* **Stop Condition**：数据不可得/校验和不可调和/fingerprint 不一致/prereg
  冲突/verifier 失败 → fail-closed；不得 fallback 第三方源；不得修改 Gate。

### M3 —（条件）Robustness → Replication → Certification

* **Purpose**：仅当 BBO primary h12 Research Gate PASS 时，按 prereg 已冻结
  契约连续执行至 Certification。
* **Preconditions**：M2 PASS；prereg 冻结的 robustness/replication/certification
  规则存在且无歧义。
* **Inputs**：M2 结果、数据集、spec/lock。
* **Deliverables**：robustness evidence、replication delta=0、certification
  decision（由既有 governance 决定）。
* **Verification**：独立 verifier 逐字段核对；任何不一致 fail-closed。
* **Exit Condition**：Certification 输出 CERTIFIED_CANDIDATE 或 NOT CERTIFIED。
* **Stop Condition**：任一阶段 FAIL → 对应 CLOSED；不得降低阈值、不得调参、
  不得手工改 certification。

### M4 —（条件）Candidate → Production Handoff / R4–R7

* **Purpose**：若出现 CERTIFIED_CANDIDATE，进入既有 production contract 的
  handoff 与 R4–R7 路径。
* **Preconditions**：CERTIFIED_CANDIDATE 由 governance 真实产生。
* **Deliverables**：candidate binding 审计、R4–R7 逐 Gate evidence、live
  preflight/safety/credential/rollback 审计。
* **Verification**：既有 production contract / Gate 语义。
* **Exit Condition**：REAL_TRADING_ELIGIBLE 判定（仍需人工 Live Authorization）。
* **Stop Condition**：任何需要真实交易、live drill、修改 Gate 的节点 →
  停止请求人工批准。

---

## 5. Research Track

* 下一（唯一）Research Unit：**BBO/bookTicker**（是）。
* 链路固定：

```text
Capability（复用/补最小缺口）
  → Real Data Verification（archive 采集 + sha256 + manifest + fingerprint）
  → Prereg（独立 prereg + lock，冻结 feature/signal/cells/primary/M/Gate）
  → Discovery（PRIMARY_ONLY；h6/h24 reporting-only）
  → PASS → M3 认证链 / FAIL → CLOSED
```

* **BBO CLOSED 后不得自动创建新的 Research Family。** 如需 OI/Basis 等后续
  source，必须：人工批准独立 Research Budget + 优先级 + 明确失败终点 + 独立
  prereg；本 Guide 默认不授权。
* Research 不得修改 P5；P5 不得成为 Research 的隐式依赖（互相隔离）。

---

## 6. Production / P5 Track

* P5 独立运行：每日一次正式只读日检（`pilot_soak_daily_check.py`），独立
  verifier，独立 evidence，独立 commit；不提前生成、不回填、不改 day-0。
* Research 任何阶段不得修改 P5 runner / evidence / failure criteria。
* P5 PASS 不代表 Candidate 存在，也不绕过 CERTIFIED_CANDIDATE。
* Production 其余 Gate（R4–R7、REAL_TRADING_ELIGIBLE）只在 Candidate 存在后
  按既有 contract 打开。

---

## 7. Candidate Track

```text
NO_CERTIFIED_CANDIDATE
  → Research produces preregistered eligible result（Research Gate PASS）
  → Robustness（prereg 冻结契约）
  → Replication（独立实现，delta=0）
  → Certification（既有 governance，禁止手工修改）
  → CERTIFIED_CANDIDATE
  → Production Handoff（R4–R7 + readiness 审计）
  → Human Live Authorization
```

* 每步 Gate：Research Gate（n≥50、net>0、CI-low≥22bps，primary only）；
  Robustness（long/short 分解、时间/集中度/成本压力/degraded/uncertainty/
  regime/经济解释）；Replication（逐字段 delta=0）；Certification（既有
  `certify_candidate` / governance）。
* 任一步 FAIL → 该 family `HONESTLY REJECTED / CLOSED`，不降阈、不重跑、
  不挑 cell。

---

## 8. Research Stop Policy（本文件最重要部分）

1. 不复活任何 CLOSED family；不围绕旧结果调参。
2. 不事后调整参数、不改变 primary、不扩大 parameter grid。
3. 不为样本量改变窗口。
4. 不因失败自动寻找新数据源。
5. **不因 BBO 失败无限进入 OI/Basis/Depth/Lead-Lag/其他 source。**
6. 新 Research 必须人工批准；必须独立 preregistration；必须有明确失败终点。
7. Research Budget（默认）：仅授权唯一 BBO Unit；BBO 后默认 `RESEARCH STOP`。
8. 硬 Stop Conditions：DATA_INSUFFICIENT / checksum 不可调和 / fingerprint
   不一致 / prereg 冲突 / verifier 失败 / 需要修改 Gate / 需要新数据源 →
   立即 fail-closed 并报告，不自行绕过。

---

## 9. YAGNI / Scope Firewall（现在不做）

* 不重构架构（“为了未来可能需要”）。
* 不提前开发 Depth / liquidation / cross-venue / news / social / onchain。
* 不做 UI；不做自动 alpha discovery 平台；不做通用数据湖；不做多交易所抽象。
* 不做没有当前 Gate 需求的“基础”设施。
* 仅在真实需求触发（例如 Candidate 出现后 production contract 要求）时再评估。

---

## 10. Major Module Dependency Graph

```text
P5 ────────────────→ P5 completion（M1）

BBO Capability ──→ BBO Prereg ──→ BBO Discovery（M2）
                    │
                    ├── PASS ─→ Robustness ─→ Replication ─→ Certification（M3）
                    │              └──────────────→ CERTIFIED_CANDIDATE
                    └── FAIL ─→ CLOSED ─→ RESEARCH STOP

CERTIFIED_CANDIDATE ─→ Production Handoff（M4）─→ Live Authorization（人工）
```

* 不制造不存在依赖：P5 与 BBO 并行独立；Research 不依赖 P5 PASS；P5 不依赖
  Research；Production Handoff 只依赖 CERTIFIED_CANDIDATE。

---

## 11. Human Approval Gates

以下动作**必须**人工批准：

* 新 Research Family / 新 Research Budget
* 数据下载（BBO 采集）
* prereg / lock
* Discovery（OOS 执行）
* Robustness / Replication / Certification（在 prereg 授权链内按冻结契约
  连续执行，但状态变更需 governance）
* production handoff / R4–R7
* live authorization / trading / sanctioned live drill
* push / PR

---

## 12. Codex Operating Protocol（每次 Major Module）

```text
Read Master Guide
  → Read current repo/evidence
  → Identify current Major Module
  → Use appropriate Superpowers skill
  → Plan
  → Implement only approved scope
  → Test
  → Evidence
  → Frozen Zone check
  → Git diff check
  → Commit
  → Update status
  → Stop at next approval gate
```

---

## 13. Definition of Done

`PROJECT STAGE COMPLETE` 成立当且仅当：

1. **P5**：7×24h 连续 soak 完成，独立 P5 verifier PASS，Post-P5 Production
   Readiness Audit 完成（M1 exit）；
2. **Research 收敛**：BBO Discovery 已决（CLOSED，或 PASS 后 M3 认证链已到
   真实边界），且 Research 按 §8 停止（无未决的开放式 Research）；
3. **Candidate 状态明确**：`CERTIFIED_CANDIDATE = YES`（此时进入 M4）或
   `NONE + RESEARCH_STOP`；
4. **审计通过**：Frozen Zone 0 diff；USER WIP 原样；evidence 完整；verifier
   problems=[]；Git 状态已记录。

未达上述条件前保持 `PROJECT STAGE IN PROGRESS`；任何“MORE RESEARCH REQUIRED”
必须附带人工批准的明确 Research Budget 与 Stop Condition，否则视为违反本 Guide。

---

* 生成方式：Superpowers brainstorming（architectural path）+ 只读仓库审计。
* 自审与仓库一致性验证：见
  `docs/audits/2026-08-29-master-guide-self-audit/self_audit.md`。
* 批准记录：人工批准（2026-08-29T12:19:34Z，git HEAD `45ea84b4cb13bb66d1362c8a29c42b2b9e43e516`）。
* 生效：**APPROVED**；可作为后续执行依据。§11 所列动作（数据下载、prereg、
  Discovery、Robustness/Replication/Certification、production handoff、
  live authorization、push/PR）仍需逐项人工批准。
