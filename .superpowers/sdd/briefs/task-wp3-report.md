# Task WP3 Report — EventStore 演进

## Status

`DONE_WITH_CONCERNS`

## Implementation

- `SQLiteEventStore.append` 兼容 `Event | EventEnvelope`，旧 EventBus 调用保持不变。
- 新增可空 Envelope 列及启动时旧库增量迁移；兼容列继续写入。
- Envelope 按 `(aggregate_type, aggregate_id)` 分配严格递增 sequence；非下一序号拒绝。
- 重复 `event_id` 幂等忽略；同聚合 sequence 由事务和唯一索引保护。
- 新增 `last_sequence`；`by_trace` 同时查询 `trace_id` 与 `correlation_id`。

## TDD Evidence

### RED

```text
python -m pytest tests/test_event_store_envelope.py -v
4 failed
- EventEnvelope 缺少旧 append 所需 trace_id
- SQLiteEventStore 缺少 last_sequence
```

```text
python -m pytest tests/test_event_store_envelope.py::test_append_rejects_non_next_sequence -v
1 failed: DID NOT RAISE ValueError
```

### GREEN

```text
python -m pytest tests/test_event_store_envelope.py tests/test_event_store.py tests/test_event_bus.py::test_publish_persists_and_replays -v
9 passed in 0.50s
```

## Verification

- `git diff --check`：通过。
- `python -m compileall -q src/sigforge/persistence/event_store.py`：通过。
- 全量 `python -m pytest`：`786 passed, 6 failed, 3 skipped`。
- 6 项失败均不涉及本次修改文件：1 项 memory fallback 属性、1 项 CCXT 数据获取、4 项本机 OpenTelemetry/Chroma 依赖缺失。

## Self-review

- 范围仅限 EventStore、Envelope Store 测试和本报告；未实现 Registry、CommandBus、Bus 协议、ReplayEngine 或 Policy 接线。
- 旧库迁移先补列再建索引，避免旧 schema 初始化失败。
- append-only 语义保留，无 UPDATE/DELETE；重复 ID 在 sequence 分配前短路。
- 指定 WP3 回归全部通过；全量套件存在上述非 WP3 失败，因此标记 concern。

## Commit

`feat(m2-events): evolve EventStore for EventEnvelope sequence (WP3)`
