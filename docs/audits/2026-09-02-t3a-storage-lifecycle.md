# T3-A — Storage Lifecycle & Capacity Observability（Evidence）

> Date: 2026-09-02 · HEAD: `ed9d4ed` → T3-A commit
> Scope：非 Frozen SQLite store 分类/lifecycle registry + 容量观测 + archive-and-trim；
> 不触碰 layer5 / live_preflight / P5 / safety。

## 1. Store Census（真实代码，非文档）

factory 创建的 data-dir stores：`sigforge.db`（execution truth）、`sigforge_events.db`、
`sigforge_market_cache.db`、`sigforge_forecasts.db`、`sigforge_evaluation.db`、
`sigforge_decision_ledger.db`；layer5 pipeline 另建 `submission_ledger.db`；research
`regime_labels.db`（cli alpha）。

## 2. Registry（STORAGE_REGISTRY，persistence/storage_lifecycle.py）

| Store | 类别 | 治理 | 策略 |
| --- | --- | --- | --- |
| decision_ledger | UNBOUNDED_APPEND | ✅ | archive→trim 365d + 按店 VACUUM |
| evaluation | UNBOUNDED_APPEND | ✅ | archive→trim 365d + 按店 VACUUM |
| market_cache | BOUNDED_CACHE | ✅ | 仅删 expired（cache 语义） |
| execution_truth（sigforge.db） | EXECUTION_TRUTH | ❌ | 需 reconciliation-converged archive 语义 = Frozen/Human Gate |
| submission_ledger | EXECUTION_TRUTH | ❌ | layer5 Frozen；UNKNOWN 须存活至 reconciliation |
| event_store | REPLAY_SOURCE | ❌ | replay 读 live store；trim 会破坏长窗 replay（需 replay-archive 支持） |
| forecasts | UNBOUNDED_APPEND | ❌ | schema/consumer 未映射（EVIDENCE MISSING） |
| regime_labels | HISTORICAL_EVIDENCE | ❌ | 历史 evidence immutable（AR-01 OQ2）；未来 archive-only |

## 3. Mechanism（fail-safe）

- `archive_and_trim`：同一事务内 archive（schema-generic 行拷贝到 archive db）→ DELETE；
  任何异常 rollback + raise——**archive 失败绝不删 live 行**（测试锁定）。
- `trim_market_cache_expired`：仅删 `expires_at < now`（cache 语义）。
- `run_storage_maintenance`：per-store 隔离（单店错误记录不中断其余）；非治理店 skipped+reason。
- VACUUM **非统一强制**：仅 decision/evaluation 按策略在 trim 后执行；失败仅跳过（不删数据）。

## 4. Observability

`storage_snapshot(data_dir)`：db/wal/shm bytes + row_count（决策/评估/事件/缓存等表计数）。
CLI：`scripts/storage_lifecycle.py report|maintenance`。

## 5. Tests

`tests/test_storage_lifecycle.py` 6 passed：registry 治理集、snapshot size/row、archive→trim
keep-recent、**archive 失败零删除**、market_cache 仅 expired、maintenance per-store 隔离。

## 6. Boundary

layer5_execution / live_preflight / P5 / config / governance.yaml：**0 diff**；未改
safety/Gate/threshold；未新增 flag；test_wave2a 未改；USER WIP 未动。
