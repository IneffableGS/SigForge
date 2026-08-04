# B1 Exit Gate Report

> **Run:** 2026-08-04T23:34:16.777252+00:00; **Status:** PASS
> **Basis:** ADR-0501 section B1 acceptance (4 frozen criteria); modeled on `scripts/a2_exit_gate.py`.
> **Parity baseline:** `docs/audit/parity_baseline/b1_validation_baseline.json` (I12a, fixed seeds 101/202/505).

## 1. Contract stability (same directive, 3 rounds, batch G1-G3 >= 90%)

- generator_version = `research_agent.rule.v0.1`; seeds = [11, 23, 47]; directive_hash = `a86b8d69e20eb018`
- round seed=11: drafts=8 g1_g3_passed=8 rate=1.0
- round seed=23: drafts=8 g1_g3_passed=8 rate=1.0
- round seed=47: drafts=8 g1_g3_passed=8 rate=1.0
- **Result:** PASS

## 2. Gate soundness (queue only GateStatus=PASS)

- survivors=1 eliminated=1 eliminated_share=0.5
- queue_only_pass = True
- reason_code distribution: {'DEDUP_STRUCTURAL': 1}
- **Result:** PASS

## 3. Human governance invariant (100% creation events from human approval)

- machine_no_ledger_write = True (ledger events after machine batch = 5, builtin-only)
- approved_hypothesis_ids = ['H06']; creation events: [{'hypothesis_id': 'H06', 'author_of_record': 'governor-1', 'event': 'draft_approved'}]
- all_creation_events_human = True
- single REJECTED terminal state kept = True (reason=`low value`)
- whole-batch veto kept = True (reason=`vetoed by pm-9`)
- audit view visible = True
- **Result:** PASS

## 4. Validation zero-change (M1 targeted + I12a parity)

- a2_exit_gate regression: green
- M1 targeted tests: green
- parity cases = 3; diffs = []; parity_ok = True
- approve->validate probe: {'hypothesis_id': 'H06', 'gate_status': 'passed', 'judgment': 'validated', 'ic_mean': 0.08949514306198106}
- **Result:** PASS

## Overall: B1 EXIT GATE: PASS
