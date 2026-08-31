# C4 — Production Reproducibility / Data Truth Closure

* 日期：2026-09-01；HEAD `cc77947`（C4 实现）
* 性质：只读 + 新增观测/清单能力；未改 production DB 语义 / Frozen Zone / baseline；未启用 live trading。

## 1. Capabilities

- **C4.1 DB Truth Map**：`src/sigforge/persistence/db_truth.py`（只读分类）+ `scripts/db_truth_map.py` 生成证据 `docs/audits/2026-09-01-db-truth-map.json`（production 11 / test 4 / historical 3 / other 6；泄漏 `_test_governance_*.db` 正确归类为 test）。
- **C4.2 Persistence Consolidation**：census 确认 `persistence/sqlite.connect` 已是共享 helper（row_factory 26→6 处）；无需重构，文档化。
- **C4.3 Production Manifest**：`manifest.py` deterministic `build_run_manifest`（code/config/model/schema sha256、environment、mode、run_id；`reproducible_hash` 仅由确定性字段导出）。
- **C4.4 Reproducibility Contract**：`test_run_manifest` 锁定同输入→同 hash、配置变化→hash 变化、无随机身份。
- **C4.5 Provenance Chain**：`test_c4_provenance_chain` 锁定 data→schema→config/code→evaluation→ledger→telemetry（复用 C3 projection）。
- **C4.6 Isolation**：`test_db_truth` 锁定 production 不含 test DB；泄漏残留记录为 housekeeping。

## 2. 验证

- C4 定向 10 passed；governance 66；architecture_boundary `new_violations=[]`；config/frozen PASS。
- 全量 CI-equivalent regression：4,958 passed / 1 failed（仅 `test_wave2a` pre-existing 857>850）。
