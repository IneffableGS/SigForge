# RCS-10 — Prereg Amendment Record(RCS09-AMEND-001 applied)

- Date (UTC): 2026-09-24
- Canonical file: `docs/research/rcs-01/2026-09-24-h-oi-cascade-8h-preregistration-draft.md`(v1 → v2)
- Authorization: Human directive RCS-10(2026-09-24);Gate §10.4 APPROVED
- PT_SEMANTICS = CONDITIONAL_PASS(见 resolution report;官方文档 "collector clock, ns")

## old → new(仅以下两项变更,hypothesis/mechanism/事件/outcome/cost/horizon/PT/leakage/symbols 零修改)

```text
old_minimum:   pooled OOS n>=300 且每 symbol n>=75;不足 → INCONCLUSIVE
new_minimum:   pooled OOS n>=100 且每 symbol n>=50 且 3/3 symbols 复制;不足 → INCONCLUSIVE
evidence_grade: 无分级 → PRELIMINARY_SURVIVOR(非 Certification eligible;
               22bps/n>=50/net>0 Certification plane 不变)
```

## Why valid
```text
1. 修改发生在任何 outcome 计算之前(RCS-08 未计算 24h returns)— 非 post-hoc;
2. 300/75 为 DESIGN CHOICE/HEURISTIC(仓库无 power 推导);n>=50 与 Certification
   plane 样本惯例对齐;
3. 统计代价已披露:MDE 0.165σ(n=100)vs 0.095σ(n=300);CI 变宽;
4. evidence grade 显式降级,不冒充更高等级证据;
5. 事件定义/outcome/PT/leakage/replication(3/3)零修改。
```

## Dataset binding
```text
dataset_fingerprint = 097d9be455d54d599a0e1d42c2a899da885001fd8d134a32a9f3f1a537fcf212
acquisition_cutoff  = 2026-09-24T12:38:10Z
RESEARCH_PRIMARY_WINDOW = 2025-07-01 → cutoff(W02/W03 均满足 new minimum)
```

## Re-admission
```text
语义 re-admission:PASS(与 H-OI-8H/H-XSEC/RC-01/RC-03 closed scope 均不同构造;
  见 prereg §4 Closed-Revival Statement)
机器 check_closed_revival:DEFERRED 至 Research Unit admission
  (需 admission artifact,尚未产生;将在 LOCK/RCS-09 阶段执行)
```

## Qualification(按 v2 minimum)
```text
W02(2025-07-01→cutoff): pooled OOS 270>=100 PASS;per-sym 101/106/63>=50 PASS;3/3 PASS
W03(2025-06-28→cutoff): pooled OOS 272>=100 PASS;per-sym 102/107/63>=50 PASS;3/3 PASS
W01(2026-01→cutoff): pooled 141>=100 但 per-sym SOL 22<50 → per-symbol FAIL
→ RESEARCH_PRIMARY_WINDOW 满足 new minimum;LOCK_READY=TRUE(评估)
```
