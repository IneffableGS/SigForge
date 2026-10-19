# Adoption Decisions (DRAFT — NOT APPROVED)

1 Market data path: REDESIGN (helpers valuable; CcxtOHLCVSource alignment + conflict semantics undecided).
2 Research unit binding: DEFER (delegates to resolver correctly; triple issuance/ownership needs governance).
3 Dataset/Run provenance: DEFER (tied to market/binding decisions).
4 H03 statistical inference: DEFER (needs statistical-contract owner review; 549 lines unreviewed here).
5 Coordinator: REJECT-as-is/REDESIGN (missing producer symbol; orchestration seam direction needs authority owner).
6 Confidence/economics: DEFER (producers without caller wiring review).
7 Authorized TradeIntent: DEFER (D7-adjacent; needs authorization owner).
8 Authority gate: DEFER (Path-B grant semantics; needs authority owner).
9 Readiness assembler/producers: DEFER (needs small_live_readiness owner).
10 ResearchIntent fields: DEFER (authority contract change).
11 release(proof): REJECT this round (new auth semantics; explicitly forbidden to approve).
12 R1 test suite: DEFER (2F+2E evidence; repair out of scope).
13 Overall strategy: selective REDESIGN track, never whole-merge.
Each: evidence paths in carrier 760ea30; acceptance = owner approval + contract delta + green focused tests.
