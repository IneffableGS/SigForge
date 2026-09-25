# RCS-11 — Research Unit Admission + LOCK Execution Report

- Date (UTC): 2026-09-24
- HEAD: `e458222b…`(master, ahead 3;worktree 269 = 49 mod / 220 untracked;本轮 created 3 + modified prereg(上轮) — 本轮新增 3:preregistration_v2.json / admission.json / research_unit_lock.json + 本报告)
- Gate: §10.4 APPROVED;RCS09-AMEND-001 已实施(prereg v2)

## 1. Admission

```text
verdict            = PASS_WITH_RECORDED_GAP
artifact           = docs/research/rcs-11/admission.json(ru-admission-v1)
research_unit_id   = H-OI-CASCADE-8H-SOL-BTC-ETH
绑定               = hypothesis H-OI-CASCADE-8H / prereg v2(fingerprint 70f7bd0c…d8f3)
                     / amendment RCS09-AMEND-001 / dataset 097d9be4…f212
                     / cutoff 2026-09-24T12:38:10Z / primary W02 / min 100-50
                     / PT received_time<=entry / leakage PASS / outcome_computed=NO
GAP_RECORD         = ACKNOWLEDGED(OOS semantics 两义;不阻塞冻结契约)
machine revival    = check_closed_revival ok=True(对照 10 个 closed scope,
                     family×asset×horizon 无命中)
```

## 2. Dataset

```text
dataset_fingerprint = 097d9be455d54d599a0e1d42c2a899da885001fd8d134a32a9f3f1a537fcf212
重算(MATCH)      = sha256(canonical manifest) 逐字节一致
cutoff             = 2026-09-24T12:38:10Z
```

## 3. Prereg

```text
version = v2(RCS09-AMEND-001 已并入 canonical 文件,md sha256 70f7bd0c…d8f3)
minimum = pooled OOS >= 100;per-symbol >= 50;3/3 symbols
evidence = PRELIMINARY_SURVIVOR(非 Certification eligible)
```

## 4. Primary Window / Qualification

```text
PRIMARY = W02:2025-07-01 → 2026-09-24T12:38:10Z
pooled OOS = 270 >= 100 ✓;BTC 101 ✓;ETH 106 ✓;SOL 63 ✓;3/3 replication ✓
→ PRIMARY WINDOW QUALIFICATION = PASS
W01 per-symbol SOL 22 < 50 → 不得作为 primary(未选用)
```

## 5. PT / Leakage

```text
PT = CONDITIONAL_PASS;received_time <= entry_time( collector clock,ns —— 官方文档)
Leakage = PASS(0 violations)
```

## 6. LOCK EXECUTED

```text
artifact          = docs/research/rcs-11/research_unit_lock.json(ru-lock-v1)
identity_sha256   = 49f0a11e9384c268240cbea5c49c77b03528934d52b6b2c8632afcd15f7a8aa4
lock_sha256       = 3378ff56381c02ff70b639da8cff8ed88b4e791a05b1fe8633ed3e530d33bec2
绑定              = prereg fingerprint / dataset fingerprint / cutoff / W02 /
                    minimum 100-50 / PT / leakage / evaluation contract / 3 symbols
机制              = canonical RUAC serialization(sort_keys, tight separators,
                    ensure_ascii=False, SHA-256, lock_sha256 self-excluding)
                    —— 与 RG-05v2 canonical LOCK 同一机制(RG-05v2 先例)
重读验证          = PASS(hash 重算一致 + 全字段一致)
```

## 7. Verification

```text
pytest tests/test_rg05_attempt_governance.py tests/test_holm.py -q → 48 passed
Frozen Zone violations = NONE(6 路径逐一检查)
dataset fingerprint 重算 = MATCH
LOCK re-read = PASS
```

## 8. Final State

```text
RCS-11 = COMPLETED
RESEARCH_UNIT_ADMISSION = PASS_WITH_RECORDED_GAP
PREREG = v2(AMEND-001)
DATASET_FINGERPRINT = 097d9be4…f212
PRIMARY = W02
QUALIFICATION = PASS
PT = CONDITIONAL_PASS
LEAKAGE = PASS
LOCK = EXECUTED(research_unit_lock.json)
RESEARCH_RUN = NOT RUN
CANDIDATE = NONE
CERTIFICATION = NOT RUN
PRODUCTION = UNCHANGED
FROZEN_ZONE = ZERO-DIFF
GIT = NO COMMIT / NO PUSH
NEXT GATE = Human Gate for Research Run
```

## 9. CLAIM → EVIDENCE

| Claim | Evidence | Status |
|---|---|---|
| Amendment approved & applied | prereg v2 + amendment record | FACT |
| prereg fingerprint | 70f7bd0c…d8f3(preregistration_v2.json) | FACT |
| Dataset fingerprint | 重算 MATCH | FACT |
| Qualification W02 | counts artifact(270/101/106/63) | FACT |
| Revival check | machine ok=True | FACT |
| LOCK executed | research_unit_lock.json(lock_sha256 3378ff56…) | FACT |
| Outcome before amendment = none | rcs-08 leakage-audit(computed=NO) | FACT |
| Research Run | 无 | NOT RUN |
| Production/FZ | git | UNCHANGED |
