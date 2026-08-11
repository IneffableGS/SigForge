"""P0-C: `sig-forge candidate` - offline research universe->candidate scan."""

from __future__ import annotations

import argparse
import json

from sigforge.application.opportunity_service import run_candidate_selection
from sigforge.core.config.settings import load_sigforge_settings


def cmd_candidate(args: argparse.Namespace) -> int:
    from pathlib import Path

    data_dir = Path(args.data_dir or "data")
    settings = load_sigforge_settings(args.config_dir or "config")
    if args.refresh_universe:
        from sigforge.layer0_universe.service import UniverseService

        UniverseService(settings, data_dir).refresh(fetch_tickers=True)
    result = run_candidate_selection(
        settings,
        data_dir,
        profile_name=args.profile,
        top_k=args.top,
        panel_db=args.panel_db,
        universe_contract=args.universe_contract,
        exchange=args.exchange,
        timeframe=args.timeframe,
        min_volume_usdt=args.min_volume_usdt,
    )
    if args.json:
        print(json.dumps(result.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        p = result.universe_provenance
        print(
            f"candidate profile={result.profile} ts={result.ts or '-'} "
            f"scanned={p.symbols_scanned} fresh={p.fresh} "
            f"universe={p.universe_version}"
        )
        for c in result.candidates:
            score = c.composite_score if c.composite_score is not None else 0.0
            print(f"{c.candidate_rank:3}. {c.symbol:16} score={score:+.4f} {c.selection_reason}")
        if result.rejected:
            print(f"rejected: {len(result.rejected)}")
            for r in result.rejected[:10]:
                print(f"  - {r['symbol']}: {r['reason']}")
    return 0


def register_parsers(sub: argparse._SubParsersAction) -> None:
    candidate = sub.add_parser(
        "candidate",
        help="P0-C: offline research universe->ranking->candidate selection (read-only)",
    )
    candidate.add_argument("--profile", default="universe_momentum")
    candidate.add_argument("--top", type=int, default=None)
    candidate.add_argument("--panel-db", dest="panel_db", default=None,
                           help="factor panel db (default: data/factor_panel_phase13.db)")
    candidate.add_argument("--universe-contract", dest="universe_contract", default=None)
    candidate.add_argument("--exchange", default="binance")
    candidate.add_argument("--timeframe", default="4h")
    candidate.add_argument("--min-volume-usdt", dest="min_volume_usdt", type=float, default=None)
    candidate.add_argument("--refresh-universe", action="store_true",
                           help="refresh universe caches first (network)")
    candidate.add_argument("--config-dir", dest="config_dir", default=None)
    candidate.add_argument("--data-dir", dest="data_dir", default=None)
    candidate.add_argument("--json", action="store_true")


def dispatch(command: str, args: argparse.Namespace) -> int | None:
    if command == "candidate":
        return cmd_candidate(args)
    return None
