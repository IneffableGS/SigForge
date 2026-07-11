# SigForge DataHub 设计（Fincept 式数据平面）

**日期:** 2026-07-11  
**状态:** 已实现（2026-07-11）  
**前置:** FinceptTerminal vs SigForge 对比结论；用户选定方案 3（完整 DataHub）  
**范围:** L1 数据平面 — topic 订阅、飞行中合并、按 kind 分级 TTL、Producer 驱动刷新  
**非目标:** C++/Qt、跨进程总线、WebSocket 长连接、改 L2–L5 决策、并入 Feature Store/Chroma

---

## 1. 背景与动机

SigForge 已有 `MarketDataHub` + 内存 LRU + SQLite TTL（全局 `data_cache_ttl_sec`），上层经 Hub 取数，方向正确。相对 FinceptTerminal DataHub，仍缺：

1. **Topic 订阅** — 细粒度频道，而非每次整包拉 `MarketSnapshot`
2. **飞行中请求合并（一取多订）** — 缓存 miss 时并发调用共用一次外部 fetch
3. **按 kind 分级 TTL** — 盘口短保鲜、宏观长保鲜
4. **Producer 驱动刷新** — 过期/订阅触发专职刷新，再 `publish` 扇出

用户选择 **方案 3**：一次设计完整 DataHub；实现上仍按 3a→3e 分期落地以控风险。

成功标准：

- 同一秒 3 个调用同一 OHLCV → 外部 API **只打 1 次**，meta 含 `coalesced`
- `NEWS` / `ORDERBOOK` 等可配置不同 TTL 且测试可证
- `subscribe(topic)` 在刷新后收到推送
- 现有 hub/snapshot 测试保持绿色；`get_snapshot` 对调用方零改或极少改

---

## 2. 架构

在现有 L1 上演进，**保留** `get_snapshot` / `fetch_kind` 兼容面；内部改为 topic → 缓存 → 合并 → Producer → 广播。

```mermaid
flowchart TB
  subgraph Callers["调用方"]
    CLI["analyze / watch / factor"]
    API["Web / serve"]
    Sub["subscribe(topic)"]
  end

  subgraph Hub["MarketDataHub（DataHub 能力）"]
    Topics["Topic 注册表 + 订阅表"]
    Cache["分级 TTL 缓存<br/>内存 LRU + SQLite"]
    Inflight["InFlightCoalescer"]
    Router["按 topic 路由 Producer"]
  end

  subgraph Producers["Producers"]
    SP["SourceProducer × N"]
  end

  subgraph Sources["现有 DataSource"]
    S["Binance / Fallback / Coinglass / RSS / FRED…"]
  end

  CLI --> Hub
  API --> Hub
  Sub --> Topics
  Topics --> Cache
  Cache -->|miss| Inflight
  Inflight --> Router
  Router --> Producers
  Producers --> Sources
  Producers -->|publish| Topics
  Topics -->|fan-out| Sub
  Cache -->|hit| Callers
```

| 概念 | 落法 |
|------|------|
| Topic | `crypto:{kind}:{symbol}[:{timeframe}][:{limit}]` |
| Producer | 包装现有 `DataSource`；`refresh(topics) → dict[topic, payload]` |
| 一取多订 | 同一 topic 并发 miss → 共用一次 `Producer.refresh` |
| 分级 TTL | `data_cache_ttl_by_kind`；缺省回落 `data_cache_ttl_sec` |
| 兼容层 | `get_snapshot` = 对各 kind `get_or_fetch(topic)` 再组装 |

**明确不做：** 跨进程订阅共享、符号 canonical 转换、WS 推送（可后挂同一 `publish`）、Feature Store/Chroma 并入。

---

## 3. 组件与模块

均位于 `src/sigforge/layer1_data/`。

| 组件 | 文件 | 职责 |
|------|------|------|
| Topic 工具 | `topics.py`（新） | `make_topic(query)` / `parse_topic(topic)`；与 cache key 对齐 |
| Producer 协议 | `producer.py`（新） | `Producer` Protocol；`SourceProducer` 适配 `DataSource` |
| InFlightCoalescer | `coalesce.py`（新） | 按 key 合并并发 await 同一 Future |
| MarketDataCache | `cache.py`（改） | `ttl_for(kind)`；key 使用 topic 字符串 |
| MarketDataHub | `hub.py`（升级） | 主类名 **保持** `MarketDataHub`（文档称 DataHub）；增 subscribe/publish/refresh |
| 注册 | `sources/registry.py`（改） | Source 注册后包一层 SourceProducer；`attach_cache` 注入 TTL map |
| 配置 | `core/config/settings.py` + `config/sigforge.yaml` | `data_cache_ttl_by_kind` |

`DataSource` Protocol **保留**，不强制业务源改写。

---

## 4. Topic 命名

```
crypto:{kind}:{symbol}[:{timeframe}][:{limit}]
```

示例：

- `crypto:ohlcv:BTC/USDT:15m:100`
- `crypto:funding:BTC/USDT`
- `crypto:news:BTC/USDT:10`
- `crypto:social:BTC/USDT`

规则：仅当该 kind 的 `DataQuery` 使用 `timeframe` / `limit` 时写入对应段（与当前 `cache_key(kind, symbol, timeframe, limit)` 语义一致）。

**符号：** topic 内保持调用方传入的 symbol 原样（如 `BTC/USDT`），一期不做交易所 ID 规范化。

---

## 5. 对外 API

```python
# 拉（兼容）
payload, meta = await hub.fetch_kind(DataQuery(...))
snapshot = await hub.get_snapshot(SnapshotQuery(...))

# 订（新增）
hub.subscribe(topic: str, callback)      # sync 或 async
hub.unsubscribe(topic: str, callback)

# 控制 / 测试
await hub.publish(topic, payload, meta=None)  # 写缓存 + 扇出
await hub.refresh(topic)                      # 强制刷新（跳过 TTL 读，仍走 coalescer）
```

`meta` 约定字段：

| 字段 | 类型 | 含义 |
|------|------|------|
| `cache_hit` | bool | 是否缓存命中 |
| `coalesced` | bool | 是否挂上已有飞行中请求 |
| `ttl_sec` | float | 本条实际 TTL |
| `source` | str | 源 id 或 `"cache"` |
| `topic` | str | 规范 topic |
| `latency_ms` | float | 耗时 |

可选 EventBus：保留整包 `EventType.MARKET_DATA`；新增：

```python
EventType.DATA_TOPIC = "data_topic"  # payload: {topic, data, meta}
```

---

## 6. 配置

```yaml
data_cache_ttl_sec: 120
data_cache_ttl_by_kind:
  orderbook: 15
  tick: 15
  funding: 60
  open_interest: 60
  ohlcv: 90
  derivatives: 120
  onchain: 300
  defi: 300
  social: 600
  news: 900
  macro: 3600
```

`SigForgeSettings` 增加 `data_cache_ttl_by_kind: dict[str, float] = {}`。未知 kind → `data_cache_ttl_sec`。

---

## 7. 数据流

### 7.1 拉模式（`fetch_kind`）

1. `topic = make_topic(query)`
2. `cache.get(topic)` 且未过期 → 返回，`cache_hit=True`
3. miss → `coalescer.do(topic)`：
   - 已有飞行中 Future → await，`coalesced=True`
   - 否则 `Producer.refresh([topic])` → `DataSource.fetch` → `cache.set(..., ttl=ttl_for(kind))` → `publish`
4. 返回 `(payload, meta)`

### 7.2 `get_snapshot`

对各所需 kind 构造 topic，`asyncio.gather` 并行 `get_or_fetch`（各 kind 独立合并），再组装 `MarketSnapshot`、`assess_data_quality`、可选发布 `MARKET_DATA`。

### 7.3 订模式（`subscribe`）

1. 登记回调
2. 缓存新鲜 → 立即回调一次（首帧）
3. 否则触发与拉模式相同的 refresh（经 coalescer）
4. 之后每次 `publish(topic)` 扇出所有回调

一期**无**后台定时 tick；刷新由拉 / 订 miss / 显式 `refresh` 驱动。

---

## 8. 错误处理

| 情况 | 行为 |
|------|------|
| 无 Producer/Source | `fetch_kind` 抛 `KeyError`；`get_snapshot` 路径记 `error`/`skipped`（保持现行为） |
| Source/Producer 抛错 | 飞行中 Future 以异常结束，等待方共同失败；**不写缓存** |
| Fallback 降级成功 | 照旧 `degraded` / `fallback_errors`；结果仍缓存 |
| 订阅回调抛错 | 记录日志，不影响其他订阅者与调用方返回值 |
| SQLite 写失败 | 内存缓存仍可用；打 warn |
| `refresh` | 跳过 TTL 读；仍走 coalescer，避免惊群 |

---

## 9. 测试计划

1. **分级 TTL** — 不同 kind 不同 TTL；时间推进后断言命中/未命中
2. **飞行中合并** — 两并发 `fetch_kind`，Source `call_count == 1`，一侧 `coalesced=True`
3. **subscribe 首帧** — 有缓存立即收到；无缓存 refresh 后收到
4. **publish 扇出** — 两订阅者均收到
5. **回调隔离** — 一 cb 抛错，另一仍收到
6. **兼容** — `tests/test_market_data_hub.py` 全绿；snapshot 字段不变
7. **配置** — `data_cache_ttl_by_kind` 经 settings 生效

---

## 10. 实现分期（同一设计内）

| 步 | 内容 | 验证 |
|----|------|------|
| **3a** | `topics.py` + 分级 TTL + Cache API | 单测 TTL |
| **3b** | `InFlightCoalescer` 接入 `fetch_kind` | `call_count==1` |
| **3c** | Producer + SourceProducer + 注册改造 | 路径单测 |
| **3d** | subscribe / publish / `DATA_TOPIC` | 订阅单测 |
| **3e** | `get_snapshot` gather + yaml 默认值 + 文档 | 全量 pytest；手工 analyze/watch |

可一个 PR 串完 3a–3e，或按步拆 PR；行为对外一次交付完整 DataHub。

---

## 11. 风险与边界

- 多 worker uvicorn **不**共享进程内订阅表（与现有 EventBus 相同限制）
- 不把 L2 Feature Store / L6 Chroma 并入本设计
- AGPL Fincept 仅作架构参考，**零代码移植**

---

## 12. 审批记录

| 章节 | 用户确认 |
|------|----------|
| §1 架构 | 2026-07-11 可以 |
| §2 组件与 API | 2026-07-11 可以 |
| §3 数据流 / 错误 / 测试 / 分期 | 2026-07-11 可以 |
