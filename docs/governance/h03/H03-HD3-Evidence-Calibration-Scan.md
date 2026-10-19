# H03 HD-3 Evidence Calibration Scan

> Scan only. NOT a Decision. NOT a Recommendation. No winner. HD-3 only.

> Baseline: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e. Evidence from live repo scan this run.
# PART 1 - Current Identity Usage
[FACT] family_id: futures_research_identity.py:66,157,180 hypothesis_family_id plus factor_family_ids. research_unit.py carries hypothesis_ref plus identity fingerprints. No market inside family field in contracts.
[FACT] unit_id: research_unit.py:30 research_unit_ref; evidence_identity.py:31 research_unit_ref; candidate.py:24 research_unit_ref. All three share the same ref string.
[FACT] run-evidence-lock: h03_event_claim.py:187,196,201,226 research_run_id plus lock_sha256 passthrough; :372-373 identity and lock sha fields populated. evidence_identity.py:27,32,47,51 same split keys.
[FACT] bare H03: hypothesis_registry.py:81 family entry. h03_event_claim.py:60 HYPOTHESIS_ID H03 plus :61 RESEARCH_UNIT_REF H03-direct-no-unit. Foundation runs carry H03 in manifests, mappings, no_unit_lock files. Repo-wide H03 refs include config research requirements plus reconstruction docs.
[UNKNOWN] Full bare-H03 occurrence list not enumerated here; counts above are sampled, not exhaustive.
# PART 2 - Schema and Contract Reality
[FACT] Tier1 data_universe market-venue-symbols human-required per Schema. Tier2 scope plus identity_sha256 plus lock_sha256 with self-exclusion rules. Tier1 boundary never cited in place of lock identity.
[ASSESSMENT] Current architecture is identity plus scope separation, not compound identity: family carries idea, Tier1 carries market-venue-symbols, lock carries frozen binding. No contract field merges family and market.
# PART 3 - Registry Reality
[FACT] registry-H03 is Trend Following MA Crossover, source ma_crossover, regime trending. Asset-independent family entry, no market in definition.
[ASSESSMENT] Family-unit boundary intact in registry. Conflict is downstream: same bare string reused for BTCSpot runs and freeze text without unit isolation.
# PART 4 - Legacy Reference Impact
- H03 bare: registry plus configs plus reconstruction docs. Use: family lookup and prose. Risk: collision with run and freeze meanings.
- H03-direct-no-unit: h03_event_claim plus foundation run manifests plus mappings plus no_unit_lock files. Use: placeholder unit ref. Risk: fake lock sha in formal qualification field.
- BTCSpot-H03: analytic label only, no machine field. Use: human disambiguation. Risk: none if never hashed.
- SOLFreeze-H03: untracked freeze text. Use: reference-only per HD-2 C. Risk: ancestor claim if cited in machine fields.
# PART 5 - Option Impact Matrix
- Option A compound readable unit id: stability low (label change equals identity change); registry unchanged; retrieval human-friendly; migration rename-heavy; AI scale multiplies label risk.
- Option B stable unit id plus machine scope: stability high (label decoupled from Tier1); registry unchanged; retrieval needs scope-aware lookup; migration annotation-light; AI scale clean with compound lookup.
[ASSESSMENT] No winner stated. Matrix only.
# PART 6 - Human Decision Inputs Needed
1. family naming rule: may family_id contain market, and any grandfathered legacy?
2. unit naming rule: compound readable versus opaque plus scope, plus prefix authority and uniqueness owner?
3. bare H03 lawful usage: allowed sites versus forbidden machine fields, plus legacy annotation wording?
