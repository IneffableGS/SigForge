from __future__ import annotations

import argparse
import asyncio
import json

from sigforge.cli.helpers import analysis_app
from sigforge.layer2_factor.engine import FactorEngine
from sigforge.layer2_factor.ic import compute_ic_from_store
from sigforge.layer2_factor.profiles import resolve_profile
from sigforge.layer2_factor.registry import ALL_FACTOR_IDS


def _parse_window_days(raw: str) -> int:
    raw = raw.strip().lower().rstrip("d")
    return max(1, int(raw))


def _needs_daily(profile) -> bool:
    return any(s in profile.factor_sets for s in ("onchain", "news"))


async def cmd_factor_compute(args: argparse.Namespace) -> int:
    app = analysis_app()
    engine = FactorEngine(app)
    profile = resolve_profile(app.settings, args.profile)
    symbols = engine._resolve_symbols(profile)  # noqa: SLF001
    if args.limit:
        symbols = symbols[: args.limit]
    tier = "all" if args.with_daily or _needs_daily(profile) else "fast"
    ts, panel = await engine.compute(
        symbols,
        profile=profile,
        timeframe=args.timeframe,
        tier=tier,
    )
    print(f"computed {len(panel)} symbols @ {ts} (tier={tier})")
    if args.json:
        print(json.dumps({"ts": ts, "tier": tier, "panel": panel}, ensure_ascii=False, indent=2))
    return 0


async def cmd_factor_daily(args: argparse.Namespace) -> int:
    app = analysis_app()
    engine = FactorEngine(app)
    profile = resolve_profile(app.settings, args.profile)
    symbols = engine._resolve_symbols(profile)  # noqa: SLF001
    if args.limit:
        symbols = symbols[: args.limit]
    ts, panel = await engine.compute_daily(symbols, timeframe=args.timeframe)
    print(f"daily batch {len(panel)} symbols @ {ts}")
    if args.json:
        print(json.dumps({"ts": ts, "panel": panel}, ensure_ascii=False, indent=2))
    return 0


def cmd_factor_ic(args: argparse.Namespace) -> int:
    app = analysis_app()
    engine = FactorEngine(app)
    window = _parse_window_days(args.window)
    factor_ids = [args.factor] if args.factor else ALL_FACTOR_IDS[:12]
    results = []
    for fid in factor_ids:
        res = compute_ic_from_store(
            engine.store,
            exchange=app.settings.universe.exchange,
            factor_id=fid,
            horizon=args.horizon,
            window_days=window,
        )
        results.append(res.model_dump())
        if not args.json:
            ic_val = res.ic_mean if res.ic_mean is not None else "n/a"
            ir_val = res.ic_ir if res.ic_ir is not None else "n/a"
            print(f"{fid:24} IC={ic_val!s:>8} IR={ir_val!s:>8} n={res.sample_n}")
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


async def cmd_factor_rank(args: argparse.Namespace) -> int:
    app = analysis_app()
    engine = FactorEngine(app)
    profile = resolve_profile(app.settings, args.profile)
    symbols = engine._resolve_symbols(profile)  # noqa: SLF001
    if args.limit:
        symbols = symbols[: args.limit]
    tier = "all" if args.with_daily or _needs_daily(profile) else "fast"
    ts, panel = await engine.compute(
        symbols,
        profile=profile,
        timeframe=args.timeframe,
        tier=tier,
    )
    ranked = engine.rank(
        panel,
        profile_name=args.profile or app.settings.analysis.default_profile,
        profile=profile,
        ts=ts,
        timeframe=args.timeframe or app.settings.factor_lab.default_timeframe,
        top=args.top,
    )
    if args.json:
        print(json.dumps(ranked.model_dump(), ensure_ascii=False, indent=2))
    else:
        for i, row in enumerate(ranked.rows, 1):
            score = row.composite_score if row.composite_score is not None else 0.0
            print(f"{i:3}. {row.symbol:16} score={score:+.4f}")
    return 0


def register_parsers(sub: argparse._SubParsersAction) -> None:
    factor = sub.add_parser("factor", help="因子实验室：compute / daily / ic / rank")
    factor_sub = factor.add_subparsers(dest="factor_command", required=True)

    comp = factor_sub.add_parser("compute", help="批量计算因子面板")
    comp.add_argument("--profile", default=None, help="analysis profile 名称")
    comp.add_argument("--timeframe", "-t", default=None)
    comp.add_argument("--limit", type=int, default=None, help="最多处理币种数")
    comp.add_argument("--with-daily", action="store_true", help="含链上/新闻日频批处理")
    comp.add_argument("--json", action="store_true")

    daily = factor_sub.add_parser("daily", help="链上+新闻日频批处理")
    daily.add_argument("--profile", default="factor_research")
    daily.add_argument("--timeframe", "-t", default=None)
    daily.add_argument("--limit", type=int, default=None)
    daily.add_argument("--json", action="store_true")

    ic = factor_sub.add_parser("ic", help="因子 IC / IR 汇总")
    ic.add_argument("--horizon", default="4h")
    ic.add_argument("--window", default="30d", help="滚动窗口天数，如 30d")
    ic.add_argument("--factor", default=None, help="单因子 id")
    ic.add_argument("--json", action="store_true")

    rank = factor_sub.add_parser("rank", help="按 profile 权重排序")
    rank.add_argument("--profile", default=None)
    rank.add_argument("--timeframe", "-t", default=None)
    rank.add_argument("--top", type=int, default=30)
    rank.add_argument("--limit", type=int, default=None, help="计算阶段最多币种数")
    rank.add_argument("--with-daily", action="store_true")
    rank.add_argument("--json", action="store_true")


def dispatch(command: str, args: argparse.Namespace) -> int | None:
    if command != "factor":
        return None
    cmd = args.factor_command
    if cmd == "compute":
        return asyncio.run(cmd_factor_compute(args))
    if cmd == "daily":
        return asyncio.run(cmd_factor_daily(args))
    if cmd == "ic":
        return cmd_factor_ic(args)
    if cmd == "rank":
        return asyncio.run(cmd_factor_rank(args))
    return 1
