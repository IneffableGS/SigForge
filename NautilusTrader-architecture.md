# NautilusTrader Architecture

> Source: nautechsystems/nautilus_trader
> Analyzed: 2026-07-17

---

## Overview

NautilusTrader is a production-grade, Rust-native algorithmic trading engine with Python bindings via PyO3.
It is organized as a Cargo workspace of specialized crates under crates/, each a native Rust library,
optionally exposed to Python as PyO3 extension modules.

The central design principle is **research-to-live semantic parity**: the same strategy code runs
identically in backtesting and live trading. Both modes use the same DataEngine, ExecutionEngine,
Cache, Portfolio, and RiskEngine. The only substitutions are the clock (TestClock vs LiveClock),
data clients (replayed historical data vs live venue feeds), and execution clients (simulated
matching engine vs real venue API).

The threading model is deliberately single-threaded: all core components use Rc<RefCell<T>> and
are !Send. The live trading node runs a 	okio::select! loop that multiplexes data events,
execution events, trading commands, and timers, processing one branch to completion before moving
to the next. This eliminates lock contention entirely.

---

## Architecture

**What it solves**

How to unify event-driven backtesting and live trading in one codebase, guaranteeing behavioral
consistency while maintaining high throughput.

**Why designed this way**

The system is built around a single-threaded tokio event loop combined with a thread-local MessageBus.
All core components (Cache, ExecutionEngine, Portfolio, RiskEngine) use Rc<RefCell<T>>, requiring no
cross-thread synchronization. LiveNode multiplexes via 	okio::select!; a single branch runs to
completion (including inner awaits) before another branch is polled, so RefCell borrows cannot
conflict across .await points.

For backtesting, BacktestEngine reuses the same DataEngine, ExecutionEngine, Portfolio, and
RiskEngine but substitutes a deterministic TestClock, a replay-based data client, and a simulated
matching engine in place of real venue connectivity.

**Strengths**
- Single-threaded lock-free core; extremely low latency
- backtest/live reuse the same component graph; strategy logic needs no modification
- Each crate compiles independently; Python and Rust strategies share the same infrastructure

**Weaknesses**
- Single-threaded model is poorly suited to CPU-intensive parallel computation (e.g., large parameter sweeps)
- Rc/RefCell means components cannot be shared across threads; no easy way to pass Cache to a worker thread
- Complex startup sequencing: data clients must connect before execution clients

**Best suited for**
- Mid-to-low frequency algorithmic trading (tick to minute bars)
- Multi-asset, multi-venue strategies that do not require parallel compute-intensive workloads
- Research-to-production pipelines requiring backtest/live behavioral parity

---

## Module: MessageBus (EventBus)

**Location**: crates/common/src/msgbus/

**What it solves**

System components (Strategy, DataEngine, ExecutionEngine, RiskEngine, Portfolio) need decoupled
communication. Direct cross-references between these components would create circular borrows
and tight coupling.

**Why designed this way**

MessageBus uses 	hread_local! storage so each thread gets its own instance with no locking.
It provides two independent routing paths:

1. **Typed routing** (publish_quote, subscribe_quotes, etc.): Static dispatch for known
   types (QuoteTick, TradeTick, Bar, OrderBookDeltas, OrderEventAny, PositionEvent,
   AccountState). Handlers receive &T directly. No runtime type checking, no cloning for
   Copy types. Internally backed by SmallVec<[TypedHandler; 64]> per type, giving zero
   heap allocation below 64 subscribers. On the hot path this is ~2-10x faster than
   Any-based routing (benchmarks are documented inline in the source).

2. **Any-based routing** (publish_any, subscribe_any): Handlers receive &dyn Any and
   must downcast. Required for Python callbacks and user-defined message types whose types
   are not known at compile time.

The publish functions use a move-out/move-back technique to avoid holding a RefCell borrow
across handler calls, enabling re-entrant publishes (a handler may publish a new message
without deadlocking).

The bus also supports an external egress (MessageBusBacking trait) that bridges messages
to out-of-process systems such as Redis or Kafka.

**Strengths**
- Typed path is 2-10x faster than Any-based on benchmarks; zero heap allocation under 64 subscribers
- Re-entrant publish: a handler may publish without deadlocking
- Three messaging patterns: point-to-point (named endpoint), pub/sub (topic pattern), request/response (correlation ID)
- Python callbacks and Rust closures unified under the same TypedHandler abstraction

**Weaknesses**
- Typed and Any-based routing are completely separate pipelines; mixing them causes silent message loss
- Single-threaded only; cannot broadcast across threads
- Adding a new typed data type requires adding a new 	hread_local handler buffer and new publish/subscribe functions in the core module

**Best suited for**
- High-frequency market data fan-out (quotes, trades, bars)
- Intra-process event notification between decoupled components
- Bridging Python strategy callbacks with Rust engine internals

---

## Module: Message

**Location**: crates/common/src/msgbus/message.rs, crates/common/src/messages/

**What it solves**

Components need a structured, versioned envelope for passing commands and events across
the bus, with enough metadata for routing, correlation, sequencing, and external serialization.

**Why designed this way**

Messages are categorized into three families:

- **Trading commands** (TradingCommand enum): SubmitOrder, ModifyOrder, CancelOrder,
  CancelAllOrders, BatchModifyOrders, BatchCancelOrders, QueryOrder, QueryAccount.
  Each carries a UUID4 command ID and UnixNanos timestamp for idempotency and sequencing.
- **Data commands / responses** (DataCommand, DataResponse): Encapsulate subscribe,
  unsubscribe, and data request flows between strategies and the DataEngine.
- **System messages** (system/): TradingStateChanged, ComponentStateChanged, etc.,
  for control-plane signaling.

BusMessage is the wire envelope on the bus: a topic string (MStr) plus a Bytes payload.
BusPayloadType identifies the encoding format (Arrow, Cap'n Proto, JSON, MessagePack),
allowing external consumers (Event Store, Redis backing) to deserialize correctly without
knowing the original type.

**Strengths**
- UUID4 command IDs enable idempotent replay and deduplication
- UnixNanos timestamps support nanosecond-precision backtest replay
- Message type and serialization format are decoupled; encoding can change without altering the bus contract
- All trading commands travel through the same bus, making interception (by RiskEngine) trivial

**Weaknesses**
- Core command types are fixed in an enum; adding a new command type requires modifying the crates/common crate
- BusMessage payload is opaque Bytes; external consumers must know the payload type to deserialize
- No built-in schema versioning for individual command types (relies on Cap'n Proto schema evolution)

**Best suited for**
- Internal event-driven control flow between engines
- Feeding the Event Store for audit and replay
- Bridging to external message queues (Redis Streams, etc.)

---

## Module: Order

**Location**: crates/model/src/orders/

**What it solves**

A trading system needs to precisely model the full lifecycle of every order type, preventing
invalid state transitions at the type-system level and maintaining a complete, replayable
audit trail.

**Why designed this way**

Every order type is its own struct (MarketOrder, LimitOrder, StopMarketOrder,
StopLimitOrder, MarketIfTouchedOrder, LimitIfTouchedOrder, TrailingStopMarketOrder,
TrailingStopLimitOrder, MarketToLimitOrder). The enum_dispatch macro unifies them
under OrderAny with zero-cost dispatch and no vtable overhead.

State is managed as an event-sourced state machine. Fields are never mutated directly;
instead, each OrderEventAny variant (OrderInitialized, OrderSubmitted, OrderAccepted,
OrderFilled, OrderCanceled, OrderExpired, OrderRejected, OrderTriggered, etc.) is
applied via an pply() method that validates the transition and updates state. An invalid
transition returns an error. The full order history is the sequence of applied events.

Orders are partitioned into three lifecycle zones:
- **LOCAL** (Initialized, Emulated, Released): not yet submitted to any venue
- **OPEN** (Accepted, PartiallyFilled): venue-confirmed active
- **CLOSED** (Filled, Canceled, Rejected, Expired): terminal

Constant arrays (STOP_ORDER_TYPES, LIMIT_ORDER_TYPES, TRIGGERABLE_ORDER_TYPES) let
the matching engine and emulator quickly classify behavior without per-type branching.

**Strengths**
- Compile-time and runtime guarantees against invalid state transitions
- Event sourcing enables full history replay and audit
- enum_dispatch zero-cost polymorphism; no virtual dispatch overhead on hot paths
- Rich order type coverage including trailing stops and conditional triggers

**Weaknesses**
- Adding a new order type requires extending OrderAny and updating all match arms across the codebase
- Event sourcing means rebuilding order state from a long event sequence requires replaying every event
- More code paths than simple field mutation, increasing the surface area for subtle bugs in apply logic

**Best suited for**
- Compliance-critical environments requiring full audit trails
- Strategies using advanced conditional order types not natively supported by all venues
- Backtest scenarios requiring exact order lifecycle replay

---

## Module: Portfolio

**Location**: crates/portfolio/

**What it solves**

Real-time tracking of net positions, account balances, unrealized/realized PnL, and margin
requirements across multiple venues, assets, and currencies.

**Why designed this way**

Portfolio subscribes to PositionEvent (opened/changed/closed) and AccountState from the
message bus. For valuation it also subscribes to market quotes and trades, using a configurable
PriceType (bid/ask/mid/last). Multi-currency positions are converted using exchange rates
pulled from the Cache.

Initial margin and maintenance margin calculations delegate to AccountAny (which knows
whether the account is cash, margin-isolated, or margin-cross). A PortfolioSnapshot is
periodically published to the bus, giving the RiskEngine and strategies a consistent
point-in-time view without holding live references into the Portfolio internals.

Portfolio state is ephemeral in memory; it is reconstructed on restart either from the Cache
database or through venue reconciliation.

**Strengths**
- Event-driven real-time updates; extremely low-latency P&L visibility
- Unified cross-venue, cross-currency view
- Snapshot publication decouples consumers from the live Portfolio object

**Weaknesses**
- Pure in-memory state; must be rebuilt after restart
- Cross-currency valuation accuracy depends on the freshness of FX rates in the Cache
- Margin calculation logic is coupled to the account type hierarchy; extending to a new account model requires changes in multiple places

**Best suited for**
- Real-time PnL and margin monitoring for live trading
- Multi-venue portfolio aggregation
- Risk-engine integration where immediate exposure visibility is critical

---

## Module: Risk

**Location**: crates/risk/

**What it solves**

Pre-trade risk control: intercepting orders before they reach any venue and rejecting those
that violate size, balance, notional, or rate-limit constraints.

**Why designed this way**

RiskEngine sits between strategies and the ExecutionEngine. It subscribes to TradingCommand
on the bus and runs a chain of checks on every command:

1. **Trading state gate**: if TradingState is HALTED, all new orders are denied; if
   REDUCING, only orders that reduce existing exposure are permitted.
2. **Order validation**: price within venue tick/lot constraints, quantity within min/max lot size.
3. **Balance check**: projected account balance post-order vs available margin.
4. **Notional cap**: per-instrument max_notional_per_order limit (configurable as a Decimal).
5. **Rate limiting**: two independent Throttler instances (token-bucket algorithm) govern
   submit and modify command throughput.

Commands that pass all checks are forwarded to the ExecutionEngine. Rejections generate an
OrderDenied event published back to the bus, which the originating strategy receives.

The RiskEngine is stateless per-check: all state (balances, positions, instrument specs)
is read from Cache and Portfolio on every invocation.

**Strengths**
- Stateless per-check design keeps latency deterministically low
- Multi-dimensional limits (quantity, notional, rate) configurable per instrument
- TradingState integration provides an emergency halt mechanism
- Rate limiting protects venue API quotas without strategy-side changes

**Weaknesses**
- No portfolio-level composite risk checks (delta neutrality, cross-asset correlation limits)
- Cache-based balance reads may lag during high-frequency bursts
- Token-bucket rate limiting; no sliding-window or burst-mode algorithms
- Risk config changes require restart; no hot-reload of limits

**Best suited for**
- First-line pre-trade safeguards
- Rate limiting to avoid venue bans
- Emergency kill-switch via TradingState transitions

---

## Module: Execution

**Location**: crates/execution/

**What it solves**

Centralized management of the full order lifecycle: routing commands to the correct venue
client, processing fills, computing position changes, reconciling state after restarts, and
cleaning up stale data.

**Why designed this way**

ExecutionEngine is the hub of the order lifecycle. It receives TradingCommand from the
bus (after RiskEngine approval), routes each command to the matching ExecutionClient by
venue, and receives OrderEventAny back from clients. On each event it:

- Updates the order state in Cache via pply(event)
- Computes position changes (PositionOpened, PositionChanged, PositionClosed)
  using OMS mode: Netting (one net position per instrument) or Hedging (multiple
  positions, each tied to its originating strategy)
- Publishes resulting events back to the bus for strategy consumption

Sub-components:

- **MatchingEngine** (src/matching_engine/): backtest-only; simulates venue order-book
  matching with configurable fill models and latency. Handles limit, stop, market, and
  trailing order types against replayed market data.
- **OrderEmulator** (src/order_emulator/): live-mode local simulation of conditional
  orders (stop, stop-limit, trailing) that the venue does not natively support. Watches
  market data and releases orders to the venue when trigger conditions are met.
- **OrderManager** (src/order_manager/): manages contingency relationships between
  orders (OCO, OUO); when one leg fills or cancels, triggers the linked leg.
- **Reconciliation** (src/reconciliation/): on live startup, fetches bulk order and
  position status reports from the venue, diffs them against the local Cache, and
  generates synthetic events to close any gap. Also runs on a configurable periodic
  interval for continuous inflight and open-order checks.

Maintenance timers (shared dispatcher inside LiveNode) handle position snapshots, closed-order
purges, closed-position purges, and account-event purges on configurable intervals.

**Strengths**
- Single authoritative source of order and position state
- Reconciliation bridges the gap between local state and venue reality after disconnects or restarts
- OrderEmulator allows advanced conditional order types on venues that do not support them natively
- Netting/Hedging dual-mode covers different venue and regulatory conventions

**Weaknesses**
- ExecutionEngine is the most complex single component in the system; it handles many concerns
- Reconciliation requires bulk venue query APIs that may have rate limits or latency
- Simulated MatchingEngine diverges from real venue behavior (queue priority, partial fill logic, fee rounding)
- OrderEmulator adds local state that can desync from venue state if connectivity is lost while a trigger is pending

**Best suited for**
- Multi-venue unified order management with a single consistent view of state
- Live systems that require robust restart-and-recover behavior
- Strategies using conditional order types not natively supported by the target venue

---

## Module: Persistence

**Location**: crates/persistence/, crates/event_store/, crates/infrastructure/

**What it solves**

Three distinct persistence problems: efficient storage and retrieval of historical market data
for research and backtesting; an append-only audit log of everything that happened in a live
session; and durable caching of real-time system state across process restarts.

**Why designed this way**

Three independent persistence layers, each optimized for a different access pattern:

**1. Parquet / Arrow** (crates/persistence/):
Historical market data (QuoteTick, TradeTick, Bar, OrderBookDelta, etc.) is stored in
columnar Parquet files. Apache Arrow schemas are defined precisely for each type, including
precision metadata. Storage backends are abstracted via object_store, supporting local
filesystem, S3, GCS, and Azure Blob. Wrangler APIs return RecordBatch objects directly
usable by Python pandas/polars without conversion.

**2. Event Store** (crates/event_store/):
An embedded append-only event journal, backed by 
edb (an embedded key-value store) or
an in-memory backend for testing. A BusCaptureAdapter subscribes to the message bus and
encodes every trading command, order event, fill report, and account state update into the
journal. Each entry carries a SHA-256 hash for integrity verification. MarkerWriter
records per-stream cursors (data class, instrument, start/end timestamps), enabling gap
detection. The replay subsystem supports tail-replay from a cache snapshot plus journal tail
for fast restarts, and full deterministic replay for incident investigation.

**3. Redis / PostgreSQL** (crates/infrastructure/):
The Cache's optional CacheDatabaseAdapter backend. Redis is used for low-latency
cache persistence (instruments, orders, positions, quotes serialized as MessagePack or JSON).
PostgreSQL is used when relational queries or durable transactional guarantees are needed.
Both backends are feature-gated; the Cache can run purely in-memory with no infrastructure dependency.

**Strengths**
- Parquet columnar format enables fast range scans over large historical datasets; directly integrates with Python analytics
- Event Store append-only design is crash-safe; no in-place mutations means no partial-write corruption
- Cache database backend is pluggable; development uses in-memory, production uses Redis or Postgres
- Cloud storage is transparent via object_store

**Weaknesses**
- Three distinct persistence mechanisms add conceptual complexity and potential data redundancy
- Event Store uses 
edb, an embedded single-process library; cannot share across processes
- High-precision (128-bit) Parquet files are not compatible with standard 64-bit files; requires explicit build flag alignment
- Event Store and Cache both store order/position data; consistency between them is not automatic

**Best suited for**
- Research pipelines requiring fast access to large tick or bar history
- Live production systems requiring crash-recovery and regulatory audit trails
- Institutional deployments needing order records in a relational database

---

## Module: Plugin

**Location**: crates/plugin/

**What it solves**

Allows independently compiled Rust dynamic libraries (cdylib) to be loaded at runtime
into a Nautilus host without recompiling the engine.

**Why designed this way**

The plugin system defines a versioned ABI contract. PluginManifest carries identity metadata
(name, version, abi_version, build ID hash). HostVTable is the function table the host exposes
to the plugin. HostContext is an opaque token the plugin uses to call host services.
The nautilus_plugin! macro generates the standard extern C entry symbol nautilus_plugin_init.

At load time the host checks that abi_version matches NAUTILUS_PLUGIN_ABI_VERSION (currently 1);
a mismatch is a hard rejection. ABI-safe boundary types (BorrowedStr, OwnedBytes, Slice) transfer
data across the cdylib boundary without assuming a shared allocator.

**Strengths**
- True runtime dynamic loading; host never needs recompilation to add a plugin
- Versioned ABI provides a compatibility check at load time
- ABI-safe boundary types prevent cross-library memory management bugs

**Weaknesses**
- ABI version is 1; interface is young and subject to breaking changes
- Dynamic dispatch through HostVTable is slower than static linking
- Debugging across cdylib boundaries is harder than monolithic builds

**Best suited for**
- Third-party vendors shipping closed-source strategies or data connectors
- Enterprise deployments needing hot-pluggable extensions without engine downtime

---

## Module: Scheduler (Clock)

**Location**: crates/common/src/clock.rs, crates/common/src/timer.rs

**What it solves**

Strategy logic contains time-dependent behavior (scheduled events, session open/close,
periodic rebalancing). The scheduler must produce identical event sequences in backtest
and live modes so strategy code is fully portable between environments.

**Why designed this way**

Clock is a trait with two implementations.

TestClock holds a manually advanceable timestamp. Timers are stored in a BTreeMap keyed by
fire time. advance_time(new_nanos) iterates the tree in order and fires all timers whose
deadline has passed, guaranteeing deterministic event ordering. Used in backtest and unit tests.

LiveClock reads from AtomicTime (a global monotonic nanosecond counter). Timers are registered
as tokio tasks; expiry delivers a TimeEvent into the select loop.

Timers are named (Ustr keys), supporting one-shot time-alert and repeating interval modes.
Python Py<PyAny> callbacks and Rust closures are unified under TimeEventCallback.
cancel_callbacks() releases all Python references on component disposal, breaking reference
cycles that Python GC cannot trace through Rust pointers.

**Strengths**
- Identical Clock trait interface; all time-dependent strategy logic is portable
- TestClock advance is fully deterministic and reproducible
- Named timers are easy to query, cancel, and reason about
- Python and Rust callbacks unified without special-casing

**Weaknesses**
- LiveClock timer precision is bounded by tokio scheduler granularity (~1ms typical)
- TestClock advance is synchronous; cannot model concurrent real-time events in one step
- Components share a clock via Rc<RefCell<dyn Clock>>; incorrect borrow patterns cause runtime panics

**Best suited for**
- Session-scheduled strategy signals (market open/close triggers, periodic rebalancing)
- Exact timing simulation in backtests where event ordering depends on timer expiry sequence

---

## Module: Cache

**Location**: crates/common/src/cache/

**What it solves**

All engine components need sub-microsecond access to instruments, accounts, orders,
positions, and recent market prices without querying a database or venue API on every decision.

**Why designed this way**

Cache is the central in-memory data store. It maintains:

- Instruments (InstrumentAny): indexed by InstrumentId
- Accounts (AccountAny): indexed by AccountId and Venue
- Orders (OrderAny): indexed by ClientOrderId, VenueOrderId, StrategyId, InstrumentId,
  and PositionId via a CacheIndex structure of AHashSets
- Positions (Position): indexed by PositionId and StrategyId
- Market data (quote, trade, bar): held in BoundedVecDeque ring buffers per instrument
- OrderBook and OwnOrderBook: full L2 book and self-order book for self-trade detection

An optional CacheDatabaseAdapter (Redis or PostgreSQL) persists writes asynchronously and
populates the Cache from the database on startup. All hash maps use AHashMap (AHash algorithm)
for lower collision probability and higher throughput than the standard HashMap.

OrderRef, PositionRef, AccountRef wrapper types expose the cached value as a borrow without
cloning; callers clone only when they need owned data.

**Strengths**
- All-memory access; nanosecond-level query latency
- Multi-dimensional order index enables complex queries without scanning
- Backend is pluggable: in-memory for development, Redis or Postgres for production
- Reference wrapper types minimize allocations on hot paths

**Weaknesses**
- Single-process memory; cannot be shared across processes without an external backend
- Market data ring buffers have a fixed depth; long-lookback strategies need the Persistence layer
- Multi-dimensional index maintenance: every order state change updates several AHashSets
- Only the current order state is held; full event history requires the Event Store

**Best suited for**
- Hot-path data access by engines and strategies during live or backtest execution
- Strategy queries for current positions, open orders, and recent market prices
- State recovery on restart when backed by a persistent Redis or PostgreSQL database

---

## Module: Serialization

**Location**: crates/serialization/

**What it solves**

Internal data types need to move between formats: Parquet for disk storage, Cap'n Proto
or MessagePack for cross-process messaging, Arrow RecordBatch for Python analytics,
and SBE for low-latency venue wire protocols.

**Why designed this way**

Three serialization paths, each solving a different problem:

Apache Arrow and Parquet (src/arrow/): Every market data type (QuoteTick, TradeTick, Bar,
OrderBookDelta, OrderBookDepth10, etc.) has a precisely defined Arrow Schema with field types
and precision metadata. Encode/decode functions produce RecordBatch objects. This is the
primary format for the Persistence layer, directly usable by pandas and polars in Python.

Cap'n Proto (src/capnp/): Zero-copy, schema-based serialization for commands and events
flowing across the message bus to external consumers (Redis backing, Event Store, inter-process
communication). Schemas live under crates/serialization/schemas/capnp/. Generated code is
checked in under crates/serialization/generated/capnp/. Cap'n Proto supports schema evolution
(additive changes are forward/backward compatible), which gives some protection against
breaking changes in live deployments.

SBE decode utilities (src/sbe/): Simple Binary Encoding cursor and error types shared across
adapter crates that decode SBE-encoded venue market data feeds (e.g., Binance spot SBE stream).
SBE is a fixed-layout binary format optimized for extremely low-latency decode; the crate
provides just the shared decode infrastructure; each adapter crate generates its own SBE parsers.

**Strengths**
- Arrow/Parquet is the de facto standard for quant data pipelines; zero friction with Python
- Cap'n Proto zero-copy design avoids allocation on the decode path
- Schema evolution in Cap'n Proto protects against protocol breakage between versions
- SBE utilities enable the lowest-latency market data decode where nanoseconds matter

**Weaknesses**
- Three formats mean three separate maintenance burdens when adding a new data type
- Cap'n Proto and SBE schemas are noted as unstable and may break between releases
- High-precision (128-bit) Arrow encoding is incompatible with standard (64-bit) files
- Generated Cap'n Proto code is checked in, creating a two-step workflow (schema change then regenerate)

**Best suited for**
- High-throughput historical data storage and retrieval (Arrow/Parquet)
- Low-latency real-time market data ingestion from SBE venues
- Audit-log and cross-process message serialization (Cap'n Proto)

---

## Crate Dependency Graph (high level)

`
nautilus-core          (UUID4, UnixNanos, correctness, datetime utilities)
    nautilus-model     (orders, positions, instruments, events, types, identifiers)
        nautilus-common    (cache, clock, msgbus, actor, logging, messages)
            nautilus-data          (DataEngine)
            nautilus-execution     (ExecutionEngine, MatchingEngine, OrderEmulator)
            nautilus-risk          (RiskEngine)
            nautilus-portfolio     (Portfolio)
            nautilus-serialization (Arrow, Cap'n Proto, SBE)
            nautilus-persistence   (Parquet backend)
            nautilus-event-store   (append-only journal)
            nautilus-infrastructure (Redis, PostgreSQL)
            nautilus-backtest      (BacktestEngine, SimulatedExchange)
            nautilus-live          (LiveNode, select! loop)
            nautilus-system        (NautilusKernel, Controller)
            nautilus-plugin        (ABI contract for cdylib extensions)
            crates/adapters/*      (venue-specific clients)
`

---

## Design Patterns Summary

| Pattern | Where used | Rationale |
|---|---|---|
| Thread-local singleton | MessageBus | Eliminates locking on the hot data path |
| Event sourcing | Order state machine | Full audit trail; replay-based state reconstruction |
| enum_dispatch | OrderAny, InstrumentAny, AccountAny | Zero-cost polymorphism without vtable |
| Rc<RefCell<T>> | Cache, Clock, engines | Single-threaded ownership without Arc overhead |
| CacheDatabaseAdapter trait | Cache persistence | Pluggable backend without changing call sites |
| ABI versioning | Plugin | Safe dynamic loading across independent compilations |
| Dual routing (typed + Any) | MessageBus | Performance on known types; flexibility for Python |
| SmallVec<[T;64]> | Handler buffers | Zero heap allocation for the common case |
| BoundedVecDeque | Market data cache | Fixed-memory ring buffer per instrument |
| TestClock / LiveClock swap | Backtest vs live | Research-to-live semantic parity |

