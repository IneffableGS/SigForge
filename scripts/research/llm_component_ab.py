"""Prospective A/B of the LLM components in analyze (OI-27, HG-OPEN-1025; research only).

A historical replay cannot judge the LLM components: news, sentiment and the
LLM's own knowledge are not point-in-time, so a replayed decision would see the
future. This tool runs both variants at the same moment instead and scores them
once the horizon has passed:

- ``record``: for each symbol, analyze with ``analyze_fast`` (no LLM debate,
  no news LLM, no scenario) and with the deep profile (``single_deep`` by
  default) on the same bar; append one row per variant to
  ``data/research/llm_ab/records.jsonl``. The run does not write the signal /
  forecast / evaluation stores and publishes no trade intent.
- ``evaluate``: for rows whose horizon has passed, fetch the closing price at
  ``recorded_at + horizon_hours`` and score each variant's direction
  (bullish +1 / bearish -1 / neutral 0) against the realized return; paired
  rows (same symbol and batch) are compared with an exact McNemar test.
  Each variant's *action* is scored too: open_long / open_short earn the
  signed return minus the conservative round-trip cost, anything else (hold,
  ...) earns 0, and the per-pair net differences get an exact sign test. The
  deep profile mostly keeps the direction and changes the action (open -> hold),
  which the direction score alone cannot see.

Each deep run costs its LLM calls; schedule it deliberately.

Usage:
    python scripts/research/llm_component_ab.py record --symbols BTC/USDT ETH/USDT
    python scripts/research/llm_component_ab.py evaluate --out data/research/llm_ab/report.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import time
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

RECORDS = Path("data/research/llm_ab/records.jsonl")
FAST = "analyze_fast"
_DIRECTION = {"bullish": 1, "bearish": -1, "neutral": 0}
_POSITION = {"open_long": 1, "open_short": -1}  # every other action opens nothing


async def _record(symbols: list[str], deep_profile: str, horizon_hours: int) -> list[dict]:
    from sigforge.application.factory import AnalyzeService, build_app
    from sigforge.core.config.bootstrap import bootstrap_env
    from sigforge.intelligence.llm_client import llm_configured

    bootstrap_env()  # same .env loading as `sf`; without a key every LLM step falls back silently
    if not llm_configured():
        raise SystemExit("LLM not configured: the deep variant would equal the fast one; nothing recorded")
    app = build_app("paper")
    # A/B runs must not feed the stores that learn from live analyses.
    app.signal_store = None
    app.forecast_store = None
    app.evaluation_ledger = None
    service = AnalyzeService(app)
    batch = uuid.uuid4().hex[:12]
    rows = []
    for symbol in symbols:
        for profile in (FAST, deep_profile):
            result = await service.analyze(symbol, profile=profile, publish_trade_intent=False)
            core = result.report.core_conclusion if result.report else None
            bars = result.snapshot.ohlcv
            rows.append({
                "batch": batch,
                "recorded_at": datetime.now(timezone.utc).isoformat(),
                "bar_ts_ms": bars[-1].timestamp if bars else None,
                "price": bars[-1].close if bars else None,
                "symbol": symbol,
                "profile": profile,
                "trace_id": result.trace_id,
                "bias": core.bias if core else None,
                "confidence": core.confidence if core else None,
                "action": getattr(result.decision, "action", None),
                "debate_summary": (getattr(result.state.get("debate"), "summary", "") or "")[:200],
                "horizon_hours": horizon_hours,
            })
    RECORDS.parent.mkdir(parents=True, exist_ok=True)
    with RECORDS.open("a", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return rows


def _urlopen_json(url: str, *, retries: int = 3) -> list:
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=20) as resp:
                return json.loads(resp.read())
        except OSError:
            if attempt == retries - 1:
                raise
            time.sleep(1.5 * (attempt + 1))
    return []


def _close_at(symbol: str, at_ms: int) -> float | None:
    """Close of the 1h bar containing ``at_ms`` (public Binance Vision klines)."""
    url = ("https://data-api.binance.vision/api/v3/klines?symbol=" + symbol.replace("/", "")
           + f"&interval=1h&startTime={at_ms - 3_600_000}&limit=2")
    bars = _urlopen_json(url)
    for bar in bars:
        if bar[0] <= at_ms < bar[0] + 3_600_000:
            return float(bar[4])
    return None


_DEFAULT_CLOSE_AT = _close_at


def _prefetch_1h_closes(rows: list[dict], now: datetime) -> dict[tuple[str, int], float]:
    """Batch-fetch 1h bar closes for all due rows (avoids hundreds of single-row HTTP calls)."""
    by_sym: dict[str, list[int]] = {}
    for row in rows:
        due = datetime.fromisoformat(row["recorded_at"]) + timedelta(hours=row["horizon_hours"])
        if due > now or row["price"] is None or row["bar_ts_ms"] is None:
            continue
        by_sym.setdefault(row["symbol"], []).append(row["bar_ts_ms"] + row["horizon_hours"] * 3_600_000)
    closes: dict[tuple[str, int], float] = {}
    for sym, targets in sorted(by_sym.items()):
        cur = min(targets) - 3_600_000
        hi = max(targets) + 3_600_000
        pair = sym.replace("/", "")
        while cur <= hi:
            bars = _urlopen_json(
                f"https://data-api.binance.vision/api/v3/klines?symbol={pair}&interval=1h&startTime={cur}&limit=1000"
            )
            if not bars:
                break
            for bar in bars:
                closes[(sym, int(bar[0]))] = float(bar[4])
            cur = int(bars[-1][0]) + 3_600_000
            if len(bars) < 1000:
                break
    return closes


def _mcnemar_p(b: int, c: int) -> float | None:
    n = b + c
    if n == 0:
        return None
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def _evaluate(out: Path) -> dict:
    rows = [json.loads(line) for line in RECORDS.read_text(encoding="utf-8").splitlines() if line.strip()]
    from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS

    cost = PRODUCTION_CONSERVATIVE_TCA_BPS / 1e4  # all-in round trip per opened position
    now = datetime.now(timezone.utc)
    prefetched = _prefetch_1h_closes(rows, now) if _close_at is _DEFAULT_CLOSE_AT else None
    scored = []
    for row in rows:
        due = datetime.fromisoformat(row["recorded_at"]) + timedelta(hours=row["horizon_hours"])
        if due > now or row["price"] is None or row["bar_ts_ms"] is None:
            continue
        target_ms = row["bar_ts_ms"] + row["horizon_hours"] * 3_600_000
        if prefetched is not None:
            later = prefetched.get((row["symbol"], (target_ms // 3_600_000) * 3_600_000))
        else:
            later = _close_at(row["symbol"], target_ms)
        if later is None:
            continue
        realized = later / row["price"] - 1
        sign = _DIRECTION.get(row["bias"] or "", 0)
        position = _POSITION.get(row.get("action") or "", 0)
        scored.append({**row, "realized_return": realized,
                       "correct": None if sign == 0 else (sign * realized > 0),
                       "signed_return": sign * realized,
                       "net_return": position * realized - (cost if position else 0.0),
                       "trades": position != 0})
    by_profile: dict[str, dict] = {}
    for profile in sorted({r["profile"] for r in scored}):
        mine = [r for r in scored if r["profile"] == profile]
        directional = [r for r in mine if r["correct"] is not None]
        by_profile[profile] = {
            "rows": len(mine),
            "directional": len(directional),
            "hit_rate": (sum(r["correct"] for r in directional) / len(directional)) if directional else None,
            "mean_signed_return": (sum(r["signed_return"] for r in mine) / len(mine)) if mine else None,
            "positions_opened": sum(r["trades"] for r in mine),
            "mean_net_return_after_cost": (sum(r["net_return"] for r in mine) / len(mine)) if mine else None,
        }
    pairs: dict[tuple, dict] = {}
    for r in scored:
        pairs.setdefault((r["batch"], r["symbol"]), {})[r["profile"]] = r
    b = c = 0  # b: only fast right, c: only deep right
    deep_better = fast_better = ties = 0
    diffs: list[float] = []
    for pair in pairs.values():
        fast = pair.get(FAST)
        deep = next((v for k, v in pair.items() if k != FAST), None)
        if fast and deep:
            diff = deep["net_return"] - fast["net_return"]
            diffs.append(diff)
            deep_better += diff > 0
            fast_better += diff < 0
            ties += diff == 0
        if not fast or not deep or fast["correct"] is None or deep["correct"] is None:
            continue
        b += fast["correct"] and not deep["correct"]
        c += deep["correct"] and not fast["correct"]
    report = {
        "generated_at_utc": now.isoformat(),
        "records": len(rows),
        "scored": len(scored),
        "by_profile": by_profile,
        "paired_mcnemar": {"only_fast_correct": b, "only_deep_correct": c, "p_two_sided": _mcnemar_p(b, c)},
        "paired_action_net": {
            "pairs": len(diffs), "deep_better": deep_better, "fast_better": fast_better, "ties": ties,
            "mean_diff_bps": (sum(diffs) / len(diffs) * 1e4) if diffs else None,
            "p_two_sided_sign_test": _mcnemar_p(fast_better, deep_better),
            "cost_bps_per_opened_position": PRODUCTION_CONSERVATIVE_TCA_BPS,
        },
        "note": "Prospective, same-moment comparison; small samples decide nothing.",
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    rec = sub.add_parser("record")
    rec.add_argument("--symbols", nargs="+", default=["BTC/USDT", "ETH/USDT"])
    rec.add_argument("--deep-profile", default="single_deep")
    rec.add_argument("--horizon-hours", type=int, default=12)
    ev = sub.add_parser("evaluate")
    ev.add_argument("--out", type=Path, default=Path("data/research/llm_ab/report.json"))
    args = ap.parse_args()
    if args.cmd == "record":
        for row in asyncio.run(_record(args.symbols, args.deep_profile, args.horizon_hours)):
            print(f"{row['symbol']:9s} {row['profile']:12s} bias={row['bias']} conf={row['confidence']} "
                  f"action={row['action']} price={row['price']}")
        return 0
    print(json.dumps(_evaluate(args.out), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
