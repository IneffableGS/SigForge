# RCS-09 — Prereg Amendment PROPOSAL(H-OI-CASCADE-8H)【PENDING_HUMAN — 非生效文件】

- Date (UTC): 2026-09-24
- 性质:PROPOSAL。本文件不修改 canonical preregistration
  (`docs/research/rcs-01/2026-09-24-h-oi-cascade-8h-preregistration-draft.md`);
  生效前提 = Human Gate 明确批准本 amendment(或其修改版)。

## amendment_id: RCS09-AMEND-001

## reason
RCS-08 实际样本:pooled OOS events W01/W02/W03 = 141/270/272(均 <300);
SOL per-symbol OOS 22–63(<75)。事件率实际 22.3%(先验 25% 温和乐观),
缺口主因 = CHD provider 窗口仅 ≈14.8 个月。300/75 经审计为 DESIGN CHOICE/HEURISTIC
(仓库 canonical 样本惯例为 n≥50,无针对本 hypothesis 的 power 推导)。

## old_minimum
```text
pooled OOS events >= 300
per-symbol OOS events >= 75(3/3 symbols)
evidence grade:单一(无分级)
```

## new_minimum(PROPOSED — 数值由 Human 批准/修改)
```text
pooled OOS events >= 100
per-symbol OOS events >= 50(3/3 symbols 复制要求保留)
block bootstrap 单侧 p < 0.05(block=21 事件,B=2000,seed 固定)不变
evidence grade:降级为 PRELIMINARY_SURVIVOR
  (= RESEARCH_HYPOTHESIS_SURVIVED_PREDEFINED_TEST,非 Certification eligible)
```

## 不变项(全部冻结,任何一项变动即 HYPOTHESIS_CHANGE_REQUIRED → STOP)
```text
unchanged_hypothesis: mechanism = M-CROWD/M-DELEVER;IF ΔOI_8h>0 ∧
  sign(funding)≠sign(price_ret_8h) THEN 24h return direction = -sign(funding)
unchanged_event_definition: ΔOI_8h>0 ∧ sign(funding_8h)≠sign(price_ret_8h)
unchanged_outcome: 24h perp return − 14bps RT − realized funding
unchanged_cost_model: 14bps RT + realized funding
unchanged_PT: received_time <= entry_time(严格;不换 exchange_timestamp)
unchanged_leakage_rules: leakage-audit fail-closed
unchanged_symbols: BTCUSDT/ETHUSDT/SOLUSDT(3/3 复制保留)
unchanged_provider: CryptoHFTData(本 amendment 不切换 provider)
unchanged_split: 时间 70/30 + 7d embargo(或 Human 决定的等价 OOS 定义,见 GAP RECORD)
```

## 统计代价(与批准相关的已知事实)
```text
MDE: n=100 → ≈0.165σ(n=300 → ≈0.095σ);CI 变宽;
false-positive 率不变(α/multiplicity 不变);evidence 等级下降,
不得进入 Certification(22bps/n>=50/net>0 plane 不变)。
```

## effective_before_research_run: true
## post_hoc_statement: 修改发生在任何 outcome 计算之前(RCS-08 未计算 24h returns);
  但"Run 前修改"不自动使修改科学合理 —— rationale 与批准权在 Human。

## 生效条件
1. Human 批准本 amendment(可修改数值);
2. (可选)Human 依据 GAP RECORD 澄清 OOS 定义语义;
3. 批准后:prereg canonical 文件以 amendment v2 更新 → re-admission 检查
   (check_closed_revival)→ LOCK Gate → Research Run。
