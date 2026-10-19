# Engineering Assessment (DRAFT — NOT APPROVED)

Dependency layers: market-profile/research-unit-binding (leaf) -> entry/H03 pipeline/statistical inference -> coordinator/confidence/economics -> canonical submission/authorized intent/authority gate -> readiness assembler/producers.

Contract touchpoints: research_unit_resolver (delegate), production_strategy_decision/authority (coordinator imports produce_canonical_strategy_decision_from_evidence, ABSENT in ecb6884 baseline -> collection error evidence), statistical_contract, qualification/certification producers.

Test matrix (carrier, PYTHONPATH=carrier src, pytest -p no:cacheprovider): test_research_market_data_path 7 passed/2 failed (test_2 futures source, test_7 source-conflict no-raise — internal impl/test divergence); test_l2_research_unit_binding + test_coordinator_idempotency ERROR on collection (ImportError produce_canonical_strategy_decision_from_evidence). No fix applied (preservation task, not repair).

Maturity: research_market/binding/H03-inference implemented; coordinator partially (imports missing symbol); 41 tests unverified except 3 sampled; release(proof) semantics NOT approved.

Mainline overlap: resolve_research_requirement dual requirement_id semantics (remote RE reference-model vs WIP caller-naming + market/lock triple); ResearchIntent +3 fields WIP-only; fetch_bars/persist_dataset/build_entry_run +market param WIP-only. Three-way merge would conflict semantically.
