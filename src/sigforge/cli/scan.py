from __future__ import annotations

import argparse
import asyncio
import json

from sigforge.cli.helpers import analysis_app
from sigforge.application.factor_engine import FactorEngine


async def cmd_scan(args: argparse.Namespace) -> int:
    app = analysis_app()
    engine = FactorEngine(app)
    from sigforge.application.whitelist_sync import get_whitelist_syncer

    result = await engine.scan(
        profile=args.profile,
        timeframe=args.timeframe,
        dry_run=args.dry_run,
        top=args.top,
        with_daily=not args.no_daily,
        sync_whitelist=args.sync_whitelist,
        apply_ft_config=args.apply_ft_config,
        whitelist_sync=get_whitelist_syncer() if args.sync_whitelist else None,
    )
    if args.json:
        print(json.dumps(result.model_dump(), ensure_ascii=False, indent=2))
    else:
        print(f"profile={result.profile} scanned={result.symbols_scanned} ts={result.ts}")
        for i, row in enumerate(result.ranked, 1):
            score = row.composite_score if row.composite_score is not None else 0.0
            print(f"{i:3}. {row.symbol:16} score={score:+.4f}")
        if result.deep_analyzed:
            print(f"deep analyzed: {', '.join(result.deep_analyzed)}")
    return 0


def register_parsers(sub: argparse._SubParsersAction) -> None:
    scan = sub.add_parser("scan", help="全市场因子扫描（可选 Top-K 深分析）")
    scan.add_argument("--profile", default=None, help="analysis profile，默认 config 中 default_profile")
    scan.add_argument("--timeframe", "-t", default=None)
    scan.add_argument("--top", type=int, default=None, help="输出榜单长度")
    scan.add_argument("--dry-run", action="store_true", help="仅因子排序，不跑 analyze")
    scan.add_argument("--no-daily", action="store_true", help="跳过链上/新闻日频批处理")
    scan.add_argument("--sync-whitelist", action="store_true", help="将 Top-K 写入 freqtrade whitelist")
    scan.add_argument("--apply-ft-config", action="store_true", help="同步 patch FT config pair_whitelist")
    scan.add_argument("--json", action="store_true")


def dispatch(command: str, args: argparse.Namespace) -> int | None:
    if command == "scan":
        return asyncio.run(cmd_scan(args))
    return None
