"""SigForge admin ? ops / reliability admin commands (live preflight, gate, observation, doctor) (D021 behavior-neutral split)."""

from __future__ import annotations

import json

from sigforge.cli.admin_alpha_commands import _ops_gate_decay_monitor
from sigforge.cli.admin_freqtrade_commands import _freqtrade_health_ok
from sigforge.cli.helpers import console_safe


def analysis_app(*args, **kwargs):
    """Delegate to ``sigforge.cli.admin.analysis_app`` at call time (D021)."""
    from sigforge.cli import admin as _admin

    return _admin.analysis_app(*args, **kwargs)


def cmd_live_preflight(args) -> int:
    import json

    from sigforge.application.live_credible import run_live_preflight
    from sigforge.application.factory import build_app

    if args.config_dir or args.data_dir:
        # Isolation: the layer-health section must use the SAME config/data
        # context as the prod gate — never build a default config/+data/ app
        # that writes into canonical data/.
        app = build_app(
            "paper",
            with_execution=False,
            config_dir=args.config_dir or "config/small_live",
            data_dir=args.data_dir or "data/small_live",
        )
    else:
        app = build_app("paper", with_execution=False)
    report = run_live_preflight(app, args.symbol, profile=args.profile)

    prod_result = None
    if args.config_dir or args.data_dir:
        from sigforge.application.live_preflight import (
            render_preflight,
            run_live_preflight as run_prod_preflight,
        )

        probe_exchange = None
        if args.probe:
            from sigforge.core.config.binance_env import BinanceEnvironment

            try:
                live_app = build_app(
                    "live",
                    config_dir=args.config_dir or "config/small_live",
                    data_dir=args.data_dir or "data/small_live",
                    with_execution=True,
                    environment=BinanceEnvironment.MAINNET,
                    confirm_live=True,
                )
            except Exception as exc:  # noqa: BLE001 - probe must fail cleanly
                print(f"FAIL: live-preflight --probe could not build live app: {exc}")
                return 1
            probe_exchange = (
                live_app.pipeline.exchange if live_app.pipeline is not None else None
            )
            if probe_exchange is None:
                print("FAIL: live-preflight --probe requires an execution pipeline")
                return 1
        prod_result = run_prod_preflight(
            config_dir=args.config_dir or "config/small_live",
            data_dir=args.data_dir or "data/small_live",
            probe_exchange=probe_exchange,
        )

    alpha_result = None
    if getattr(args, "alpha", False):
        from sigforge.application.alpha_preflight import (
            run_alpha_preflight,
        )

        alpha_result = run_alpha_preflight(
            config_dir=args.config_dir or "config/small_live",
            data_dir=args.data_dir or "data/small_live",
        )

    if args.json:
        payload = {
            "symbol": report.symbol,
            "profile": report.profile,
            "ok": report.ok,
            "production_gate": (
                prod_result.to_dict() if prod_result is not None else None
            ),
            "alpha_gate": (
                alpha_result.to_dict() if alpha_result is not None else None
            ),
            "checks": [
                {"name": c.name, "ok": c.ok, "message": c.message, "hint": c.hint}
                for c in report.checks
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("\n".join(report.lines()))
        if prod_result is not None:
            print("\n".join(render_preflight(prod_result)))
        else:
            print(
                "NOTE: production gate skipped; pass --config-dir/--data-dir "
                "to run the environment/profile preflight gate"
            )
        if alpha_result is not None:
            print(f"alpha-preflight: passed={alpha_result.passed}")
            for c in alpha_result.checks:
                mark = "OK" if c.ok else "FAIL"
                print(f"  [{mark}] {c.name}: {c.detail}")
    ok = (
        report.ok
        and (prod_result is None or prod_result.passed)
        and (alpha_result is None or alpha_result.passed)
    )
    return 0 if ok else 1


def cmd_live_gate(args) -> int:
    import json
    from datetime import datetime, timezone
    from pathlib import Path

    from sigforge.application.factory import build_app
    from sigforge.application.live_gate import run_live_gate

    app = build_app("paper", with_execution=False, with_memory=False)  # read-only check
    docs_dir = Path(args.docs_dir)
    report = run_live_gate(app, args.symbol, docs_dir=docs_dir)

    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print("\n".join(report.summary_lines()))

    if getattr(args, "save", False):
        date_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        out_path = docs_dir / f"Live_Gate_Evidence_{date_str}.md"
        out_path.write_text(report.to_markdown(), encoding="utf-8")
        print(f"\nReport saved: {out_path}")

    return 0 if report.verdict == "GO" else 1


def cmd_observation_log(args) -> int:
    import json
    from pathlib import Path

    from sigforge.application.observation_log import ObservationLog

    log = ObservationLog(Path(args.log_path))
    action = args.action

    if action == "open":
        if not args.desc:
            print("ERROR: --desc required for open")
            return 1
        evt = log.open_event(args.category, args.desc)
        if args.json:
            print(json.dumps(evt.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(f"[OPENED] id={evt.event_id}  category={evt.category}  {evt.timestamp}")
            print(f"  {evt.description}")
        return 0

    if action == "resolve":
        if not args.event_id:
            print("ERROR: --id required for resolve")
            return 1
        evt = log.resolve_event(args.event_id, args.explanation)
        if args.json:
            print(json.dumps(evt.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(f"[RESOLVED] resolves={args.event_id}  {evt.timestamp}")
            print(f"  explanation: {evt.explanation}")
        return 0

    if action == "summary":
        s = log.summary()
        if args.json:
            print(json.dumps(s, ensure_ascii=False, indent=2))
        else:
            clear = "YES (observation window CLEAR)" if s["observation_window_clear"] else "NO — open incidents remain"
            print(f"Total events : {s['total']}")
            print(f"Open         : {s['open']}")
            print(f"Resolved     : {s['resolved']}")
            print(f"Window clear : {clear}")
        return 0 if s["observation_window_clear"] else 1

    # action == "list"
    events = log.load()
    if args.json:
        print(json.dumps([e.to_dict() for e in events], ensure_ascii=False, indent=2))
    else:
        if not events:
            print("(no events)")
        for e in events:
            tag = "[ OPEN ]" if e.event_type == "open" else "[RESOLVE]"
            print(f"{tag} {e.event_id}  {e.category:6s}  {e.timestamp}  {e.description}")
            if e.explanation:
                print(f"          explanation: {e.explanation}")
    return 0


async def cmd_doctor(args) -> int:
    from pathlib import Path

    from sigforge.application.connectivity import probe_mainnet_market_data, probe_testnet_connectivity
    from sigforge.application.factory import _rebase_artifact_dir
    from sigforge.application.secrets_status import build_secrets_report
    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer1_data.news_feed_check import probe_news_feeds
    from sigforge.layer7_evolution.quality_monitor import quality_report

    # Sprint 2A: doctor honors explicit dirs (defaults to canonical analysis
    # profile for back-compat) and never constructs Chroma for static checks.
    data_dir = Path(getattr(args, "data_dir", "data"))
    config_dir = getattr(args, "config_dir", None)
    settings = (
        load_sigforge_settings(config_dir)
        if config_dir
        else load_sigforge_settings()
    )
    settings = _rebase_artifact_dir(settings, data_dir)
    from sigforge.layer2_forecast.training.manifest import (
        config_fingerprint as forecast_config_fingerprint,
    )

    doctor_config_fp = forecast_config_fingerprint(settings)
    report: dict = {}
    ok = True
    market_data = getattr(args, "market_data", False)
    news_feeds = getattr(args, "news_feeds", False)
    secrets_only = getattr(args, "secrets", False) and not market_data and not news_feeds
    layer_health_only = getattr(args, "layer_health", False)
    model_health_only = (
        getattr(args, "model_health", False)
        or getattr(args, "model_health_runtime", False)
        or getattr(args, "model_health_embedding", False)
        or layer_health_only
    ) and not market_data and not news_feeds and not secrets_only
    run_testnet = not market_data and not news_feeds and not model_health_only and not secrets_only

    if run_testnet:
        from sigforge.core.config.binance_env import resolve_binance_environment

        probe_env = resolve_binance_environment(getattr(args, "env", "demo"))
        report = await probe_testnet_connectivity(
            symbol=args.symbol,
            settings=settings,
            environment=probe_env,
        )
        ok = bool(report.get("ok"))
    else:
        if market_data:
            md = await probe_mainnet_market_data(symbol=args.symbol, settings=settings)
            report["market_data"] = md
            ok = ok and bool(md.get("ok"))
        if news_feeds:
            news_report = probe_news_feeds(settings.news_feeds)
            report["news_feeds"] = news_report
            ok = ok and bool(news_report.get("ok"))

    if getattr(args, "model_health", False) or getattr(args, "model_health_runtime", False) or getattr(
        args, "model_health_embedding", False
    ):
        import os
        from pathlib import Path

        from sigforge.layer1_data.sources.registry import data_providers_status
        from sigforge.layer2_forecast.evaluation import ForecastStore
        from sigforge.layer2_forecast.registry_report import (
            build_forecast_engine_for_doctor,
            build_model_health_runtime,
            forecast_registry_status,
        )
        from sigforge.layer6_memory.embedding import peek_embedding_backend, probe_embedding_smoke

        api_key = os.getenv("OPENAI_API_KEY", "") or os.getenv("LLM_API_KEY", "")
        mh: dict = {}
        engine = None

        if getattr(args, "model_health", False):
            mh["data_providers"] = data_providers_status(settings)
            mh["memory"] = peek_embedding_backend(settings.memory, openai_api_key=api_key)
            from sigforge.layer2_forecast.registry_report import (
                build_ml_direction_admission_status,
            )

            mh["forecast_admission"] = build_ml_direction_admission_status(
                settings,
                data_dir,
                config_dir=config_dir,
                config_fingerprint_value=doctor_config_fp,
            )
            engine = build_forecast_engine_for_doctor(
                settings,
                data_dir,
                config_dir=config_dir,
                config_fingerprint_value=doctor_config_fp,
            )
            mh["forecast_registry"] = forecast_registry_status(settings.forecast, engine)
            forecast_store = ForecastStore(data_dir / "sigforge_forecasts.db")
            pred = settings.forecast.prediction
            rec = quality_report(
                forecast_store,
                min_evaluated=pred.retrain.min_evaluated,
                accuracy_threshold=pred.retrain.accuracy_threshold,
                brier_threshold=pred.retrain.brier_threshold,
            )
            mh["ml_quality"] = {
                "evaluated": rec.evaluated,
                "direction_accuracy": rec.direction_accuracy,
                "brier_score": rec.brier_score,
                "should_retrain": rec.should_retrain,
                "reason": rec.reason,
            }

        if getattr(args, "model_health_embedding", False):
            if "memory" not in mh:
                mh["memory"] = peek_embedding_backend(settings.memory, openai_api_key=api_key)
            mh["embedding_probe"] = await probe_embedding_smoke(
                settings.memory,
                openai_api_key=api_key,
            )

        if getattr(args, "model_health_runtime", False):
            if engine is None:
                engine = build_forecast_engine_for_doctor(
                    settings,
                    data_dir,
                    config_dir=config_dir,
                    config_fingerprint_value=doctor_config_fp,
                )
            runtime_block = await build_model_health_runtime(engine)
            mh["forecast_runtime"] = runtime_block["runtime"]
            mh["forecast_fallback_models"] = runtime_block["fallback_models"]

        report["model_health"] = mh

    if getattr(args, "layer_health", False):
        from pathlib import Path

        from sigforge.application.factory import _build_memory_store
        from sigforge.application.layer_health import assess_static_layer_health
        from sigforge.layer2_forecast.registry_report import build_forecast_engine_for_doctor

        memory = _build_memory_store(settings, data_dir, with_memory=False)
        engine = build_forecast_engine_for_doctor(
            settings,
            data_dir,
            config_dir=config_dir,
            config_fingerprint_value=doctor_config_fp,
        )
        lh_report = assess_static_layer_health(settings, memory=memory, forecast_engine=engine)
        report["layer_health"] = {
            "enabled": settings.layer_health.enabled,
            **lh_report.model_dump(mode="json"),
        }
        ok = ok and lh_report.ok

    if getattr(args, "secrets", False):
        report["secrets"] = build_secrets_report(settings=settings)

    if not secrets_only:
        if ops_gate_summary := _doctor_ops_gate_summary():
            report["ops_gate"] = ops_gate_summary

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if run_testnet:
            if report.get("ok"):
                print(f"OK testnet connectivity symbol={report['symbol']}")
                print(f"  ohlcv_bars={report['ohlcv_bars']} last_close={report['last_close']}")
                print(f"  funding={report['funding_rate']} oi={report['open_interest']} fgi={report['fear_greed_index']}")
                if mh := report.get("model_health"):
                    print_model_health_block(mh)
                if sec := report.get("secrets"):
                    print_secrets_block(sec)
                if ops := report.get("ops_gate"):
                    print_ops_gate_doctor_line(ops)
            else:
                print(f"FAIL: {report.get('error')}")
                if sec := report.get("secrets"):
                    print_secrets_block(sec)
                if ops := report.get("ops_gate"):
                    print_ops_gate_doctor_line(ops)
                return 1
        else:
            if market_data:
                md = report.get("market_data", {})
                if md.get("ok"):
                    print(
                        f"OK mainnet market data symbol={md['symbol']} "
                        f"mode={md.get('data_market_mode')}"
                    )
                    print(
                        f"  ohlcv_bars={md['ohlcv_bars']} (min={md['min_bars']}) "
                        f"last_close={md['last_close']}"
                    )
                    print(
                        f"  source={md.get('ohlcv_source')} funding={md.get('funding_rate')} "
                        f"oi={md.get('open_interest')} fgi={md.get('fear_greed_index')}"
                    )
                    if md.get("fallback_errors"):
                        print(f"  fallback_errors={md['fallback_errors']}")
                else:
                    print(f"FAIL market data: {md.get('error')}")
                    print(
                        f"  ohlcv_bars={md.get('ohlcv_bars')} min={md.get('min_bars')} "
                        f"mode={md.get('data_market_mode')}"
                    )
                    if md.get("fallback_errors"):
                        print(f"  fallback_errors={md['fallback_errors']}")
            if news_feeds:
                nf = report.get("news_feeds", {})
                if nf.get("ok"):
                    print(
                        f"OK news feeds configured={nf['configured']} "
                        f"ok={nf['ok_count']} fail={nf['fail_count']}"
                    )
                    for item in nf.get("feeds", []):
                        if item.get("ok"):
                            title = console_safe(item.get("sample_title") or "-")
                            print(f"  [OK] {item['url']} entries={item['entries']} sample={title!r}")
                        else:
                            print(f"  [FAIL] {item['url']} error={item.get('error')}")
                else:
                    print(f"FAIL news feeds: {nf.get('error')}")
                    if not nf.get("feedparser_installed"):
                        print("  提示: pip install sigforge[news]")
                    for item in nf.get("feeds", []):
                        if not item.get("ok"):
                            print(f"  [FAIL] {item['url']} error={item.get('error')}")
            if mh := report.get("model_health"):
                print_model_health_block(mh)
            if lh := report.get("layer_health"):
                print_layer_health_block(lh)
            if sec := report.get("secrets"):
                print_secrets_block(sec)
            if ops := report.get("ops_gate"):
                print_ops_gate_doctor_line(ops)
    return 0 if ok else 1


def print_secrets_block(secrets_report: dict) -> None:
    exists = secrets_report.get("env_file_exists")
    path = secrets_report.get("env_file_path", ".env")
    print(f"env_file={'found' if exists else 'missing'} path={path}")
    for row in secrets_report.get("secrets", []):
        status = row.get("status", "?")
        paid = row.get("paid", "")
        gate = row.get("config_gate")
        active = row.get("active")
        suffix = f" paid={paid}"
        if gate is not None:
            suffix += f" gate={gate} active={active}"
        if note := row.get("note"):
            suffix += f" ({note})"
        print(f"  {row['env_var']}: {status}{suffix}")
        print(f"    {row.get('purpose')}")
        print(f"    {row.get('website')}")
    if comp := secrets_report.get("composites"):
        print("composites:")
        for key, val in sorted(comp.items()):
            print(f"  {key}={val}")


def print_model_health_block(mh: dict) -> None:
    if reg := mh.get("forecast_registry"):
        missing = reg.get("missing") or []
        registered = reg.get("registered") or []
        print(f"Forecast models registered={registered}")
        if missing:
            print(f"  missing/not-ready: {missing}")
            ml = reg.get("ml_direction") or {}
            if ml.get("enabled") and not ml.get("registered"):
                print(
                    f"  hint: ml-direction needs artifacts in {ml.get('artifact_dir')} "
                    "(run `sf forecast-train BTC/USDT`)"
                )
    if runtime := mh.get("forecast_runtime"):
        for model_id, info in sorted(runtime.items()):
            status = info.get("status", "?")
            engine = info.get("engine", "")
            suffix = f" engine={engine}" if engine else ""
            if status == "fallback":
                err = info.get("load_error")
                if err:
                    suffix += f" load_error={err!r}"
            print(f"  Forecast runtime {model_id}: {status}{suffix}")
    if fb := mh.get("forecast_fallback_models"):
        if fb:
            print(f"  Forecast fallback active: {fb}")
    if dp := mh.get("data_providers"):
        for name, row in dp.items():
            print(f"  provider {name}: {row.get('status')}")
    if mem := mh.get("memory"):
        print(f"  memory backend={mem.get('backend')} embedding={mem.get('mode')}")
        if mem.get("model"):
            print(f"  embedding_model={mem.get('model')}")
        if mem.get("warning"):
            print(f"  memory warning: {mem['warning']}")
    if ep := mh.get("embedding_probe"):
        status = ep.get("status", "?")
        extra = ""
        if ep.get("dim"):
            extra = f" dim={ep['dim']} sample={ep.get('sample')}"
        if ep.get("error"):
            extra = f" error={ep['error']!r}"
        print(f"  embedding_probe: {status}{extra}")
    if mq := mh.get("ml_quality"):
        acc = mq.get("direction_accuracy")
        acc_txt = f"{acc:.1%}" if acc is not None else "n/a"
        print(
            f"  ml-quality evaluated={mq['evaluated']} accuracy={acc_txt} "
            f"retrain={mq['should_retrain']} ({mq['reason']})"
        )


def print_layer_health_block(lh: dict) -> None:
    print(f"layer_health enabled={lh.get('enabled')} ok={lh.get('ok')}")
    for check in lh.get("checks") or []:
        status = "OK" if check.get("ok") else "FAIL"
        print(f"  [{status}] {check.get('layer')}: {check.get('message')}")
    if blocked := lh.get("blocked_at"):
        print(f"  blocked_at={blocked}")


def print_ops_gate_doctor_line(ops: dict) -> None:
    if ops.get("status") != "ok":
        print(f"ops_gate unavailable: {ops.get('error', 'unknown')}")
        return
    metrics = [f"live_count={ops.get('live_count')}"]
    if ops.get("soak_days") is not None:
        metrics.append(f"soak_days={ops['soak_days']:.1f}")
    if ops.get("p50_gap_bps") is not None:
        metrics.append(f"p50_gap_bps={ops['p50_gap_bps']:.2f}")
    if ops.get("excess_mean_bps") is not None:
        metrics.append(f"excess_mean_bps={ops['excess_mean_bps']:.2f}")
    print(
        f"ops_gate verdict={ops.get('verdict')} "
        f"reason={ops.get('reason')} "
        + " ".join(metrics)
    )


def _doctor_ops_gate_summary() -> dict | None:
    from sigforge.layer7_evolution.alpha.ops_gate import evaluate_ops_gate

    try:
        app = analysis_app()
        if app.evaluation_ledger is None or app.settings is None:
            return None
        result = evaluate_ops_gate(
            app.evaluation_ledger,
            app.settings.alpha,
            ft_health_ok=_freqtrade_health_ok(app.settings),
            decay_monitor=_ops_gate_decay_monitor(app),
        )
    except Exception as exc:
        return {"status": "unavailable", "error": str(exc)}
    return {
        "status": "ok",
        "verdict": result.verdict,
        "reason": result.reason,
        "live_count": result.live_count,
        "soak_days": result.soak_days,
        "p50_gap_bps": result.p50_gap_bps,
        "excess_mean_bps": result.excess_mean_bps,
    }
