from __future__ import annotations

import re
import sys
from typing import Literal

from sigforge.application.factory import SigForgeApp
from sigforge.application.universe_helpers import universe_service_for
from sigforge.cli.helpers import display_symbol

PickMode = Literal["single", "multi"]


def normalize_user_symbol(raw: str, *, quote: str = "USDT") -> str:
    """Turn user input into CCXT-style BASE/QUOTE (e.g. sol → SOL/USDT)."""
    s = raw.strip().upper().replace(" ", "")
    if not s:
        return ""
    if ":" in s:
        s = s.split(":", 1)[0]
    if "/" in s:
        base, q = s.split("/", 1)
        return f"{base}/{q.upper()}"
    q = quote.upper()
    if s.endswith(q) and len(s) > len(q):
        return f"{s[: -len(q)]}/{q}"
    return f"{s}/{q}"


def top_symbols_by_volume(app: SigForgeApp, *, limit: int = 10) -> list[str]:
    svc = universe_service_for(app)
    u = app.settings.universe if app.settings else None
    quote = (u.quote if u else "USDT").upper()

    def _rank(symbols: list[str], volumes: dict[str, float]) -> list[str]:
        if volumes:
            ranked = sorted(
                [s for s in symbols if s in volumes],
                key=lambda s: volumes[s],
                reverse=True,
            )
            if ranked:
                return ranked[:limit]
        return symbols[:limit]

    symbols = svc.load_filtered_symbols()
    volumes = svc.ticker_volumes()
    top = _rank(symbols, volumes)
    if len(top) >= min(limit, len(symbols)):
        return top[:limit]

    try:
        svc.refresh(fetch_tickers=True)
        symbols = svc.load_filtered_symbols()
        volumes = svc.ticker_volumes()
    except Exception:  # noqa: BLE001 — fall back to cached/alphabetic list
        pass
    return _rank(symbols, volumes)


def all_universe_symbols(app: SigForgeApp, *, refresh_if_empty: bool = True) -> list[str]:
    """All Binance swap symbols after universe filters (see sigforge.yaml universe.filters)."""
    svc = universe_service_for(app)
    symbols = svc.load_filtered_symbols()
    if not symbols and refresh_if_empty:
        try:
            symbols = svc.refresh(fetch_tickers=True)
        except Exception:  # noqa: BLE001
            symbols = svc.load_filtered_symbols()
    return list(symbols)


def resolve_in_universe(app: SigForgeApp, symbol: str) -> str | None:
    svc = universe_service_for(app)
    pool = set(svc.load_filtered_symbols())
    if symbol in pool:
        return symbol

    try:
        svc.refresh(fetch_tickers=False)
        pool = set(svc.load_filtered_symbols())
        if symbol in pool:
            return symbol
    except Exception:  # noqa: BLE001
        pass

    base = symbol.split("/", 1)[0]
    matches = [s for s in pool if s.startswith(f"{base}/")]
    if len(matches) == 1:
        return matches[0]
    return None


def _format_volume(app: SigForgeApp, symbol: str) -> str:
    vol = universe_service_for(app).ticker_volumes().get(symbol)
    if vol is None or vol <= 0:
        return ""
    if vol >= 1_000_000_000:
        return f"  ({vol / 1e9:.2f}B USDT)"
    if vol >= 1_000_000:
        return f"  ({vol / 1e6:.0f}M USDT)"
    return f"  ({vol / 1e3:.0f}K USDT)"


def _print_menu(app: SigForgeApp, top: list[str], *, mode: PickMode) -> None:
    u = app.settings.universe if app.settings else None
    exchange = u.exchange if u else "binance"
    market = u.market_type if u else "swap"
    quote = u.quote if u else "USDT"
    universe_n = len(all_universe_symbols(app, refresh_if_empty=False))
    print(f"\n{exchange.upper()} {market} · {quote} 永续 — 24h 成交额 Top {len(top)}")
    print("─" * 48)
    for i, sym in enumerate(top, start=1):
        print(f"  {i:2}. {display_symbol(sym)}{_format_volume(app, sym)}")
    print("─" * 48)
    if mode == "multi":
        print(f"  u. universe 全量（当前 {universe_n} 个，受 config 过滤规则限制）")
        print("  a. 全选以上 Top 10")
        print("  o. 其他（手动输入，可逗号分隔多个）")
        print("  输入示例: 1,3,5  或  u  或  a  或  o")
    else:
        print("  o. 其他（手动输入，如 SOL 或 SOL/USDT）")
        print("  输入序号 1–10，或 o")
    print()


def _confirm_universe_full(count: int) -> bool:
    if count <= 0:
        return False
    if count <= 15:
        return True
    ans = input(f"将扫描 {count} 个合约（每轮约 1–3 分钟/币），确认？[y/N]: ").strip().lower()
    return ans in {"y", "yes", "是"}


def _pick_universe_full(app: SigForgeApp) -> list[str]:
    symbols = all_universe_symbols(app)
    if not symbols:
        print("universe 为空，请先运行: sig-forge universe refresh", file=sys.stderr)
        return []
    if not _confirm_universe_full(len(symbols)):
        print("已取消 universe 全量。")
        return interactive_pick_symbols(app, mode="multi")
    print(f"已选择 universe 全量: {len(symbols)} 个合约")
    return symbols


def _read_other_symbols(app: SigForgeApp, *, multi: bool) -> list[str]:
    quote = (app.settings.universe.quote if app.settings and app.settings.universe else "USDT")
    while True:
        raw = input("输入合约符号: ").strip()
        if not raw:
            print("请输入有效符号。")
            continue
        parts = [p.strip() for p in re.split(r"[,，\s]+", raw) if p.strip()] if multi else [raw]
        resolved: list[str] = []
        ok = True
        for part in parts:
            sym = normalize_user_symbol(part, quote=quote)
            hit = resolve_in_universe(app, sym)
            if hit is None:
                print(f"未找到 Binance 合约: {sym}（请检查拼写或运行 sig-forge universe refresh）")
                ok = False
                break
            resolved.append(hit)
        if ok and resolved:
            return list(dict.fromkeys(resolved))


def interactive_pick_symbols(app: SigForgeApp, *, mode: PickMode = "single") -> list[str]:
    """Terminal menu: Top 10 by volume + other / multi-select."""
    top = top_symbols_by_volume(app, limit=10)
    if not top:
        print("无法加载 Binance 合约列表，请先运行: sig-forge universe refresh", file=sys.stderr)
        if mode == "single":
            sym = _read_other_symbols(app, multi=False)
            return sym[:1]
        return _read_other_symbols(app, multi=True)

    _print_menu(app, top, mode=mode)
    prompt = "请选择: " if mode == "multi" else "请选择 [1-10/o]: "

    while True:
        choice = input(prompt).strip().lower()
        if not choice:
            continue

        if mode == "multi" and choice in {"a", "all", "*"}:
            return list(top)

        if mode == "multi" and choice in {"u", "universe", "全量", "全部"}:
            picked = _pick_universe_full(app)
            if picked:
                return picked
            continue

        if choice in {"o", "other", "其他"}:
            return _read_other_symbols(app, multi=(mode == "multi"))

        if mode == "single":
            if choice.isdigit():
                idx = int(choice)
                if 1 <= idx <= len(top):
                    return [top[idx - 1]]
            print("无效输入，请输入 1–10 或 o。")
            continue

        # multi: 1,3,5
        tokens = [t.strip() for t in re.split(r"[,，\s]+", choice) if t.strip()]
        picked: list[str] = []
        bad = False
        for tok in tokens:
            if not tok.isdigit():
                bad = True
                break
            idx = int(tok)
            if not (1 <= idx <= len(top)):
                bad = True
                break
            sym = top[idx - 1]
            if sym not in picked:
                picked.append(sym)
        if bad or not picked:
            print("无效输入，请输入如 1,3,5、u、a 或 o。")
            continue
        return picked
