# H03 HD-3 Decision Recording v1

> RECORDED. HUMAN APPROVED FOR RECORDING. NOT a DEC. NOT an ADR. Creates no Unit, admission, LOCK, ledger row beyond this recording's own governance effect. No HD-4/HD-5 decided here.

> Baseline: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e. HD-3 only. HD-4/HD-5 explicitly out of scope.

## HD-3 Record

Status: RECORDED

- hd_id: HD-3
- baseline_head: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e
- selected_option: Confirm HD-3.1-HD-3.4 as calibrated
- human_decision:
  1. Family 资产无关，禁止将 asset 编码进入 H03 naming scope.
  2. Unit 使用稳定、唯一的 reference；具体格式/前缀不在本次决定中规定.
  3. Bare H03 仅允许作为 family-level reference，不得进入六类机器字段.
  4. 本决定只约束未来语义，不处置三类 legacy.
  5. 不在本次决定中规定具体格式、前缀、分配 authority、legacy 清理方式.
- rationale: HD-1 Family×Scope 已确定；repo + Schema 证实 family 与 unit scope 分离；unit 没有既定复合格式要求，因此本决定只形式化命名边界、防止 bare H03 多义，并把 legacy 与具体格式/分配问题留给后续治理.
- approver: Lyn
- recorded_at_utc: 2026-10-03T08:51:29Z
- evidence_refs: docs/governance/h03/H03-HD3-Decision-Brief.md; docs/governance/h03/H03-HD3-Naming-Grill-Report.md; docs/governance/h03/H03-HD3-Evidence-Calibration-Scan.md; H03 HD-3 Human decision (HD-3.1-HD-3.4 as calibrated)
- effective_scope: H03 HD-3 naming governance only. 不包含 legacy disposition、admission、LOCK、implementation、HD-4、HD-5.
- follow_up: HD-3 完成 Recording 后进入 HD-4；格式与分配 authority 在下游治理中另行确定.
- outcome_handling: This Human Decision is RECORDED as the authoritative HD-3 naming-governance ruling for its effective scope. Existing RUAC outcome semantics remain unchanged. No legacy artifact is automatically promoted, renamed, inherited, or reclassified by this decision. Any legacy disposition is deferred to HD-4. Any supersession, rejection, deferral, or reopening follows existing RUAC governance semantics and requires a separate authorized Human Decision.

## HD-3 Calibrated Sub-Decisions (for audit traceability; part of this single recorded ruling)

- HD-3.1 Family naming: family 资产无关；禁止将 market/venue/symbol 编码进入 family naming scope. (Implements recorded HD-1 B boundary; does not reopen HD-1.)
- HD-3.2 Unit naming: unit 使用稳定、唯一的 reference；machine scope 以 Tier1 data_universe 为准；unit-id embedding（如有）仅为 retrieval hygiene 而非 identity 本身；具体格式/前缀/分配 authority 不在本次决定中规定.
- HD-3.3 Bare H03 usage: bare H03 仅允许作为 family-level reference（prose 与 registry lookup）；不得进入 unit id、run id、evidence key、lock reference 等机器字段（连同既有 run/manifest/mapping/no_unit_lock 占位含义，共六类机器字段禁入；本决定不逐一重命名既有占位）.
- HD-3.4 Scope boundary: 本决定只约束未来语义；三类 legacy（bare H03 多义、H03-direct-no-unit 占位、SOLFreeze-H03-v1 reference-only）不处置、不重命名、不继承、不重分类；具体格式、前缀、分配 authority、legacy 清理方式 deferred 至 HD-4 及下游治理.

## Recording Provenance

- recorded_at_utc is SYSTEM-GENERATED Formal Recording Time at this file's formal recording landing (UTC canonical format, write-once; no human input; no backfill; not decision/message-arrival/origin time; retries/reprints must not overwrite it).
- No decided_at_utc is written in this HD-3 recording (Timestamp Removal Amendment: REMOVE decided_at_utc, KEEP recorded_at_utc).
- Historical HD-9/HD-1/HD-2 timestamps frozen/unchanged by this recording.
