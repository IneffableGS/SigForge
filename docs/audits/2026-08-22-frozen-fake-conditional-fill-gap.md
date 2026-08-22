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
discipline.

## 4. Rejected alternative (test-only, would weaken semantics)

Rewriting the test to inject a "closed" regular order into `ex._orders`
would pass but misrepresent conditional-order semantics (Protector would
appear to see fills through the regular registry, which is false). This was
rejected: it would codify a wrong assumption about the fake/production
contract instead of fixing the harness gap.

## 5. Recommendation

Human decision: authorize the minimal Frozen Zone Fake fix (section 3) as a
dedicated TDD change, or explicitly accept `test_sync_closed_when_sl_filled`
as a known-baseline failure until then. No production safety semantics are
affected either way.
