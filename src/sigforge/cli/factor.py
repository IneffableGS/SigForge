from __future__ import annotations

import argparse
import asyncio
import json

from sigforge.cli.helpers import analysis_app
from sigforge.application.factor_engine import FactorEngine
from sigforge.layer2_factor.ic import compute_ic_from_store
from sigforge.layer2_factor.leaderboard import save_leaderboard
from sigforge.layer2_factor.profiles import resolve_profile
from sigforge.layer2_factor.registry import ALL_FACTOR_IDS, factor_ids_for_sets
from sigforge.layer2_factor.research import (
    build_factor_report,
    build_ic_heatmap,
    build_leaderboard,
    build_quintile_series,
    factor_correlation_matrix,
)
from sigforge.layer2_factor.mining.gp import mine_gp_factors
from sigforge.layer2_factor.neutralize import neutralize_against_benchmark
from sigforge.layer2_factor.portfolio_backtest import run_portfolio_backtest


def _parse_window_days(raw: str) -> int:
    raw = raw.strip().lower().rstrip("d")
    return max(1, int(raw))


def _needs_daily(profile) -> bool:
    return any(s in profile.factor_sets for s in ("onchain", "news"))


def _fmt(v: float | None, digits: int = 4) -> str:
    if v is None:
        return "n/a"
    return f"{v:.{digits}f}"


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
            window_unit=getattr(args, "window_unit", "points"),
        )
        results.append(res.model_dump())
        if not args.json:
            ic_val = res.ic_mean if res.ic_mean is not None else "n/a"
            ir_val = res.ic_ir if res.ic_ir is not None else "n/a"
            print(f"{fid:24} IC={ic_val!s:>8} IR={ir_val!s:>8} n={res.sample_n}")
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


def cmd_factor_report(args: argparse.Namespace) -> int:
    app = analysis_app()
    engine = FactorEngine(app)
    window = _parse_window_days(args.window)
    factor_id = args.factor or "return_7d"
    report = build_factor_report(
        engine.store,
        exchange=app.settings.universe.exchange,
        factor_id=factor_id,
        horizon=args.horizon,
        window_days=window,
        include_ic_series=args.ic_series,
        decay_horizons=app.settings.factor_lab.forward_horizons,
        include_value_distribution=True,
    )
    if args.json:
        print(json.dumps(report.model_dump(), ensure_ascii=False, indent=2))
        return 0

    q = report.quintiles
    d = report.decay
    print(f"Factor report: {factor_id}  horizon={args.horizon}  window={window}d")
    print(f"  IC mean={_fmt(report.ic.ic_mean)}  IR={_fmt(report.ic.ic_ir)}  hit={_fmt(report.ic.hit_rate)}  n={report.ic.sample_n}")
    print(f"  Quintile ts={q.ts_count}  Q1={_fmt(q.q1_mean)}  Q5={_fmt(q.q5_mean)}  spread={_fmt(q.long_short_spread)}")
    print(f"  Decay recent={_fmt(d.recent_ic_mean)}  prior={_fmt(d.prior_ic_mean)}  delta={_fmt(d.decay_delta)}")
    if report.message:
        print(f"  note: {report.message}")
    return 0


def cmd_factor_correlate(args: argparse.Namespace) -> int:
    app = analysis_app()
    engine = FactorEngine(app)
    window = _parse_window_days(args.window)
    if args.factors:
        factor_ids = [f.strip() for f in args.factors.split(",") if f.strip()]
    else:
        profile = resolve_profile(app.settings, args.profile)
        factor_ids = factor_ids_for_sets(profile.factor_sets)

    result = factor_correlation_matrix(
        engine.store,
        exchange=app.settings.universe.exchange,
        factor_ids=factor_ids,
        window_days=window,
        threshold=args.threshold,
    )
    if args.json:
        print(json.dumps(result.model_dump(), ensure_ascii=False, indent=2))
        return 0

    print(f"Correlation matrix (ts={result.sample_ts}, threshold={args.threshold})")
    for pair in result.redundant_pairs:
        print(f"  redundant: {pair.factor_a} ~ {pair.factor_b}  r={pair.correlation:+.3f}")
    if not result.redundant_pairs:
        print("  (no pairs above threshold)")
    return 0


def cmd_factor_leaderboard(args: argparse.Namespace) -> int:
    app = analysis_app()
    engine = FactorEngine(app)
    window = _parse_window_days(args.window)
    profile_name = args.profile or app.settings.analysis.default_profile
    profile = resolve_profile(app.settings, profile_name)
    factor_ids = factor_ids_for_sets(profile.factor_sets)

    board = build_leaderboard(
        engine.store,
        exchange=app.settings.universe.exchange,
        profile=profile_name,
        factor_ids=factor_ids,
        horizon=args.horizon,
        window_days=window,
        top=args.top,
        sort=args.sort,
        correlate_threshold=args.threshold,
        decay_halt_delta=app.settings.factor_lab.ic_decay_halt_delta,
    )
    if args.save:
        path = save_leaderboard(app, board)
        print(f"saved {path}")

    if args.json:
        print(json.dumps(board.model_dump(), ensure_ascii=False, indent=2))
        return 0

    print(f"Leaderboard profile={profile_name} sort={args.sort} horizon={args.horizon}")
    for i, row in enumerate(board.rows, 1):
        print(
            f"{i:3}. {row.factor_id:24} IR={_fmt(row.ic_ir)}  spread={_fmt(row.long_short_spread)}  "
            f"decay={_fmt(row.decay_delta)} [{row.decay_flag}]  n={row.sample_n}"
        )
    return 0


async def cmd_factor_hypothesis(args: argparse.Namespace) -> int:
    from sigforge.layer3_research.hypothesis import evaluate_hypothesis, generate_factor_hypothesis

    app = analysis_app()
    window = _parse_window_days(args.window)
    snapshot = await app.hub.get_snapshot(args.symbol)
    hypothesis = await generate_factor_hypothesis(
        args.symbol,
        snapshot,
        snapshot.news,
        use_llm=not args.no_llm,
    )
    engine = FactorEngine(app)
    evaluation = evaluate_hypothesis(
        engine.store,
        hypothesis,
        exchange=app.settings.universe.exchange,
        horizon=args.horizon,
        window_days=window,
        min_ic=app.settings.factor_lab.gp_min_ic,
    )
    if args.json:
        print(
            json.dumps(
                {
                    "hypothesis": hypothesis.__dict__,
                    "evaluation": evaluation.__dict__,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    print(f"Hypothesis [{hypothesis.source}] factor={hypothesis.factor_id}")
    print(f"  {hypothesis.description}")
    print(f"  rationale: {hypothesis.rationale}")
    gate = "PASS" if evaluation.passed else "FAIL"
    print(
        f"  IC={_fmt(evaluation.ic_mean)} IR={_fmt(evaluation.ic_ir)} "
        f"decay={_fmt(evaluation.decay_delta)} n={evaluation.sample_n} [{gate}]"
    )
    if evaluation.message:
        print(f"  note: {evaluation.message}")
    return 0


def cmd_factor_mine(args: argparse.Namespace) -> int:
    from sigforge.layer2_factor.mining.ingest import ingest_and_compute_ic

    app = analysis_app()
    engine = FactorEngine(app)
    window = _parse_window_days(args.window)
    profile = resolve_profile(app.settings, args.profile)
    base_ids = factor_ids_for_sets(profile.factor_sets)
    if args.factors:
        base_ids = [f.strip() for f in args.factors.split(",") if f.strip()]

    try:
        results = mine_gp_factors(
            engine.store,
            exchange=app.settings.universe.exchange,
            base_factor_ids=base_ids,
            horizon=args.horizon,
            window_days=window,
            min_ic=args.min_ic or app.settings.factor_lab.gp_min_ic,
            population_size=args.population,
            generations=args.generations,
            max_candidates=args.max_candidates,
        )
    except ImportError as exc:
        print(str(exc))
        return 1

    ingest = not args.no_ingest
    ic_rows: list[dict] = []
    if ingest:
        ic_rows = ingest_and_compute_ic(
            engine.store,
            results,
            exchange=app.settings.universe.exchange,
            base_factor_ids=base_ids,
            horizon=args.horizon,
            window_days=window,
            catalog_path=app.settings.factor_lab.mined_catalog_path,
        )

    if args.json:
        payload = {"results": [r.__dict__ for r in results], "ingested_ic": ic_rows}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(f"GP mine horizon={args.horizon} window={window}d base={len(base_ids)} factors")
    for r in results:
        gate = "PASS" if r.passed_gate else "FAIL"
        print(f"  [{gate}] {r.factor_id} IC={_fmt(r.ic_mean)} n={r.sample_n} expr={r.expression[:80]}")
        if r.message:
            print(f"         {r.message}")
    if ingest:
        print(f"Ingested {len(ic_rows)} factor(s) into panel + factor_ic")
        for row in ic_rows:
            print(f"  {row['factor_id']}: IC={_fmt(row.get('ic_mean'))} n={row.get('sample_n')}")
    return 0


def cmd_factor_neutralize(args: argparse.Namespace) -> int:
    app = analysis_app()
    engine = FactorEngine(app)
    timestamps = engine.store.list_timestamps(exchange=app.settings.universe.exchange, limit=1)
    if not timestamps:
        print("no factor panel; run factor compute first")
        return 1
    panel = engine.store.load_panel(ts=timestamps[-1], exchange=app.settings.universe.exchange)
    factor_vals = {sym: fac[args.factor] for sym, fac in panel.items() if args.factor in fac}
    bench_vals = {sym: fac[args.benchmark] for sym, fac in panel.items() if args.benchmark in fac}
    neutral = neutralize_against_benchmark(factor_vals, bench_vals)
    if args.json:
        print(json.dumps(neutral, ensure_ascii=False, indent=2))
        return 0
    print(f"neutralized {args.factor} vs {args.benchmark} @ {timestamps[-1]} ({len(neutral)} symbols)")
    for sym, val in list(neutral.items())[:10]:
        print(f"  {sym}: {val:+.4f}")
    return 0


def cmd_factor_portfolio_backtest(args: argparse.Namespace) -> int:
    app = analysis_app()
    engine = FactorEngine(app)
    window = _parse_window_days(args.window)
    profile_name = args.profile or app.settings.analysis.default_profile
    profile = resolve_profile(app.settings, profile_name)
    top_k = args.top or profile.top_k
    result = run_portfolio_backtest(
        engine.store,
        exchange=app.settings.universe.exchange,
        profile=profile,
        profile_name=profile_name,
        horizon=args.horizon,
        window_days=window,
        top_k=top_k,
        turnover_cost_bps=args.turnover_bps,
        timeframe=args.timeframe or app.settings.factor_lab.default_timeframe,
    )
    if args.json:
        print(json.dumps(result.model_dump(), ensure_ascii=False, indent=2))
        return 0
    print(
        f"portfolio backtest profile={profile_name} top_k={top_k} periods={result.periods} "
        f"horizon={args.horizon}"
    )
    if result.message:
        print(f"  note: {result.message}")
    else:
        print(f"  total_return={_fmt(result.total_return)}  sharpe={_fmt(result.sharpe)}")
        print(f"  max_dd={_fmt(result.max_drawdown)}  mean_turnover={_fmt(result.mean_turnover)}")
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
    factor = sub.add_parser("factor", help="因子实验室：compute / report / correlate / leaderboard")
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
    ic.add_argument(
        "--window",
        default="30d",
        help="窗口长度，如 30d。默认按面板时点个数计（历史含义）；按日历天数请加 --window-unit days",
    )
    ic.add_argument(
        "--window-unit",
        choices=("points", "days"),
        default="points",
        help="points=面板时点数（写入 factor_ic）；days=日历天数（新证据格式 v2，不写入 factor_ic）",
    )
    ic.add_argument("--factor", default=None, help="单因子 id")
    ic.add_argument("--json", action="store_true")

    rep = factor_sub.add_parser("report", help="单因子详报（IC + 五分位 + 衰减）")
    rep.add_argument("--factor", default="return_7d")
    rep.add_argument("--horizon", default="4h")
    rep.add_argument("--window", default="30d")
    rep.add_argument("--ic-series", action="store_true", help="JSON 输出含逐 ts IC")
    rep.add_argument("--json", action="store_true")

    corr = factor_sub.add_parser("correlate", help="因子相关矩阵与冗余检测")
    corr.add_argument("--profile", default="factor_research")
    corr.add_argument("--factors", default=None, help="逗号分隔因子 id，默认 profile 全集")
    corr.add_argument("--window", default="30d")
    corr.add_argument("--threshold", type=float, default=0.7)
    corr.add_argument("--json", action="store_true")

    lb = factor_sub.add_parser("leaderboard", help="因子榜单并可选写入 JSON")
    lb.add_argument("--profile", default="factor_research")
    lb.add_argument("--horizon", default="4h")
    lb.add_argument("--window", default="30d")
    lb.add_argument("--top", type=int, default=None)
    lb.add_argument("--sort", choices=["ic_ir", "spread"], default="ic_ir")
    lb.add_argument("--threshold", type=float, default=0.7, help="冗余相关阈值")
    lb.add_argument("--save", action="store_true", help="写入 data/factor_leaderboard.json")
    lb.add_argument("--json", action="store_true")

    pbt = factor_sub.add_parser("portfolio-backtest", help="Top-K 因子组合历史回测")
    pbt.add_argument("--profile", default="universe_momentum")
    pbt.add_argument("--horizon", default="4h")
    pbt.add_argument("--window", default="30d")
    pbt.add_argument("--top", type=int, default=None)
    pbt.add_argument("--turnover-bps", type=float, default=5.0)
    pbt.add_argument("--timeframe", "-t", default=None)
    pbt.add_argument("--json", action="store_true")

    rank = factor_sub.add_parser("rank", help="按 profile 权重排序")
    rank.add_argument("--profile", default=None)
    rank.add_argument("--timeframe", "-t", default=None)
    rank.add_argument("--top", type=int, default=30)
    rank.add_argument("--limit", type=int, default=None, help="计算阶段最多币种数")
    rank.add_argument("--with-daily", action="store_true")
    rank.add_argument("--json", action="store_true")

    mine = factor_sub.add_parser("mine", help="GP 符号回归挖掘因子（需 gplearn）")
    mine.add_argument("--profile", default="factor_research")
    mine.add_argument("--horizon", default="4h")
    mine.add_argument("--window", default="30d")
    mine.add_argument("--factors", default=None, help="逗号分隔基础因子 id")
    mine.add_argument("--method", default="gp", choices=["gp"])
    mine.add_argument("--min-ic", type=float, default=None)
    mine.add_argument("--population", type=int, default=300)
    mine.add_argument("--generations", type=int, default=8)
    mine.add_argument("--max-candidates", type=int, default=5)
    mine.add_argument("--no-ingest", action="store_true", help="仅打印 PASS/FAIL，不写入 panel/IC")
    mine.add_argument("--json", action="store_true")

    neut = factor_sub.add_parser("neutralize", help="单因子对 benchmark 中性化预览")
    neut.add_argument("--factor", required=True)
    neut.add_argument("--benchmark", default="return_7d")
    neut.add_argument("--json", action="store_true")

    hyp = factor_sub.add_parser("hypothesis", help="LLM/规则因子假设 → IC 验证")
    hyp.add_argument("symbol", default="BTC/USDT", nargs="?")
    hyp.add_argument("--horizon", default="4h")
    hyp.add_argument("--window", default="30d")
    hyp.add_argument("--no-llm", action="store_true", help="仅规则假设")
    hyp.add_argument("--json", action="store_true")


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
    if cmd == "report":
        return cmd_factor_report(args)
    if cmd == "correlate":
        return cmd_factor_correlate(args)
    if cmd == "leaderboard":
        return cmd_factor_leaderboard(args)
    if cmd == "portfolio-backtest":
        return cmd_factor_portfolio_backtest(args)
    if cmd == "rank":
        return asyncio.run(cmd_factor_rank(args))
    if cmd == "mine":
        return cmd_factor_mine(args)
    if cmd == "neutralize":
        return cmd_factor_neutralize(args)
    if cmd == "hypothesis":
        return asyncio.run(cmd_factor_hypothesis(args))
    return 1
