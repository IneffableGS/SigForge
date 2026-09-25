# Research Contract Closure — RG-01..RG-05 (First Alpha Research Unit)

> **Type:** TYPE A/B governance evidence + contract proposal（PROPOSED，未签署）
> **Date (UTC):** 2026-09-17
> **Baseline HEAD:** `e3bf715a25bba1b21e29080193a45e7120312fbc` / master
> **Prior decisions:** RG-01 C1+C2+C4 · RG-02 SOL+BTC+ETH 单元 · RG-03 30D=B ·
> RG-04 CycleLedger ADVANCED + leak 参数 · RG-05 Strict Fixed Grid
> **Status:** PROPOSED — RESEARCH START = BLOCKED / LOCK = NOT CREATED

## 1. Baseline
`e3bf715` / master；QualificationResult→Certification→Candidate→Intent 机制链已实测
（K-QR/K9-QR）；`TESTED_AND_VALIDATED=[]`；无 LOCKED unit；REAL_TRADING_ELIGIBLE=FALSE。

## 2. Scope
一次性收口 RG-01..RG-05 → Search Space / Attempt Space / Multiplicity /
Evaluation Contract / Research Unit Contract / Human Gate Proposal。
不启动 Research、不 LOCK、不产生 Alpha/Candidate、不触碰 Execution/Frozen Zone。

## 3. Existing Human Decisions
RG-01..RG-05（见上）——本文件不得重新讨论。

## 4. Repository Evidence（四级分类）
* E1 canonical：`features.py`、`alpha/dataset.py`（FEATURE_LOOKBACK=20、
  LABEL_THRESHOLD=0.001、horizons {6,12,24}、_TREND 0.02/_VOL 0.035）、
  `layer2_factor/registry.py`（return_1d/7d/30d、volatility_20d、rsi_14、
  ma_dev_20、volume_ratio/volume_change/volume_rank_cs）、`features.py` causal
  primitives（momentum_20/24、rsi_14、donchian 20 shift(1)、funding ±0.0005）、
  `purged_cv.py`、`cycle_boundary.py`（CycleLedger ADVANCED；35d 非身份）、
  `claim_policy.py`（200/3 frozen）、`rolling_window.py`（1H closed + 30D）
* E2 governance：research-audit-protocol（dataset/purge/embargo 冻结与留证）、
  RUAC v1（identity/lock）、qualification-and-planes（B2/B3）、FORBIDDEN-SHORTCUTS
* E3 HISTORICAL_PRECEDENT：Exp1/1B（1H 6y、L∈{6,24,48,96}、H{1,4,12}、14bps、
  calendar OOS ≈7.5mo）、h-xsec（9 cells、r3_window ≈9mo、18.1bps、 Bonferroni
  0.05/N 文档语句）、R3/R4/6H/OFLOW/FUNDREV/VOLX/LIQX/XSEC closures
* E4：注释/命名（辅助）

## 5. C1 Search Space（Recommended Fixed Grid）
| Construction | Feature | 参数 | 方向语义 | Evidence |
|---|---|---|---|---|
| MOM-5 | momentum_5 | 5×1h | sign | E1 canonical |
| MOM-20 | momentum_20 | 20×1h | sign | E1 canonical |
| MOM-24 | momentum_24 | 24×1h | sign | E1 canonical；**仅 H∈{6,24}**（H12 与 Exp1 已关闭 cell 完全相同 → revival 剔除） |
| RET-7D | return_7d(168×1h) | 7d | sign | E1 canonical |
| RSI-14-MR | rsi_14 | 14, 阈值 30/70 | band | E1 canonical |
| MADEV-20 | ma_dev_20 | 20 | sign | E1 canonical |
| DON-20 | donchian prior 20 | 20, shift(1) | breakout | E1 canonical |
排除：return_30d（需 60D basis，与 30D 不兼容→OPEN）；volume 组合语义
（需 Human 定义组合规则→OPEN）；Exp1/1B 参数集（CLOSED triple 禁复活）。
R1–R5 分类：H={6,12,24}≠已关闭 H{1,4,12}，仍须 preregistration 时分类确认。

## 6. C2 Search Space（Recommended Fixed Grid）
| Construction | Feature | 参数 | 方向语义 | Evidence |
|---|---|---|---|---|
| VOLF-MOM-20-HIGH / LOW | volatility_20 vs 0.035 | canonical 阈值 | mom_20 sign | E1 canonical |
| VOLF-DON-20-HIGH / LOW | donchian 20 + vol filter | 0.035 | breakout | E1 canonical |
无 ATR/vol-of-vol/percentile 原语（不存在→不列入）；H-VOLX（横截面 vol 反转）
= CLOSED 边界：C2 构造须为非横截面、非反转 triple。

## 7. C4 Search Space（Recommended Fixed Grid）
| Construction | Feature | 参数 | 方向语义 | Evidence |
|---|---|---|---|---|
| RGMOM-1-TRENDING | RGMOM-1（trending 门控 momentum_20） | 0.02/0.035 | sign | E1 canonical |
| VOLREG-MOM-20 | high_volatility(0.035) 门控 momentum_20 | 0.035 | sign | E1 canonical（新构造） |
Exp1 4H regime-gated 无增益结论 = HISTORICAL evidence（不同 H/参数/框架），非当前关闭族。

## 8. Attempt Identity（RG-05 已实现）
`asset × family × feature_set × parameterization × transformation ×
conditioning × label_horizon × dataset 实例`，绑定 unit/contract/spec/admission sha；
`attempt_id = SHA256(canonical payload)`；status 不入指纹。
非 attempt 维：OOS geometry、cost、purge/embargo/step/min_train、ClaimPolicy、dataset 指纹本身。

## 9. Attempt Enumeration
由 `application/attempt_enumeration.py` 对声明 cells 笛卡尔枚举；INCOMPLETE→BLOCKED；
重复 id 拒绝；绑定 unit/spec/admission/dataset。本文 §5–7 = 声明 cells 的权威定义。

## 10. Attempt Count
C1 = 7 × 3 assets × 3 horizons = **63**
C2 = 4 × 3 × 3 = **36**
C4 = 2 × 3 × 3 = **18**
**TOTAL = 117 attempts**（bounded alternatives：conservative = C1 核心四构造
{MOM-20,MOM-24,RSI-14,DON-20} → 36，TOTAL = **72**）

## 11. Multiplicity Method Analysis（RECOMMENDATION ≠ HUMAN DECISION）
| 方法 | 效果 | 保守性 | 适配 finite grid | 适配 discovery | 实现/审计 | Qualification 兼容 |
|---|---|---|---|---|---|---|
| Bonferroni 0.05/117 | FWER 最严 | 最保守 | ✅ | 弱（发现少） | 最低 | ✅（PASS 门槛抬高） |
| Holm step-down | FWER，一致优于 Bonferroni | 保守 | ✅ | 中 | 低 | ✅ |
| BH/FDR | 控制 FDR 非xFWER | 宽松 | ✅ | 强 | 中 | ◐（语义需 Gate 定义） |
**RECOMMENDED = Holm（family-wise，Research-Unit scope）**：有限固定 grid 下
一致优于 Bonferroni、程序可审计、与 QualificationResult criterion 布尔消费兼容。
`MULTIPLICITY_CORRECTION_METHOD` 保持 **OPEN** 直至签署。
SCOPE 推荐 = **Research-Unit-wise**（117 cells 一个 correction family；
asset/horizon 已作为枚举 cell 维度，不再单独分族）。

## 12. Multiplicity Scope
见 §11（unit-wise）；asset-wise/horizon-wise 会低估检验数且与 RG-02/RG-04
"asset/horizon=独立 cell 维度"矛盾。

## 13. Dataset Contract
1H closed（SOL/BTC/ETH 6y，quality PASS）+ Historical Rolling-30D（B 模式）；
dataset fingerprint 于 LOCK 前钉死；研究期间禁止更换（research-audit-protocol:45-47）。

## 14. OOS Contract
CycleLedger ADVANCED 边界（OOS identity）+ point-level：purge=horizon、
embargo=0.02、step=6、min_train=60；35d legacy 不作为身份；ClaimPolicy 200/3
= claim acceptance threshold（≠ OOS definition）。

## 15. Cost Contract
Research cost = **14bps RT（fee 5 + slippage 2 ×2）+ realized funding**
（Exp1/1B preregistration 先例，E2/E3）；不混入 Mainnet execution cost；
Certification 平面 22bps/n≥50/net>0 不变。

## 16. Research Unit Contract
身份 = hypothesis families(C1+C2+C4) + factor 集合 + dataset 边界/指纹 +
evaluation contract + search space/attempt 枚举 + multiplicity 计划；
顺序 = admission → preregistration → Human Gate（签署本 contract）→
dataset fingerprint → LOCK → research → ClaimVerdict → QualificationResult →
CertificationDecision。

## 17. Human Gate Matrix
| Decision | Status | Recommended |
|---|---|---|
| RG-01..RG-05 | CLOSED | C1+C2+C4 / SOL+BTC+ETH / 30D=B / CycleLedger+leak 先例 / strict grid |
| C1/C2/C4 Grid | OPEN→本文件推荐 | §5–7 |
| Attempt Identity | IMPLEMENTED | confirm |
| Multiplicity Method | OPEN | Holm unit-wise（推荐） |
| Multiplicity Scope | OPEN | unit-wise（推荐） |
| Cost | repository-derived | 14bps+funding（研究口径） |

## 18. Recommended Final Contract
§5–7 grids + §10 count(117 或 conservative 72) + §11 Holm/unit-wise（推荐）
+ §13–16 contracts；全部经一次性 Human Gate 签署后生效。

## 19. Remaining OPEN decisions
① Grid 方案（117 full vs 72 conservative，或 Human 修订）
② Multiplicity method（推荐 Holm/unit-wise，需签署）
③ C1 volume 组合语义（OPEN，本轮未定义）
④ return_30d 长基础扩展（OPEN，需更长 dataset 决策）

## 20. Research Start status
BLOCKED（待：本 Gate 签署 → attempt/multiplicity mechanism 已实现但 LOCK 未建 →
preregistration 冻结 → dataset 指纹 pin → LOCK → 执行）

## 21. LOCK status
NOT CREATED（identity_sha256/lock_sha256 未生成；H-BBO-CD 亦未 LOCK）

## 22. Integrity verification
e3bf715 / master 未变；RG-05 机制回归 56 passed；Frozen Zone diff=0；
governance checks PASS（governance_state PENDING 仅因既有 P5）。
