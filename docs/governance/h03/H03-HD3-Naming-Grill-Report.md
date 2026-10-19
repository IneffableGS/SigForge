# HD-3 Naming Governance Grill Report

> NOT a Decision. NOT a Recommendation. NOT a Ranking. No winner.

> Baseline: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e. Scope HD-3 only. No HD-4/HD-5. No Unit, admission, LOCK, DEC, ADR. Skill grilling applied as written interrogation; facts looked up; decisions left to Human.
# PART 1 - Decision Question
- Family ID naming: may family_id contain market? Under HD-1 Family x Scope the answer constrains registry semantics.
- ResearchUnit ID naming: must unit id embed market-venue-symbol? Compound naming contains retrieval pollution.
- Scope expression: where is scope machine-readable (Tier1 data_universe) versus human label (unit id string)?
- Bare H03 restriction: is bare H03 lawful only as family reference, never as unit, run, or evidence key?
# PART 2 - Hidden Assumptions
[FACT] registry-H03 asset-independent at baseline. [FACT] Two H03-direct-no-unit defaults plus bool-lock gate are known debt. [FACT] Names entering artifacts hash-lock under RUAC s6.
[ASSESSMENT] Assumes naming discipline enforceable, prefix authority assignable, old bare refs annotatable. Each assumption needs a Human owner.
[UNKNOWN] Naming strictness, prefix authority, old bare-ref cleanup scope, registry-H03 fate pending HD-5.
Grill Q1 [FACT-check first]: may family name contain market? Under HD-1 B the family is asset-independent, so market in family contradicts the recorded boundary unless HD-1 is reopened.
Grill Q2: must unit id embed market-venue-symbol? Machine scope lives in Tier1 data_universe; unit id embedding is retrieval hygiene, not identity itself. Decide both layers.
Grill Q3: is bare H03 family-reference-only? If yes, define lawful occurrence sites and forbid all others. If no, define collision rule.
Grill Q4: how do legacy artifacts stay readable without becoming citable as new-unit input? Annotation versus quarantine versus rename.
# PART 3 - Irreversible Consequences
[ASSESSMENT] Names entering artifacts hash-lock. Rename equals new identity per RUAC s6. Alias is not identity: alias aids retrieval, never substitutes lock_sha or identity_sha.
[ASSESSMENT] Legacy cleanup cost: annotation is cheap, quarantine is medium, rename-or-rebuild is full cost. Mixed use without cleanup pollutes retrieval permanently.
# PART 4 - Five-Year Ten-Year Scenario
[ASSESSMENT] Strict compound naming scales to BTC-ETH-SOL Futures-Spot units with one family many units. Loose naming replays one collision per new market. Registry trust compounds or erodes on this choice.
# PART 5 - Human Questions
- May family_id contain market, or does HD-1 B forbid it without reopening HD-1?
- Must unit id embed market-venue-symbol, and is embedding identity or hygiene?
- Is bare H03 family-reference-only, and what are lawful sites?
- Legacy bare refs: annotate, quarantine, or rebuild, and who pays?
# PART 6 - STOP Conditions
- STOP if HEAD drifts, Frozen diff appears, Template filled, DEC/ADR/Unit/admission/LOCK created, HD-4/HD-5 entered, or any HD-3 option filled here. None triggered: grill only.
