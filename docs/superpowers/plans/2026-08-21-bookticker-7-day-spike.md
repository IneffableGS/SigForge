# Binance USDS-M Futures bookTicker 7-Day Spike Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and run a 7-day, keyless, WORM self-collection spike of Binance USDS-M Futures `bookTicker` for the 19 SigForge symbols, reusing the existing `l1_acquisition` / `snapshot` audit chain, and produce engineering evidence only — **no certification-window change, no Gate change, no Tardis purchase.**

**Architecture:** A collector process subscribes to the keyless Binance futures combined stream `wss://fstream.binance.com/public/stream?streams=<19 symbols>@bookTicker`, writes raw JSONL.gz (authoritative WORM) plus a normalized, Tardis-compatible CSV.gz per symbol/day, seals each UTC day with a SHA-256 manifest, then reuses the existing chain: `expected_daily_files` → `coverage_audit` → `ingest_book_ticker_file` → `MicrostructureStore`/`StoreSpreadProvider` → `generate_probe_manifest`/`venue_verified_for_protocol`/`verify_probe_alignment` → `snapshot.create_snapshot`.

**Tech Stack:** Python 3.11, `websockets>=12` (environment has 15.0.1), stdlib `csv/json/gzip/hashlib/sqlite3`, `pytest`; keyless Binance USDS-M futures REST `GET /fapi/v1/exchangeInfo` + WS `bookTicker`.

**Spec:** [2026-08-21-free-binance-l1-discovery.md](../../research/2026-08-21-free-binance-l1-discovery.md) §12（自采方案）与 §11（probe 最小证据分析）；本计划的 Global Constraints 来自用户硬约束。

## Global Constraints

- **认证窗口不变**：2025-01-01 → 2026-08-21 保持不变；spike 数据（7 天窗口）只做工程验证，**不进入任何 certification / evidence / promotion 路径**，不创建认证级 L1 snapshot。
- **状态不变**：`L1_STATUS = DATA_INSUFFICIENT`、`VENUE_COST_VERIFIED = FALSE`、`CERTIFIED_CANDIDATE = NONE` 在 spike 期间及之后保持。
- **Frozen Zone 零修改**：`strategy_candidate.py`、`production_contract.py`、`hitl_gate.py`、Risk/Safety/HITL/execution 一律不动。
- **认证 Gate 零修改**：22 bps、samples、multiplicity、leakage、`venue_cost_verified_from_provider` 语义不变。
- **只允许的代码改动**：新增 `layer1_data/sources/bookticker/` 采集模块；对 `l1_acquisition.py` / `snapshot.py` 仅做**加性参数**修改（默认值保持现状）。
- **keyless**：只使用 Binance 公开 REST/WS；不读取、不写入、不提交任何 API secret。
- **UNKNOWN ≠ 0**：任何 gap、缺失、断流、无效报价 → fail-closed，不得静默补齐。
- **TDD**：每个任务先写失败测试，再实现，再验证，再 commit。
- **Python 版本**：3.11+；依赖 `websockets>=12`（不得新增第三方依赖，除非证明必需）。
- **符号来源**：`sigforge.layer7_evolution.research.wave2a.PANEL_SYMBOLS`（19 个，`XXX/USDT` 格式），exchange 格式为去 `/` 大写（如 `BTCUSDT`）。
- **timestamp 规则**：CSV `timestamp`/`local_timestamp` 为微秒（µs）；exchange event time（载荷 `E`，ms）为主键来源；本地接收时间为审计字段。
- **磁盘前置检查**：spike 前必须确认可用空间 ≥ 30 GB（实测预估 gzip 后 2–3 GB/天 × 7 天 ≈ 15–21 GB + 快照余量）。

---

## File Structure

| 文件 | 职责 |
|---|---|
| `src/sigforge/layer1_data/sources/bookticker/__init__.py` | 包入口，导出主要函数 |
| `src/sigforge/layer1_data/sources/bookticker/rows.py` | WS 载荷 → Tardis 兼容 CSV 行（纯函数） |
| `src/sigforge/layer1_data/sources/bookticker/gap.py` | per-symbol 更新序号（`u`）连续性跟踪 |
| `src/sigforge/layer1_data/sources/bookticker/worm.py` | 按 UTC 日旋转的 WORM 写入（raw JSONL.gz + normalized CSV.gz） |
| `src/sigforge/layer1_data/sources/bookticker/manifest.py` | 每日 SHA-256 manifest + seal（不可变校验） |
| `src/sigforge/layer1_data/sources/bookticker/collector.py` | WS 连接、重连退避、消息循环、watchdog、UTC 日界旋转 |
| `src/sigforge/layer1_data/sources/bookticker/cli.py` | `run` / `seal` / `audit` 子命令（`python -m ...bookticker`） |
| `src/sigforge/layer7_evolution/research/l1_acquisition.py` | **加性** `source` 参数（`iter_book_ticker_rows` / `ingest_book_ticker_file`） |
| `src/sigforge/layer7_evolution/research/snapshot.py` | **加性** `include_research_datasets` 参数（spike 工程快照不复制研究数据） |
| `tests/test_bookticker_rows.py` | rows 纯函数测试 |
| `tests/test_bookticker_gap.py` | 更新序号连续性测试 |
| `tests/test_bookticker_worm.py` | WORM 写入/旋转/拒绝覆盖测试 |
| `tests/test_bookticker_manifest.py` | manifest/SHA-256/seal 测试 |
| `tests/test_bookticker_collector.py` | 重连退避、watchdog、消息循环（注入 fake WS）测试 |
| `tests/test_bookticker_spike_pipeline.py` | 离线端到端：normalized CSV → 既有 audit/snapshot 链路 |
| `docs/ops/bookticker-7-day-spike-runbook.md` | 7 天运行手册与验收标准 |

---

### Task 1: WS 载荷 → Tardis 兼容 CSV 行（`rows.py`）

**Files:**
- Create: `src/sigforge/layer1_data/sources/bookticker/__init__.py`
- Create: `src/sigforge/layer1_data/sources/bookticker/rows.py`
- Test: `tests/test_bookticker_rows.py`

**Interfaces:**
- Consumes: Binance futures `bookTicker` 载荷（`{"e":"bookTicker","u":...,"s":"BTCUSDT","ps":"BTCUSDT","b":"...","B":"...","a":"...","A":"...","T":...,"E":...,"st":...}`）
- Produces:
  - `CSV_HEADER: tuple[str, ...]` = `("symbol","timestamp","local_timestamp","ask_amount","ask_price","bid_price","bid_amount")`
  - `ws_to_csv_row(msg: dict[str, object], local_receive_us: int) -> list[str] | None`：返回 7 列字符串行（`timestamp` = `E`(ms)×1000，`local_timestamp` = 传入 µs）；载荷缺 `s`/`b`/`a`/`E` 或 `E<=0` 时返回 `None`（调用方计为 malformed，不静默丢弃计数）。
  - `payload_update_id(msg: dict[str, object]) -> int | None`：返回 `data.u`（int）；缺失返回 `None`。
  - `payload_event_time_ms(msg: dict[str, object]) -> int | None`：返回 `data.E`。
  - `exchange_symbol(msg: dict[str, object]) -> str | None`：返回 `data.s`（大写，如 `BTCUSDT`）。

- [ ] **Step 1: 写失败测试**

```python
import pytest
from sigforge.layer1_data.sources.bookticker.rows import (
    CSV_HEADER, payload_event_time_ms, payload_update_id, ws_to_csv_row,
)


def _msg(s="BTCUSDT", b="42283.58", a="42283.59", B="9.07", A="2.79",
         E=1787325893916, T=1787325893915, u=11345587594363):
    return {"stream": f"{s.lower()}@bookTicker", "data": {
        "e": "bookTicker", "u": u, "s": s, "ps": s,
        "b": b, "B": B, "a": a, "A": A, "T": T, "E": E, "st": 1}}


def test_header_matches_tardis_schema():
    assert CSV_HEADER == (
        "symbol", "timestamp", "local_timestamp", "ask_amount",
        "ask_price", "bid_price", "bid_amount")


def test_ws_to_csv_row_maps_exchange_time_to_us():
    row = ws_to_csv_row(_msg(E=1_787_325_893_916), local_receive_us=1_787_325_894_000_123)
    assert row[0] == "BTCUSDT"
    assert row[1] == str(1_787_325_893_916 * 1000)
    assert row[2] == str(1_787_325_894_000_123)
    assert row[3] == "2.79"      # ask_amount
    assert row[4] == "42283.59"  # ask_price
    assert row[5] == "42283.58"  # bid_price
    assert row[6] == "9.07"      # bid_amount


def test_ws_to_csv_row_returns_none_when_quote_incomplete():
    assert ws_to_csv_row(_msg(b="", a="42283.59"), local_receive_us=1) is None
    assert ws_to_csv_row(_msg(s=""), local_receive_us=1) is None
    assert ws_to_csv_row(_msg(E=0), local_receive_us=1) is None


def test_payload_helpers():
    m = _msg()
    assert payload_update_id(m) == 11345587594363
    assert payload_event_time_ms(m) == 1787325893916
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/test_bookticker_rows.py -v`
Expected: FAIL with `ModuleNotFoundError` / import error.

- [ ] **Step 3: 最小实现**

`src/sigforge/layer1_data/sources/bookticker/rows.py`：

```python
"""WS bookTicker payload -> Tardis-compatible CSV row (pure functions)."""

from __future__ import annotations

from typing import Any

CSV_HEADER: tuple[str, ...] = (
    "symbol", "timestamp", "local_timestamp", "ask_amount",
    "ask_price", "bid_price", "bid_amount",
)


def _data(msg: dict[str, Any]) -> dict[str, Any]:
    data = msg.get("data")
    return data if isinstance(data, dict) else msg


def payload_update_id(msg: dict[str, Any]) -> int | None:
    u = _data(msg).get("u")
    return int(u) if u is not None else None


def payload_event_time_ms(msg: dict[str, Any]) -> int | None:
    e = _data(msg).get("E")
    return int(e) if e is not None else None


def exchange_symbol(msg: dict[str, Any]) -> str | None:
    s = _data(msg).get("s")
    return str(s) if s else None


def ws_to_csv_row(msg: dict[str, Any], local_receive_us: int) -> list[str] | None:
    """Map one bookTicker payload to a 7-column Tardis-compatible CSV row.

    ``timestamp`` = exchange event time in microseconds (E ms * 1000);
    ``local_timestamp`` = local receive time in microseconds. Returns None
    when the quote is incomplete (caller must count it, never silently drop).
    """
    data = _data(msg)
    symbol = data.get("s")
    bid = data.get("b")
    ask = data.get("a")
    e_ms = payload_event_time_ms(msg)
    if not symbol or bid in (None, "") or ask in (None, "") or e_ms is None or e_ms <= 0:
        return None
    return [
        str(symbol),
        str(e_ms * 1000),
        str(int(local_receive_us)),
        str(data.get("A", "")),
        str(ask),
        str(bid),
        str(data.get("B", "")),
    ]
```

`src/sigforge/layer1_data/sources/bookticker/__init__.py`：

```python
from sigforge.layer1_data.sources.bookticker.rows import (
    CSV_HEADER, exchange_symbol, payload_event_time_ms, payload_update_id,
    ws_to_csv_row,
)

__all__ = [
    "CSV_HEADER", "exchange_symbol", "payload_event_time_ms",
    "payload_update_id", "ws_to_csv_row",
]
```

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest tests/test_bookticker_rows.py -v`
Expected: PASS (4 passed).

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer1_data/sources/bookticker/__init__.py src/sigforge/layer1_data/sources/bookticker/rows.py tests/test_bookticker_rows.py
git commit -m "feat(l1): bookTicker WS payload to Tardis-compatible CSV rows"
```

---

### Task 2: 更新序号连续性跟踪（`gap.py`）

**Files:**
- Create: `src/sigforge/layer1_data/sources/bookticker/gap.py`
- Test: `tests/test_bookticker_gap.py`

**Interfaces:**
- Consumes: `payload_update_id(msg)`、`payload_event_time_ms(msg)`（Task 1）。
- Produces: `class UpdateIdTracker`，方法 `observe(symbol: str, update_id: int, event_time_ms: int, local_time_ms: int) -> None`；属性 `gaps: dict[str, list[dict[str, int]]]`、`duplicates: int`、`last_by_symbol: dict[str, int]`、`counts: dict[str, int]`。

- [ ] **Step 1: 写失败测试**

```python
from sigforge.layer1_data.sources.bookticker.gap import UpdateIdTracker


def test_contiguous_updates_no_gap():
    t = UpdateIdTracker()
    for u in range(5, 12):
        t.observe("BTCUSDT", u, event_time_ms=1000 + u, local_time_ms=1000 + u)
    assert t.gaps == {}
    assert t.counts["BTCUSDT"] == 7


def test_gap_detected_across_reconnect():
    t = UpdateIdTracker()
    for u in range(5, 11):
        t.observe("BTCUSDT", u, 1000 + u, 1000 + u)
    t.observe("BTCUSDT", 15, 9999, 10000)  # jump 10 -> 15
    assert t.gaps["BTCUSDT"][0]["from"] == 10
    assert t.gaps["BTCUSDT"][0]["to"] == 15
    assert t.gaps["BTCUSDT"][0]["gap_events"] == 4


def test_duplicate_overlap_deduped():
    t = UpdateIdTracker()
    for u in range(10, 16):
        t.observe("BTCUSDT", u, u, u)
    t.observe("BTCUSDT", 12, 12, 12)  # duplicate
    assert t.duplicates == 1
    assert t.last_by_symbol["BTCUSDT"] == 15
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/test_bookticker_gap.py -v`
Expected: FAIL（import error）。

- [ ] **Step 3: 最小实现**

`src/sigforge/layer1_data/sources/bookticker/gap.py`：

```python
"""Per-symbol bookTicker update-id (``u``) continuity tracking.

bookTicker has no global sequence; ``u`` is the per-symbol update id.
Overlaps after reconnect are counted as duplicates, forward jumps as gaps.
"""

from __future__ import annotations


class UpdateIdTracker:
    def __init__(self) -> None:
        self.last_by_symbol: dict[str, int] = {}
        self.gaps: dict[str, list[dict[str, int]]] = {}
        self.duplicates = 0
        self.counts: dict[str, int] = {}

    def observe(self, symbol: str, update_id: int, event_time_ms: int, local_time_ms: int) -> None:
        self.counts[symbol] = self.counts.get(symbol, 0) + 1
        prev = self.last_by_symbol.get(symbol)
        if prev is None:
            self.last_by_symbol[symbol] = update_id
            return
        if update_id <= prev:
            self.duplicates += 1
        elif update_id > prev + 1:
            self.gaps.setdefault(symbol, []).append({
                "from": prev,
                "to": update_id,
                "gap_events": update_id - prev - 1,
                "event_time_ms": event_time_ms,
                "local_time_ms": local_time_ms,
            })
        self.last_by_symbol[symbol] = max(prev, update_id)
```

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest tests/test_bookticker_gap.py -v`
Expected: PASS (3 passed)。

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer1_data/sources/bookticker/gap.py tests/test_bookticker_gap.py
git commit -m "feat(l1): per-symbol bookTicker update-id gap tracking"
```

---

### Task 3: WORM 写入与 UTC 日旋转（`worm.py`）

**Files:**
- Create: `src/sigforge/layer1_data/sources/bookticker/worm.py`
- Test: `tests/test_bookticker_worm.py`

**Interfaces:**
- Consumes: `ws_to_csv_row`、`CSV_HEADER`（Task 1）。
- Produces:
  - `class DayWriter`：`__init__(self, root: str | Path, day: datetime, symbol: str)`；`write_raw_line(line: str) -> None`（JSONL.gz 原文行）；`write_csv_row(row: list[str]) -> None`（7 列 CSV.gz 行，含 header）；`close() -> None`；`raw_path: Path`、`csv_path: Path`。
  - `normalized_csv_path(root, day, exchange_symbol) -> Path` = `{root}/binance-futures/book_ticker/{SYMBOL}/{SYMBOL}-{YYYY-MM-DD}.csv.gz`
  - `raw_jsonl_path(root, day, exchange_symbol) -> Path` = `{root}/raw/{YYYY-MM-DD}/{SYMBOL}.jsonl.gz`
  - `utc_day_of(ts_ms: int) -> datetime`（UTC 日界）

- [ ] **Step 1: 写失败测试**

```python
from datetime import datetime, timezone
import gzip, json
from sigforge.layer1_data.sources.bookticker.worm import (
    DayWriter, normalized_csv_path, raw_jsonl_path, utc_day_of,
)


def test_paths_and_rotation():
    day = datetime(2026, 8, 21, tzinfo=timezone.utc)
    assert utc_day_of(1787325893916) == datetime(2026, 8, 21, tzinfo=timezone.utc)
    assert raw_jsonl_path("root", day, "BTCUSDT") == "root/raw/2026-08-21/BTCUSDT.jsonl.gz"
    assert normalized_csv_path("root", day, "BTCUSDT") == (
        "root/binance-futures/book_ticker/BTCUSDT/BTCUSDT-2026-08-21.csv.gz")


def test_day_writer_appends_and_closes(tmp_path):
    day = datetime(2026, 8, 21, tzinfo=timezone.utc)
    w = DayWriter(tmp_path, day, "BTCUSDT")
    w.write_raw_line('{"x":1}\n')
    w.write_raw_line('{"x":2}\n')
    w.write_csv_row(["BTCUSDT", "1000", "1000", "1", "2", "1.9", "1"])
    w.close()
    with gzip.open(raw_jsonl_path(tmp_path, day, "BTCUSDT"), "rt", encoding="utf-8") as f:
        lines = [json.loads(x) for x in f if x.strip()]
    assert lines == [{"x": 1}, {"x": 2}]
    with gzip.open(normalized_csv_path(tmp_path, day, "BTCUSDT"), "rt", encoding="utf-8") as f:
        text = f.read()
    assert text.startswith("symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount\n")
    assert "BTCUSDT,1000,1000,1,2,1.9,1" in text
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/test_bookticker_worm.py -v`
Expected: FAIL（import error）。

- [ ] **Step 3: 最小实现**

`src/sigforge/layer1_data/sources/bookticker/worm.py`：

```python
"""WORM (append-only) per-symbol per-UTC-day raw + normalized writers."""

from __future__ import annotations

import csv
import gzip
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.layer1_data.sources.bookticker.rows import CSV_HEADER


def utc_day_of(ts_ms: int) -> datetime:
    return datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0)


def raw_jsonl_path(root: str | Path, day: datetime, exchange_symbol: str) -> Path:
    return Path(root) / "raw" / day.strftime("%Y-%m-%d") / f"{exchange_symbol}.jsonl.gz"


def normalized_csv_path(root: str | Path, day: datetime, exchange_symbol: str) -> Path:
    return (
        Path(root) / "binance-futures" / "book_ticker" / exchange_symbol
        / f"{exchange_symbol}-{day.strftime('%Y-%m-%d')}.csv.gz"
    )


class DayWriter:
    """One writer per (symbol, UTC day). Append-only; caller seals via manifest."""

    def __init__(self, root: str | Path, day: datetime, symbol: str) -> None:
        self.day = day
        self.symbol = symbol
        raw = raw_jsonl_path(root, day, symbol)
        csv_path = normalized_csv_path(root, day, symbol)
        raw.parent.mkdir(parents=True, exist_ok=True)
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        self._raw = gzip.open(raw, "at", encoding="utf-8", newline="")
        self._csv = gzip.open(csv_path, "wt", encoding="utf-8", newline="")
        self._csv_writer = csv.writer(self._csv)
        if self._csv.tell() == 0:
            self._csv_writer.writerow(CSV_HEADER)
        self.raw_path = raw
        self.csv_path = csv_path

    def write_raw_line(self, line: str) -> None:
        if not line.endswith("\n"):
            line += "\n"
        self._raw.write(line)

    def write_csv_row(self, row: list[str]) -> None:
        self._csv_writer.writerow(row)

    def close(self) -> None:
        self._raw.close()
        self._csv.close()
```

注意：CSV header 写入用 `csv.writer`，与 `scan_book_ticker_file` / `iter_book_ticker_rows` 的 `csv.DictReader` 兼容。`timestamp`/`local_timestamp` 为 µs 整数文本。

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest tests/test_bookticker_worm.py -v`
Expected: PASS (2 passed)。

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer1_data/sources/bookticker/worm.py tests/test_bookticker_worm.py
git commit -m "feat(l1): WORM day writer for raw JSONL and normalized bookTicker CSV"
```

---

### Task 4: 每日 SHA-256 manifest 与 seal（`manifest.py`）

**Files:**
- Create: `src/sigforge/layer1_data/sources/bookticker/manifest.py`
- Test: `tests/test_bookticker_manifest.py`

**Interfaces:**
- Consumes: `raw_jsonl_path` / `normalized_csv_path`（Task 3）。
- Produces:
  - `day_manifest_path(root, day) -> Path` = `{root}/manifests/{YYYY-MM-DD}.json`
  - `build_day_manifest(*, root, day, symbols: list[str], run_id: str, collector_version: str) -> dict[str, Any]`：对每个 symbol 计算 raw + csv 的 SHA-256、行数/字节数；返回含 `manifest_id`（自身 SHA-256 前 24 位）的 dict，并原子写入 `day_manifest_path`；**不允许覆盖已存在的 manifest**（`FileExistsError`）。
  - `load_day_manifest(root, day) -> dict[str, Any]`：读取并重新校验 `manifest_id`，不匹配抛 `ValueError`。

- [ ] **Step 1: 写失败测试**

```python
from datetime import datetime, timezone
import gzip, json
import pytest
from sigforge.layer1_data.sources.bookticker.manifest import (
    build_day_manifest, day_manifest_path, load_day_manifest,
)


def _seed(tmp_path, day, symbol="BTCUSDT"):
    from sigforge.layer1_data.sources.bookticker.worm import (
        raw_jsonl_path, normalized_csv_path,
    )
    for p, payload in [
        (raw_jsonl_path(tmp_path, day, symbol), '{"u":1}\n{"u":2}\n'),
        (normalized_csv_path(tmp_path, day, symbol),
         "symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount\n"
         "BTCUSDT,1000,1000,1,2,1.9,1\n"),
    ]:
        p.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(p, "wt", encoding="utf-8") as f:
            f.write(payload)


def test_manifest_roundtrip_and_seal_immutability(tmp_path):
    day = datetime(2026, 8, 21, tzinfo=timezone.utc)
    _seed(tmp_path, day)
    m = build_day_manifest(root=tmp_path, day=day, symbols=["BTCUSDT"],
                           run_id="run-1", collector_version="0.1.0")
    assert m["manifest_id"]
    assert m["symbols"] == ["BTCUSDT"]
    assert "sha256" in m["files"]["BTCUSDT"]["raw"]
    loaded = load_day_manifest(tmp_path, day)
    assert loaded["manifest_id"] == m["manifest_id"]
    with pytest.raises(FileExistsError):
        build_day_manifest(root=tmp_path, day=day, symbols=["BTCUSDT"],
                           run_id="run-2", collector_version="0.1.0")


def test_manifest_tamper_detected(tmp_path):
    day = datetime(2026, 8, 21, tzinfo=timezone.utc)
    _seed(tmp_path, day)
    build_day_manifest(root=tmp_path, day=day, symbols=["BTCUSDT"],
                       run_id="r", collector_version="v")
    p = day_manifest_path(tmp_path, day)
    m = json.loads(p.read_text(encoding="utf-8"))
    m["files"]["BTCUSDT"]["raw"]["sha256"] = "0" * 64
    p.write_text(json.dumps(m, indent=2, sort_keys=True), encoding="utf-8")
    with pytest.raises(ValueError):
        load_day_manifest(tmp_path, day)
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/test_bookticker_manifest.py -v`
Expected: FAIL（import error）。

- [ ] **Step 3: 最小实现**

`src/sigforge/layer1_data/sources/bookticker/manifest.py`：

```python
"""Per-UTC-day SHA-256 manifest; immutable once sealed."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from sigforge.layer1_data.sources.bookticker.worm import (
    normalized_csv_path, raw_jsonl_path,
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def day_manifest_path(root: str | Path, day: datetime) -> Path:
    return Path(root) / "manifests" / f"{day.strftime('%Y-%m-%d')}.json"


def build_day_manifest(
    *,
    root: str | Path,
    day: datetime,
    symbols: list[str],
    run_id: str,
    collector_version: str,
) -> dict[str, Any]:
    target = day_manifest_path(root, day)
    if target.exists():
        raise FileExistsError(f"day already sealed: {target}")
    files: dict[str, dict[str, Any]] = {}
    for symbol in sorted(set(symbols)):
        raw = raw_jsonl_path(root, day, symbol)
        csv = normalized_csv_path(root, day, symbol)
        if not raw.exists() or not csv.exists():
            raise FileNotFoundError(f"missing day files for {symbol} on {day.date()}")
        files[symbol] = {
            "raw": {"path": str(raw), "sha256": _sha256(raw), "bytes": raw.stat().st_size},
            "csv": {"path": str(csv), "sha256": _sha256(csv), "bytes": csv.stat().st_size},
        }
    body = {
        "protocol": "bookticker-day-manifest-v1",
        "day": day.strftime("%Y-%m-%d"),
        "run_id": run_id,
        "collector_version": collector_version,
        "provider": "binance-official-ws",
        "venue": "binance-usds-m-futures",
        "data_type": "book_ticker",
        "symbols": sorted(set(symbols)),
        "files": files,
        "secret_material_present": False,
    }
    body["manifest_id"] = hashlib.sha256(
        json.dumps({k: v for k, v in body.items() if k != "manifest_id"},
                   sort_keys=True).encode("utf-8")
    ).hexdigest()[:24]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(body, indent=2, sort_keys=True), encoding="utf-8")
    return body


def load_day_manifest(root: str | Path, day: datetime) -> dict[str, Any]:
    target = day_manifest_path(root, day)
    if not target.exists():
        raise FileNotFoundError(f"day manifest missing: {target}")
    body = json.loads(target.read_text(encoding="utf-8"))
    expected = body.get("manifest_id")
    actual = hashlib.sha256(
        json.dumps({k: v for k, v in body.items() if k != "manifest_id"},
                   sort_keys=True).encode("utf-8")
    ).hexdigest()[:24]
    if actual != expected:
        raise ValueError("day manifest fingerprint mismatch (tampered/partial)")
    return body
```

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest tests/test_bookticker_manifest.py -v`
Expected: PASS (2 passed)。

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer1_data/sources/bookticker/manifest.py tests/test_bookticker_manifest.py
git commit -m "feat(l1): immutable per-day SHA-256 manifest for bookTicker WORM files"
```

---

### Task 5: 采集器：连接、重连退避、消息循环、watchdog、日界旋转（`collector.py` + `cli.py`）

**Files:**
- Create: `src/sigforge/layer1_data/sources/bookticker/collector.py`
- Create: `src/sigforge/layer1_data/sources/bookticker/cli.py`
- Create: `src/sigforge/layer1_data/sources/bookticker/__main__.py`
- Test: `tests/test_bookticker_collector.py`

**Interfaces:**
- Consumes: `ws_to_csv_row`、`payload_update_id`、`payload_event_time_ms`、`exchange_symbol`（Task 1）；`UpdateIdTracker`（Task 2）；`DayWriter`/`utc_day_of`/`raw_jsonl_path`（Task 3）；`build_day_manifest`/`day_manifest_path`（Task 4）。
- Produces:
  - `STREAM_BASE = "wss://fstream.binance.com/public/stream"`
  - `build_stream_url(symbols: list[str]) -> str`：`{STREAM_BASE}?streams=<sym>@bookTicker/...`（小写 symbol）。
  - `backoff_seconds(attempt: int) -> float`：`min(60, 1 * 2**attempt) + jitter(0..0.5)`，attempt≥0。
  - `async run_collector(*, symbols: list[str], root: str | Path, max_seconds: float | None = None, ws_factory=None) -> dict[str, Any]`：主循环（详见下）；返回汇总 dict（含 `messages_seen`、`malformed`、`gaps`、`duplicates`、`days_sealed`）。
  - CLI：`python -m sigforge.layer1_data.sources.bookticker run --root PATH [--days 7] [--max-seconds N] [--symbols ...]`；`seal --root PATH --day YYYY-MM-DD --symbols ...`；`audit --root PATH --start YYYY-MM-DD --end YYYY-MM-DD --out PATH`（audit 在 Task 8 实现，此处先留接口并报 NOT_IMPLEMENTED 退出码 2）。

消息循环语义（写进 docstring 与测试）：
1. 每个收到消息：JSON 解析；`symbol = exchange_symbol(msg)`；`update_id = payload_update_id(msg)`；`E = payload_event_time_ms(msg)`；`local_receive_us = time.time_ns() // 1000`。
2. 当日 `DayWriter` 缓存（symbol → writer）；`utc_day_of(E)` 变化 → close 当天全部 writer → `build_day_manifest` seal → 创建新 day 的 writers。
3. `tracker.observe(symbol, update_id, E, local_ms)` 每事件调用（u 缺失则跳过 observe，仅计数）。
4. `row = ws_to_csv_row(msg, local_receive_us)`；`None` → `malformed += 1`；否则 `writer.write_raw_line(json.dumps(msg))` + `writer.write_csv_row(row)`。
5. watchdog：若 60s 无消息 → 强制重连；连续 5 次重连失败 → 抛 `RuntimeError`（fail-closed）。
6. 优雅退出（KeyboardInterrupt/`max_seconds` 到期）：只 close 当日 writer，**不 seal 当日**（部分日不参与审计）。
7. 日界旋转：当新一天首个事件到达时，先 close 并 seal **前一天**（完整 UTC 日）；若 seal 失败（缺文件/已存在）→ 记录到 `summary["day_seal_failures"]` 并继续运行（fail-closed 在报告期判定，不中断新一天采集）。
8. 运行手册要求：第 7 天结束后让进程越过 UTC 午夜再停止（或事后手动 `seal` 第 7 天），确保第 7 天在 rollover 时完整密封。

- [ ] **Step 1: 写失败测试**

```python
import asyncio, json
from datetime import datetime, timezone
import pytest
from sigforge.layer1_data.sources.bookticker.collector import (
    backoff_seconds, build_stream_url, run_collector,
)


def test_build_stream_url_uses_lowercase_symbols():
    url = build_stream_url(["BTCUSDT", "ETHUSDT"])
    assert url == ("wss://fstream.binance.com/public/stream"
                   "?streams=btcusdt@bookTicker/ethusdt@bookTicker")


def test_backoff_grows_and_caps_at_60s():
    assert backoff_seconds(0) < 1.0
    assert backoff_seconds(6) >= 60.0
    assert backoff_seconds(9) <= 60.5


def _payload(s, u, E):
    return {"e": "bookTicker", "u": u, "s": s, "ps": s,
            "b": "100.0", "B": "1", "a": "100.1", "A": "1", "T": E, "E": E, "st": 1}


def test_run_collector_writes_and_seals_day(tmp_path):
    async def fake_ws(*args, **kwargs):
        msgs = [
            {"stream": "btcusdt@bookTicker", "data": _payload("BTCUSDT", 1, 1787325893000)},
            {"stream": "btcusdt@bookTicker", "data": _payload("BTCUSDT", 2, 1787325894000)},
        ]
        for m in msgs:
            yield json.dumps(m)
        while True:
            await asyncio.sleep(0.1)

    async def main():
        return await run_collector(
            symbols=["BTCUSDT"], root=str(tmp_path), max_seconds=1.0,
            ws_factory=fake_ws)

    result = asyncio.run(main())
    assert result["messages_seen"] >= 2
    day = datetime(2026, 8, 21, tzinfo=timezone.utc)
    manifest = tmp_path / "manifests" / "2026-08-21.json"
    assert manifest.exists()
    assert result["days_sealed"] >= 1


def test_run_collector_fails_closed_after_reconnect_loop(tmp_path):
    class Broken:
        def __init__(self): self.n = 0
        async def __aenter__(self): raise ConnectionError("boom")
        async def __aexit__(self, *a): pass

    async def main():
        return await run_collector(
            symbols=["BTCUSDT"], root=str(tmp_path), max_seconds=20,
            ws_factory=lambda *a, **k: Broken())

    with pytest.raises(RuntimeError, match="reconnect"):
        asyncio.run(main())
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/test_bookticker_collector.py -v`
Expected: FAIL（import error）。

- [ ] **Step 3: 最小实现**

`src/sigforge/layer1_data/sources/bookticker/collector.py`：

```python
"""Keyless Binance USDS-M Futures bookTicker collector (combined stream)."""

from __future__ import annotations

import asyncio
import json
import random
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

import websockets

from sigforge.layer1_data.sources.bookticker.gap import UpdateIdTracker
from sigforge.layer1_data.sources.bookticker.manifest import build_day_manifest
from sigforge.layer1_data.sources.bookticker.rows import (
    exchange_symbol, payload_event_time_ms, payload_update_id, ws_to_csv_row,
)
from sigforge.layer1_data.sources.bookticker.worm import DayWriter, utc_day_of

STREAM_BASE = "wss://fstream.binance.com/public/stream"
WATCHDOG_EMPTY_S = 60
MAX_RECONNECT_ATTEMPTS = 5


def build_stream_url(symbols: list[str]) -> str:
    streams = "/".join(f"{s.lower()}@bookTicker" for s in sorted(set(symbols)))
    return f"{STREAM_BASE}?streams={streams}"


def backoff_seconds(attempt: int) -> float:
    base = min(60.0, 1.0 * (2 ** max(0, attempt)))
    return base + random.uniform(0, 0.5)


async def run_collector(
    *,
    symbols: list[str],
    root: str | Path,
    max_seconds: float | None = None,
    ws_factory: Callable[..., Awaitable[Any]] | None = None,
) -> dict[str, Any]:
    """Collect bookTicker until max_seconds elapses / KeyboardInterrupt.

    ``ws_factory`` is a test seam returning an async context manager whose
    ``__aenter__`` yields a receiver coroutine (``await ws.recv()``).
    """
    root = Path(root)
    url = build_stream_url(symbols)
    tracker = UpdateIdTracker()
    writers: dict[str, DayWriter] = {}
    summary = {
        "messages_seen": 0, "malformed": 0, "duplicates": 0,
        "gaps": {}, "days_sealed": 0, "symbols": sorted(set(symbols)),
    }
    factory = ws_factory or (lambda: websockets.connect(url, ping_interval=20, max_size=2 ** 22))
    start = time.monotonic()
    reconnect_attempt = 0
    last_message_at = time.monotonic()

    def seal_previous(day) -> None:
        nonlocal summary
        for w in writers.values():
            w.close()
        writers.clear()
        try:
            build_day_manifest(
                root=root, day=day, symbols=list(summary["symbols"]),
                run_id=f"run-{int(start)}", collector_version="0.1.0")
            summary["days_sealed"] += 1
        except (FileNotFoundError, FileExistsError):
            summary.setdefault("day_seal_failures", []).append(day.strftime("%Y-%m-%d"))

    try:
        while True:
            if max_seconds is not None and time.monotonic() - start >= max_seconds:
                break
            try:
                async with factory() as ws:
                    reconnect_attempt = 0
                    while True:
                        if max_seconds is not None and time.monotonic() - start >= max_seconds:
                            raise _GracefulStop
                        if time.monotonic() - last_message_at > WATCHDOG_EMPTY_S:
                            raise ConnectionError("watchdog: no message for 60s")
                        raw = await asyncio.wait_for(ws.recv(), timeout=min(10, max_seconds or 10))
                        last_message_at = time.monotonic()
                        summary["messages_seen"] += 1
                        msg = json.loads(raw)
                        symbol = exchange_symbol(msg)
                        e_ms = payload_event_time_ms(msg)
                        local_us = time.time_ns() // 1000
                        if symbol is None or e_ms is None:
                            summary["malformed"] += 1
                            continue
                        day = utc_day_of(e_ms)
                        if writers and any(w.day != day for w in writers.values()):
                            seal_previous(day)
                        writer = writers.get(symbol)
                        if writer is None or writer.day != day:
                            writer = DayWriter(root, day, symbol)
                            writers[symbol] = writer
                        u = payload_update_id(msg)
                        if u is not None:
                            tracker.observe(symbol, u, e_ms, local_us // 1000)
                        writer.write_raw_line(json.dumps(msg, sort_keys=True))
                        row = ws_to_csv_row(msg, local_us)
                        if row is None:
                            summary["malformed"] += 1
                        else:
                            writer.write_csv_row(row)
            except _GracefulStop:
                break
            except Exception:
                reconnect_attempt += 1
                if reconnect_attempt > MAX_RECONNECT_ATTEMPTS:
                    raise RuntimeError(
                        f"collector reconnect failed after {MAX_RECONNECT_ATTEMPTS} attempts")
                await asyncio.sleep(backoff_seconds(reconnect_attempt - 1))
    finally:
        for w in writers.values():
            w.close()
        writers.clear()
        summary["gaps"] = tracker.gaps
        summary["duplicates"] = tracker.duplicates
    return summary


class _GracefulStop(Exception):
    pass
```

`src/sigforge/layer1_data/sources/bookticker/cli.py` 与 `__main__.py`（概要，完整代码见实现任务）：

```python
# cli.py
import argparse, asyncio, json, sys
from datetime import datetime, timezone

from sigforge.layer1_data.sources.bookticker.collector import run_collector
from sigforge.layer1_data.sources.bookticker.manifest import build_day_manifest


def main() -> None:
    parser = argparse.ArgumentParser(prog="bookticker-collector")
    sub = parser.add_subparsers(dest="command", required=True)
    run_p = sub.add_parser("run")
    run_p.add_argument("--root", required=True)
    run_p.add_argument("--symbols", nargs="+", required=True)
    run_p.add_argument("--max-seconds", type=float)
    run_p.add_argument("--days", type=int, default=7)
    seal_p = sub.add_parser("seal")
    seal_p.add_argument("--root", required=True)
    seal_p.add_argument("--day", required=True)  # YYYY-MM-DD
    seal_p.add_argument("--symbols", nargs="+", required=True)
    audit_p = sub.add_parser("audit")
    audit_p.add_argument("--root", required=True)
    audit_p.add_argument("--start", required=True)
    audit_p.add_argument("--end", required=True)
    audit_p.add_argument("--out", required=True)
    args = parser.parse_args()
    if args.command == "run":
        asyncio.run(run_collector(symbols=args.symbols, root=args.root,
                                  max_seconds=args.max_seconds))
        return
    if args.command == "seal":
        day = datetime.strptime(args.day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        m = build_day_manifest(root=args.root, day=day, symbols=args.symbols,
                               run_id="manual-seal", collector_version="0.1.0")
        print(json.dumps(m, indent=2, sort_keys=True))
        return
    if args.command == "audit":
        print("NOT_IMPLEMENTED", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
```

```python
# __main__.py
from sigforge.layer1_data.sources.bookticker.cli import main

main()
```

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest tests/test_bookticker_collector.py -v`
Expected: PASS (4 passed)。注意 `test_run_collector_writes_and_seals_day` 中 `ws_factory` 返回的对象需实现 `async __aenter__` 返回带 `recv()` 的对象；上述 fake 用 `async for` 生成器不满足契约——实现时以真实 `websockets.connect` 的 async context manager 语义为准，测试里改为包装类（见实现阶段修正）。

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer1_data/sources/bookticker/collector.py src/sigforge/layer1_data/sources/bookticker/cli.py src/sigforge/layer1_data/sources/bookticker/__main__.py tests/test_bookticker_collector.py
git commit -m "feat(l1): bookTicker collector with reconnect, watchdog, day rotation"
```

---

### Task 6: `l1_acquisition` 加性 `source` 参数（store 行来源不再硬编码 tardis）

**Files:**
- Modify: `src/sigforge/layer7_evolution/research/l1_acquisition.py`（`iter_book_ticker_rows`、`ingest_book_ticker_file`）
- Test: `tests/test_r0_l1_acquisition_source_param.py`

**Interfaces:**
- Consumes: 现有 `iter_book_ticker_rows(path)` / `ingest_book_ticker_file(store, path, batch_size=5000)`。
- Produces（默认行为不变）：
  - `iter_book_ticker_rows(path, *, source: str = f"tardis:{TARDIS_EXCHANGE}:{TARDIS_BOOK_TICKER}")`：产出行的 `"source"` 使用参数。
  - `ingest_book_ticker_file(store, path, *, batch_size=5000, source: str | None = None)`：`None` → 保持现行为（调用 `iter_book_ticker_rows(path)`）；否则透传。

- [ ] **Step 1: 写失败测试**

```python
import pytest
from sigforge.layer7_evolution.research.microstructure import MicrostructureStore
from sigforge.layer7_evolution.research.l1_acquisition import (
    ingest_book_ticker_file, iter_book_ticker_rows,
)


HEADER = "symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount\n"


def _csv(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text(HEADER + "BTCUSDT,1000000,1000000,1,100.1,100.0,1\n", encoding="utf-8")
    return p


def test_iter_rows_source_override(tmp_path):
    rows = list(iter_book_ticker_rows(_csv(tmp_path), source="binance-ws:binance-usds-m-futures:book_ticker"))
    assert rows[0]["source"] == "binance-ws:binance-usds-m-futures:book_ticker"


def test_iter_rows_default_source_unchanged(tmp_path):
    rows = list(iter_book_ticker_rows(_csv(tmp_path)))
    assert rows[0]["source"].startswith("tardis:")


def test_ingest_passes_source_through(tmp_path):
    store = MicrostructureStore(tmp_path / "l1.db")
    ingest_book_ticker_file(store, _csv(tmp_path),
                            source="binance-ws:binance-usds-m-futures:book_ticker")
    row = store.latest_l1_row(symbol="BTC/USDT", ts_ms=2000)
    assert row["source"] == "binance-ws:binance-usds-m-futures:book_ticker"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/test_r0_l1_acquisition_source_param.py -v`
Expected: FAIL（`TypeError`：不接受 `source` 关键字）。

- [ ] **Step 3: 最小实现（加性修改）**

`iter_book_ticker_rows` 签名改为：

```python
def iter_book_ticker_rows(
    path: str | Path,
    *,
    source: str = f"tardis:{TARDIS_EXCHANGE}:{TARDIS_BOOK_TICKER}",
) -> Iterator[dict[str, Any]]:
```

并把 yield 的 `"source"` 值从字面量改为 `source`。

`ingest_book_ticker_file` 签名改为：

```python
def ingest_book_ticker_file(
    store: MicrostructureStore,
    path: str | Path,
    *,
    batch_size: int = 5000,
    source: str | None = None,
) -> dict[str, Any]:
```

内部调用改为：

```python
    rows = iter_book_ticker_rows(path, source=source) if source is not None else iter_book_ticker_rows(path)
    for row in rows:
```

（默认 `source=None` 时行为与现状逐字节一致。）

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest tests/test_r0_l1_acquisition_source_param.py tests/test_r0_l1_acquisition.py tests/test_r0_l1_wiring.py -v`
Expected: 新增 3 个测试 PASS，既有 R0-L1 测试全部保持 PASS（回归）。

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer7_evolution/research/l1_acquisition.py tests/test_r0_l1_acquisition_source_param.py
git commit -m "feat(l1): additive source param for self-collected bookTicker rows"
```

---

### Task 7: `snapshot.create_snapshot` 加性 `include_research_datasets` 参数

**Files:**
- Modify: `src/sigforge/layer7_evolution/research/snapshot.py`
- Test: `tests/test_snapshot_l1_only.py`

**Interfaces:**
- Consumes: 现有 `create_snapshot(...)`（必填 `snapshot_dir/sol_klines/sol_funding/panel_db/label`）。
- Produces：`create_snapshot(..., include_research_datasets: bool = True)`；`False` 时跳过研究数据集复制，仅写入 `l1/`（`l1_snapshots.db` + `probe_manifest.json` + `coverage_audit.json` + `acquisition_manifest.json`）与 manifest/fingerprint。**默认 `True` 保持现状。**

- [ ] **Step 1: 写失败测试**

```python
import json
from sigforge.layer7_evolution.research.snapshot import create_snapshot, load_snapshot_manifest


def test_create_snapshot_l1_only(tmp_path):
    from sigforge.layer7_evolution.research.microstructure import MicrostructureStore
    store = MicrostructureStore(tmp_path / "l1.db")
    store.ingest([{"symbol": "BTC/USDT", "ts_ms": 1000, "best_bid": 100.0,
                   "best_ask": 100.1, "source": "binance-ws:x"}])
    snap = create_snapshot(
        snapshot_dir=tmp_path / "snap",
        sol_klines=tmp_path / "klines.csv", sol_funding=tmp_path / "funding.csv",
        panel_db=tmp_path / "panel.db", label="spike-7d-engineering",
        l1_db=tmp_path / "l1.db",
        include_research_datasets=False,
    )
    assert "l1_book_ticker" in snap["datasets"]
    assert "sol_1h_klines" not in snap["datasets"]
    assert "fingerprint" in snap
    m = load_snapshot_manifest(tmp_path / "snap")
    assert m["fingerprint"] == snap["fingerprint"]
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/test_snapshot_l1_only.py -v`
Expected: FAIL（`TypeError`：不接受 `include_research_datasets`）。

- [ ] **Step 3: 最小实现（加性修改）**

在 `create_snapshot` 签名末尾追加 `include_research_datasets: bool = True`，并把研究数据集复制/摘要块包在 `if include_research_datasets:` 内（`sol_dir`/`panel_dir` 仅在该分支创建）。

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest tests/test_snapshot_l1_only.py tests/test_r0_l1_wiring.py -v`
Expected: 新增 PASS；`test_snapshot_with_l1_roundtrip_and_tamper` 等既有测试保持 PASS（默认路径）。

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer7_evolution/research/snapshot.py tests/test_snapshot_l1_only.py
git commit -m "feat(l1): additive l1-only snapshot mode for engineering spikes"
```

---

### Task 8: Spike audit 命令 + 运行手册

**Files:**
- Create: `src/sigforge/layer1_data/sources/bookticker/audit.py`
- Modify: `src/sigforge/layer1_data/sources/bookticker/cli.py`（`audit` 子命令接上实现）
- Create: `docs/ops/bookticker-7-day-spike-runbook.md`
- Test: `tests/test_bookticker_spike_pipeline.py`

**Interfaces:**
- Consumes: Task 6 的 `ingest_book_ticker_file(..., source=...)`、`expected_daily_files`、`coverage_audit`、`generate_probe_manifest`、`venue_verified_for_protocol`、`verify_probe_alignment`；Task 4 的 `load_day_manifest`；Task 7 的 `create_snapshot(include_research_datasets=False)`。
- Produces:
  - `build_spike_store(*, root, symbols: list[str], store_path, start_day: datetime, end_day: datetime, source: str) -> dict[str, Any]`：枚举 `expected_daily_files`（store 符号 `XXX/USDT` → exchange 符号 `XXXUSDT` 目录），逐日 `ingest_book_ticker_file`；返回 `{"days": N, "ingested": M, "rejected": K}`。
  - `run_spike_audit(*, root, store_path, symbols, start_day, end_day, snapshot_dir, source) -> dict[str, Any]`：执行 coverage → probes（fingerprint = 全部 day manifest 拼接的 SHA-256）→ venue gate → alignment → `create_snapshot(include_research_datasets=False)`；输出完整 evidence dict。
  - `spike_fingerprint(day_manifests: list[dict]) -> str`。

验收/运行手册要点（写入 runbook）：
1. Phase 0：`Get-PSDrive` 检查 ≥30 GB 可用；`python -m sigforge.layer1_data.sources.bookticker run --root data/l1_spike --symbols <19 exchange symbols>`。
2. 每日 seal：collector 日界自动 seal；如进程重启，手动 `seal` 子命令补 seal（不得覆盖已 seal 日）。
3. 7 天结束后：**让采集进程越过第 7 天 UTC 午夜再停止**（第 7 天在 rollover 时自动 seal；若未自动 seal，则在次日 00:00 UTC 后手动 `seal --day <D7>`）。部分日（未 seal）不参与审计。然后运行 `audit --root data/l1_spike --start 2026-08-21 --end 2026-08-27 --out data/l1_spike/spike-report.json`；`run_spike_audit` 对未 seal 日直接判 FAIL。
4. 验收标准（全部满足才 PASS）：
   - 19 symbols 每天均有文件且 `coverage_audit` overall=PASS（missing_days=0、monotonic=0、duplicate_ts=0、crossed=0、malformed=0、max_gap_ms ≤ 60_000）；
   - day manifest `manifest_id` 全部可复验，无 tamper；
   - `venue_verified_for_protocol` 对 spike probe manifest 返回 True，且 `verify_probe_alignment` `aligned == total`（staleness ≤ 60s）；
   - 任一日 FAIL → spike 整体 FAIL（fail-closed，不部分通过）。
   - `day_seal_failures` 非空 → spike 整体 FAIL。
5. 明确声明：spike snapshot = **engineering evidence only**，`label` 含 `engineering-only`；不进入 certification。

- [ ] **Step 1: 写失败测试（离线端到端）**

```python
import gzip, json
from datetime import datetime, timezone
from sigforge.layer1_data.sources.bookticker.audit import run_spike_audit, spike_fingerprint


def _day_csv(root, day_str, symbol):
    p = root / "binance-futures" / "book_ticker" / symbol / f"{symbol}-{day_str}.csv.gz"
    p.parent.mkdir(parents=True, exist_ok=True)
    header = "symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount\n"
    body = (f"{symbol},1000000,1000000,1,100.1,100.0,1\n"
            f"{symbol},2000000,2000000,1,100.1,100.0,1\n")
    with gzip.open(p, "wt", encoding="utf-8") as f:
        f.write(header + body)


def test_spike_audit_end_to_end(tmp_path):
    start = datetime(2026, 8, 21, tzinfo=timezone.utc)
    end = datetime(2026, 8, 22, tzinfo=timezone.utc)
    _day_csv(tmp_path, "2026-08-21", "BTCUSDT")
    _day_csv(tmp_path, "2026-08-22", "BTCUSDT")
    out = run_spike_audit(
        root=tmp_path, store_path=tmp_path / "spike.db",
        symbols=["BTC/USDT"], start_day=start, end_day=end,
        snapshot_dir=tmp_path / "snap",
        source="binance-ws:binance-usds-m-futures:book_ticker")
    assert out["coverage"]["overall"]["verdict"] == "PASS"
    assert out["venue_verified"] is True
    assert out["alignment"]["aligned"] == out["alignment"]["total"]
    assert out["snapshot"]["fingerprint"]
    assert out["snapshot"]["label"] == "spike-7d-engineering-only"


def test_spike_fingerprint_changes_with_data():
    a = {"manifest_id": "1"}; b = {"manifest_id": "2"}
    assert spike_fingerprint([a]) != spike_fingerprint([b])
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/test_bookticker_spike_pipeline.py -v`
Expected: FAIL（import error）。

- [ ] **Step 3: 最小实现**

`audit.py` 核心（完整代码见实现任务）：

```python
import hashlib, json
from datetime import datetime
from pathlib import Path
from typing import Any

from sigforge.layer7_evolution.research.l1_acquisition import (
    coverage_audit, expected_daily_files, generate_probe_manifest,
    ingest_book_ticker_file, venue_verified_for_protocol, verify_probe_alignment,
)
from sigforge.layer7_evolution.research.microstructure import MicrostructureStore
from sigforge.layer7_evolution.research.snapshot import create_snapshot
from sigforge.layer1_data.sources.bookticker.manifest import load_day_manifest


def spike_fingerprint(day_manifests: list[dict[str, Any]]) -> str:
    raw = json.dumps(day_manifests, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:24]


def _exchange(symbol: str) -> str:
    return symbol.replace("/", "")


def run_spike_audit(*, root, store_path, symbols, start_day, end_day,
                    snapshot_dir, source) -> dict[str, Any]:
    root = Path(root)
    store = MicrostructureStore(store_path)
    files_by_symbol: dict[str, list[Path]] = {}
    missing_by_symbol: dict[str, list[str]] = {}
    manifests: list[dict[str, Any]] = []
    for symbol in symbols:
        files, missing = expected_daily_files(
            _exchange(symbol), window_start_ms=..., window_end_ms=..., root=root)
        files_by_symbol[symbol] = files
        missing_by_symbol[symbol] = missing
        for f in files:
            ingest_book_ticker_file(store, f, source=source)
    for day in ...:  # start_day..end_day
        manifests.append(load_day_manifest(root, day))
    fp = spike_fingerprint(manifests)
    probe = generate_probe_manifest(
        dataset_fingerprint=fp, symbols=symbols,
        window_start_ms=..., window_end_ms=..., oos_start_ms=...,
        min_samples=50)
    cov = coverage_audit(symbols=symbols, window_start_ms=..., window_end_ms=...,
                         files_by_symbol=files_by_symbol,
                         missing_days_by_symbol=missing_by_symbol)
    verified, detail = venue_verified_for_protocol(store, probe)
    alignment = verify_probe_alignment(store, probe, max_staleness_ms=60_000)
    snap = create_snapshot(
        snapshot_dir=snapshot_dir, sol_klines="", sol_funding="", panel_db="",
        label="spike-7d-engineering-only", l1_db=store_path,
        probe_manifest=probe, coverage_audit=cov, acquisition_manifest=None,
        include_research_datasets=False)
    return {"coverage": cov, "venue_verified": verified,
            "venue_detail": detail, "alignment": alignment,
            "probe_manifest_id": probe["manifest_id"],
            "snapshot": snap}
```

（`window_start_ms`/`window_end_ms`/`oos_start_ms` 由实现任务按 spike 窗口换算；`expected_daily_files` 需要 exchange 符号目录布局，与 Task 3 `normalized_csv_path` 一致。）

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest tests/test_bookticker_spike_pipeline.py -v`
Expected: PASS (2 passed)。

- [ ] **Step 5: 写运行手册**

`docs/ops/bookticker-7-day-spike-runbook.md`：按上文“验收/运行手册要点”完整展开（含命令、监控、故障处理、验收矩阵、回滚/停止条件、明确非认证声明）。

- [ ] **Step 6: Commit**

```bash
git add src/sigforge/layer1_data/sources/bookticker/audit.py src/sigforge/layer1_data/sources/bookticker/cli.py docs/ops/bookticker-7-day-spike-runbook.md tests/test_bookticker_spike_pipeline.py
git commit -m "feat(l1): spike audit pipeline + 7-day runbook (engineering evidence only)"
```

---

### Task 9: 全量回归 + 7 天 spike 执行（操作阶段，需人工批准）

**Files:**
- 无新代码；产出 `data/l1_spike/spike-report.json` 与工程快照。

**Interfaces:**
- Consumes: Task 1–8 全部产物；`wave2a.PANEL_SYMBOLS`。

- [ ] **Step 1: 全量回归**

Run: `pytest tests/test_bookticker_rows.py tests/test_bookticker_gap.py tests/test_bookticker_worm.py tests/test_bookticker_manifest.py tests/test_bookticker_collector.py tests/test_bookticker_spike_pipeline.py tests/test_r0_l1_acquisition.py tests/test_r0_l1_wiring.py tests/test_r0_data_audit.py tests/test_research_governance.py -v`
Expected: 全部 PASS；Frozen Zone 相关测试不受影响。

- [ ] **Step 2: Frozen Zone / forbidden 审计**

Run: `git diff --stat`（应仅新增 `layer1_data/sources/bookticker/`、`tests/test_bookticker_*`、`tests/test_r0_l1_acquisition_source_param.py`、`tests/test_snapshot_l1_only.py`、`l1_acquisition.py` 与 `snapshot.py` 的加性改动）；`git diff src/sigforge/application src/sigforge/layer5_execution src/sigforge/contracts` 应为空。

- [ ] **Step 3: 磁盘与网络前置**

Run: `Get-PSDrive`（可用 ≥30 GB）；`python -m sigforge.layer1_data.sources.bookticker run --root data/l1_spike --symbols <19> --max-seconds 60`（1 分钟 smoke）。

- [ ] **Step 4: 启动 7 天采集**

Run: `python -m sigforge.layer1_data.sources.bookticker run --root data/l1_spike --symbols <19 exchange symbols>`
监控：watchdog 日志、每日 manifest seal、磁盘占用（预计 gzip 2–3 GB/天）。

- [ ] **Step 5: 7 天结束生成 spike 报告**

Run: `python -m sigforge.layer1_data.sources.bookticker audit --root data/l1_spike --start <D1> --end <D7> --out data/l1_spike/spike-report.json`

- [ ] **Step 6: 判定并归档**

按 runbook 验收矩阵判定 PASS/FAIL；PASS 时归档工程快照（`label=spike-7d-engineering-only`）并在报告中写明：**非认证证据**；`L1_STATUS`/`VENUE_COST_VERIFIED`/`CERTIFIED_CANDIDATE` 保持不变。

- [ ] **Step 7: Commit 报告**

```bash
git add data/l1_spike/spike-report.json
git commit -m "docs(l1): 7-day bookTicker self-collection spike report (engineering evidence)"
```

---

## Self-Review

**Spec coverage（对照用户要求与 Free L1 Discovery §11/§12）：**
- 19 symbols：Task 1/5/9（`PANEL_SYMBOLS` → exchange 格式）✅
- `/public/ws/*@bookTicker`：Task 5（组合流 `STREAM_BASE?streams=`，等价于 `/public/ws` 路由；2026-04-23 后唯一有效路径）✅
- 全量事件捕获：Task 1/3/5（不降采样，raw JSONL.gz + normalized CSV.gz）✅
- 断线重连：Task 5（退避 + watchdog + 连续失败 fail-closed）✅
- WORM/append-only：Task 3/4（按日旋转、seal 后拒绝覆盖）✅
- SHA-256 manifest：Task 4/8 ✅
- coverage audit：Task 8（复用 `coverage_audit`）✅
- probe alignment：Task 8（复用 `generate_probe_manifest`/`venue_verified_for_protocol`/`verify_probe_alignment`）✅
- 复用 `l1_acquisition`/`snapshot`：Task 6/7/8（仅加性参数）✅
- 不修改认证窗口/Gate：Global Constraints + Task 9 验收声明 ✅

**Placeholder scan：** `audit.py` 中 `...` 仅存在于计划草稿示意，实现任务内必须给出具体 `window_start_ms` 等换算（由 spike 窗口 `start_day`/`end_day` 计算，无 TBD）。

**Type consistency：** `ws_to_csv_row` 返回 `list[str] | None` 全链一致；`build_day_manifest` 的 `manifest_id` 与 `load_day_manifest` 复验一致；`run_spike_audit` 的 `source` 字符串格式 `binance-ws:binance-usds-m-futures:book_ticker` 在 Task 6 测试与 Task 8 测试中一致。
