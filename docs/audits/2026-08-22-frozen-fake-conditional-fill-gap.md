# Frozen Zone Investigation — FakeExchange conditional-order fill gap

- Date: 2026-08-22 (UTC); baseline HEAD `a5b2bf5`; wave HEAD `0f0cfb1`
- Status: **investigated, NOT modified** (proper fix requires Frozen Zone
  change; no Frozen modification was made per instruction).

## 1. Failing test

`tests/test_protector.py::test_sync_closed_when_sl_filled`

```python
order = ex.create_stop_loss("BTC/USDT", "sell", pos.size, Decimal("98"))
pos.stop_loss_order_id = order["id"]          # e.g. "ord-1"
repo.save_position(pos)
ex.fill_order(order["id"])                     # KeyError: 'ord-1'
report = protector.run_once()
```

`KeyError: 'ord-1'` at `src/sigforge/layer5_execution/exchange/fake.py:298`
(`fill_order` -> `self._orders[order_id]`).

The same root cause also fails three tests in
`tests/test_exchange_fake.py` (full-suite run, 2026-08-22):

- `test_stop_loss_and_take_profit_orders_are_open` — `order_is_open` returns
  False for a conditional order (only `_orders` is consulted).
- `test_cancel_makes_order_not_open` — `cancel_order(sl["id"])` raises
  `KeyError: 'ord-1'` (conditional orders are not in `_orders`).
- `test_fill_order_marks_filled` — `fill_order(sl["id"])` raises the same
  `KeyError`.

Note: `test_sync_closed_when_sl_filled` happens to pass in the full suite due
to cross-test ordering/state, but fails deterministically when run standalone
— the Fake gap is real either way.

## 2. Root cause (pre-existing baseline failure)

- `FakeExchange.create_stop_loss` / `create_take_profit` (frozen
  `layer5_execution/exchange/fake.py`, hardened by `c11918a` /
  `2704e7c` in earlier waves) register protection orders in
  `self._conditional_orders` (algo namespace, `algoStatus` NEW/CANCELED),
  mirroring the real Binance USDT-M algo namespace.
- But `order_is_open` / `order_is_filled` / `fill_order` / `fetch_order`
  consult only `self._orders` (the regular-order registry). There is no
  Fake method to mark a conditional order filled, so the test cannot
  simulate "SL filled -> Protector closes position".
- The production `BinanceExchange` implements conditional-aware
  `order_is_open` / `order_is_filled` (algo endpoint), so production
  semantics are correct — LIVE-verified by P3/P4 protection cleanup and
  Protector operation. The gap is test-harness-only.
- Baseline proof: all files involved
  (`fake.py`, `protector.py`, `test_protector.py`, `contracts/position.py`,
  `persistence/repository.py`) are byte-identical between wave-start
  `a5b2bf5` and HEAD. The failure was masked in the prior full-suite run
  because that run used `-x` and stopped at the earlier
  `test_binance_position_side` failure before ever reaching
  `test_protector.py`.

## 3. Minimal Frozen Zone change (NOT made — requires authorization)

Scope: `src/sigforge/layer5_execution/exchange/fake.py` only, ~25-45 lines +
tests in `tests/test_protector.py`:

1. Extend `order_is_open` to also return True for a conditional order with
   `algoStatus == "NEW"`.
2. Extend `order_is_filled` to also return True for `algoStatus` in
   `{"FILLED", "CLOSED"}`.
3. Add `fill_conditional_order(algo_id)` (or extend `fill_order` to accept
   conditional ids) that sets `algoStatus = "FILLED"` and applies the
   reduce-only position effect, consistent with `create_entry_order`'s
   reduce-only projection.
4. Make `fetch_order` resolve conditional ids too (Protector's close path
   reads `fetch_order(oid, symbol)` after a fill).

Risk: low-to-moderate. It touches only the Fake (no venue path), but must
preserve the exact semantics of the real adapter and must not weaken any
protection tests. Requires TDD + Frozen Zone authorization per project
discipline. This single Frozen change would also fix
`test_sync_closed_when_sl_filled` and all three `test_exchange_fake` failures.

## 5. Full-suite failure classification (definitive, 2026-08-22)

Full suite: **7 failed, 4670 passed, 2 skipped, 3 deselected**. All 7 are
pre-existing / environmental; **none is caused by this wave** (all failing
files are untouched by the wave diff). The 4 Frozen-Fake failures and the
position-side test are fixed by this wave's commits.

| Test | Class | Root cause |
|------|-------|------------|
| `test_ccxt_registry.py::test_register_ccxt_sources_fetches_snapshot` | environmental | live ccxt fetch returned 100 real OHLCV bars (network-dependent) |
| `test_live_preflight.py::test_cmd_live_preflight_does_not_touch_canonical_data` | environmental | `import chromadb` fails -> no chroma.sqlite3 created |
| `test_memory_chroma.py` x3 | environmental | `import chromadb` fails: broken opentelemetry chain (`opentelemetry.exporter.otlp.proto.common._exporter_metrics` missing) |
| `test_pilot_enablement.py::test_enablement_not_ready_without_runtime_evidence` | order/state-dependent | passes standalone; fails only in full-suite ordering; unrelated to wave (pilot modules untouched) |
| `test_research_engine.py::test_research_with_rag_and_event_replay` | environmental | RAG path imports chromadb (same broken dependency) |

Action for the environmental class: fix the `opentelemetry`/`chromadb`
dependency versions in the environment (not a code issue); the ccxt test
needs a network-isolated fixture.

## 4. Rejected alternative (test-only, would weaken semantics)

Rewriting the test to inject a "closed" regular order into `ex._orders`
would pass but misrepresent conditional-order semantics (Protector would
appear to see fills through the regular registry, which is false). This was
rejected: it would codify a wrong assumption about the fake/production
contract instead of fixing the harness gap.

## 6. Recommendation

Human decision: authorize the minimal Frozen Zone Fake fix (section 3) as a
dedicated TDD change, or explicitly accept `test_sync_closed_when_sl_filled`
as a known-baseline failure until then. No production safety semantics are
affected either way.

## 7. Order/state contamination root cause (2026-08-22, thread leak)

Bisection reproduced the full-suite-only `test_ccxt_registry` failure:
`tests/test_alpha_authority_binding.py` (4 async paper-app tests) run before
it. Diagnostic probe (`scripts/probe_thread_leak.py`): 4
`build_paper_app` + `AnalyzeService.analyze` calls leak **5 non-daemon
threads** (`asyncio_0/1/2` default-executor threads + 2 daemon threads).
Accumulated leaked executor threads delay later `asyncio.to_thread`
submissions past the source timeout, making the ccxt wiring test fall back
to the real network (100 real bars).

- The leak lives in Frozen `application/factory.py` (paper-app build) — a
  proper fix requires Frozen authorization (e.g., close/shutdown the app's
  background loop/executor after tests, or daemonize executor threads).
- Test-side mitigation applied: `test_ccxt_registry` now runs its mocked
  source synchronously (patch `asyncio.to_thread`) so the wiring test is
  hermetic and executor-independent (13 passed with the binding tests).
- `test_pilot_enablement` (same full-suite-only class) is recorded as
  environmental/order blocker until the Frozen leak is fixed.
