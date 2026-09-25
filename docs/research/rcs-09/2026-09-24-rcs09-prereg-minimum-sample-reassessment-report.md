# RCS-09 — Prereg Minimum Sample Reassessment Report

- Date (UTC): 2026-09-24
- HEAD: `e458222b…`(master, ahead 3;Frozen Zone diff=0;本轮写入 = 本报告 + amendment proposal,零代码/零 Run/零 LOCK)
- 授权:指令 §1(READ/ANALYZE/DESIGN/PROPOSE;不得直接修改 prereg)

## 1. RCS-08 当前事实(全部 FACT,引自 canonical artifacts)

```text
dataset_fingerprint = 097d9be455d54d599a0e1d42c2a899da885001fd8d134a32a9f3f1a537fcf212
cutoff              = 2026-09-24T12:38:10Z
raw rows            = BTC 131,028 / ETH 131,028 / SOL 130,548(cutoff 后,5-min cadence,0 dup,0 null)
PT delay            = p50 ≈41.2h(min 232s;CHD 归档 received_time 滞后,已严格执行 PT policy)
leakage audit       = PASS(0 violations)
实际事件计数(PT-eligible,事件定义未动):
  W01(2026-01→cutoff): pooled 542, OOS 141, per-sym OOS 57/62/22
  W02(2025-07→cutoff): pooled 907, OOS 270, per-sym OOS 101/106/63
  W03(2025-06-28→cutoff): pooled 910, OOS 272, per-sym OOS 102/107/63
实际事件率          = 22.3%(W01 22.6% / W02 22.4% / W03 22.3%;per-symbol 23.5/23.8/19.5%)
```

## 2. OOS 定义(含 GAP RECORD)

prereg draft 冻结条款:`70% IS / 30% OOS(时间)+ 7 天 embargo;OOS 为唯一 confirmatory`。

```text
GAP RECORD(不静默修复,提交 Human):
  prereg 未区分两种 OOS 语义:
  (a) preregistered internal holdout(数据在规则冻结后取得,70/30 为冻结的内部划分);
  (b) rule-freeze-point OOS(规则冻结后新到达的数据)。
  本 Unit 的数据整体在 prereg 冻结之后取得 → (a) 与 (b) 在本研究中实际重合,
  但语义上应由 Human 明确,避免未来数据到达后混淆。
```

## 3. PT 定义

PT = information availability time;规则 = `received_time <= entry_time`(双时间语义保持:
exchange_timestamp ≠ received_time)。RCS-08 实测 p50 delay ≈41.2h 为数据现实约束,
**不得为增加 n 而放宽**(若放宽为 exchange_timestamp 判据,事件数会增加——禁止)。

## 4. n=300/75 的来源审计

```text
CLAIM: pooled OOS>=300 / per-symbol OOS>=75 是统计必要条件
REALITY: DESIGN CHOICE / HEURISTIC
EVIDENCE: 300/75 仅出现在 H-OI-CASCADE-8H prereg 草案与 RCS-05 契约(本线起草时设定);
  仓库 canonical 最低样本 = n>=50(Certification plane:22bps/n>=50/net>0,冻结);
  仓库内不存在针对 H-OI-CASCADE-8H 的 power analysis 推导出 300/75。
结论:300/75 = 设计选择(与 n>=50 文化对齐的保守加成),不是客观科学常数。
```

## 5. 事件率:预期 25% vs 实际 22.3%

```text
分解(实际):P(ΔOI>0)=0.496(≈先验 0.5 ✓);
            P(sign(funding)≠sign(price_ret) | ΔOI>0)=0.45(先验假设 0.5,略高估)
→ prior 温和乐观,非结构性偏差;事件定义未被修改。
缺口主因不是事件率,而是 W02 窗口仅 14.8 个月(OOS≈4.4mo)。
```

## 6. 降低 minimum 的统计代价(框架,σ=UNKNOWN 直至 Research Run)

```text
MDE(单侧 α=0.05, block bootstrap)≈ 1.645σ/√n:
  n=300 → 0.095σ;150 → 0.134σ;100 → 0.165σ;75 → 0.190σ;50 → 0.233σ
95% CI 半宽 ≈ 1.96σ/√n(n=300:0.113σ → n=100:0.196σ)
结论:降低 n 不改变 false-positive 率(α/multiplicity 不变),
  代价 = 估计精度下降、replication 噪声上升、证据等级下降。
σ 无法在 Run 前测得(OUTCOME 未计算)→ 具体以 bps 计的把握度 = UNKNOWN。
```

## 7. Per-symbol replication 影响

SOL per-symbol OOS 在 W01/W02/W03 均为 22–63(<75)。若按 Option B 放宽至 ≥50:
SOL 在 W02/W03 达标(63),W01 仍不足(22)。3/3 符号一致性要求保留(不删除 replication)。

## 8. 三个方案(事实与代价,无排名)

### OPTION A — Conservative(维持 300/75)
```text
含义:prereg 不动;等待 forward accumulation。
推算(INFERENCE):W02 OOS 缺口 30 events;当前 ≈0.6 OOS events/日 → ≈50 天后达标。
research readiness = delayed ≈7 周。
```

### OPTION B — Reduced Minimum(需 prereg amendment + Human Gate)
```text
PROPOSED(供 Human 批准/修改/否决):
  pooled OOS >= 100;per-symbol OOS >= 50;3/3 symbols 复制保留;
  block bootstrap p<0.05(单侧)不变;evidence grade 降为 PRELIMINARY_SURVIVOR
  (不得视为 CERTIFICATION_ELIGIBLE,22bps/n>=50 Certification plane 不变)。
rationale:n>=50 与仓库 Certification plane 的样本惯例对齐;MDE 0.165σ(精度代价已知);
  false-positive 率不变;事件率现实(22.3%)下 W02/W03 可执行。
代价:CI 变宽;证据等级低;replication 噪声上升。
```

### OPTION C — Staged Evidence / Early Live Validation(设计,未授权执行)
```text
Stage 1  = 本数据集 qualification(已完成)
Stage 2  = Research Run(需 OPTION B 或 A;evidence grade=PRELIMINARY)
Stage 3  = 受控真实测量(measurement contract 单独立 Gate;
           REAL_MEASUREMENT_AUTHORIZED 与 REAL_TRADING 不由本线改变)
Stage 4  = forward 扩充证据(累积至 300/75 时可按原 prereg 重估)
Stage 5  = Certification(22bps/n>=50/net>0,不变)
硬边界:live 测量结果不得倒灌为 historical OOS evidence;
  live 表现好不得追溯修改 hypothesis。
```

## 9. 决策空间补充事实(Human 须知)

```text
300/75 blocker 仅在 PROVIDER=CryptoHFTData(≈15mo)下存在。
Binance Vision(官方,Binance-native,≈72mo,3/3 symbols)若被选为 provider,
  其事件量级足以满足 300/75(≈22%×3sym×72mo×1095 8h-boundaries 量级,INFERENCE),
  但会改变 prereg 的 research window(近期市场结构 → 长历史)= prereg amendment。
即:OPTIONS 空间还包括
  A′ = provider 切换至 Binance Vision + prereg window amendment(保持 300/75)
  —— 事实记录,非推荐。
```

## 10. 绝对不可修改清单

mechanism / X 定义(ΔOI_8h 符号条件)/ funding 条件 / price-return 条件 / 事件定义 /
holding horizon(24h)/ cost model(14bps)/ funding 处理 / symbol universe /
same-venue policy / PT rule(received_time)/ leakage rules / 22bps Certification plane。

## 11. CLAIM → EVIDENCE Matrix

| Claim | Evidence | Status |
|---|---|---|
| RCS-08 fingerprint/cutoff/counts | dataset_manifest + counts json | FACT |
| 实际事件率 22.3% | is_oi_8h_events.parquet 重算 | FACT |
| 25% prior 系独立性近似 | 事件分解(P(ΔOI>0)=0.496,条件失配 0.45) | FACT |
| 300/75 = heuristic | 仓库检索(仅本线文件)+ 无 power analysis | FACT |
| n 降低的 MDE/CI 代价 | 统计框架(σ=UNKNOWN) | INFERENCE |
| Option A 时延 ≈50 天 | 事件率外推 | INFERENCE |
| 新 minimum 具体数值 | 无 | HUMAN DECISION REQUIRED |

## 12. STOP / Blockers

无新增 blocker。Gate(Data-ACQ)已 APPROVED;本 Sprint 无 Run/LOCK/Candidate。

## 13. Final State

```text
RCS-09 = PREREG_MINIMUM_REASSESSMENT_COMPLETE
LOCK = NOT RUN        ResearchRun = NOT RUN       Candidate = NONE
Certification = NOT RUN   Production = UNCHANGED   FrozenZone = ZERO-DIFF
Human Decision = PENDING_HUMAN(Option A / B / C / A′ 选择 + 具体数值)
```

## 14. Next Legal Action

Human 就 `2026-09-24-rcs09-prereg-amendment-proposal.md` 做出决定:
批准 B(含具体数值)/ 选择 A(等待累积)/ 选择 A′(切换 Binance Vision + window amendment)/
选择 C(设计 staged Gate);决定后进入 prereg amendment → LOCK Gate → Research Run。
