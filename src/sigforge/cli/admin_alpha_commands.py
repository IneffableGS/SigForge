"""SigForge admin ? L7 alpha / evolution / portfolio / regime / ensemble / model admin commands (D021 behavior-neutral split)."""

from __future__ import annotations

import asyncio
import json

from sigforge.cli.admin_freqtrade_commands import _freqtrade_health_ok


def analysis_app(*args, **kwargs):
    """Delegate to ``sigforge.cli.admin.analysis_app`` at call time.

    Keeps handler bodies unchanged while preserving the monkeypatch surface on
    the admin facade (D021).
    """
    from sigforge.cli import admin as _admin

    return _admin.analysis_app(*args, **kwargs)


async def cmd_leaderboard(args) -> int:
    from sigforge.layer7_evolution.leaderboard import AgentLeaderboard

    app = analysis_app()
    if app.signal_store is None:
        print("signal store not configured")
        return 1
    lb = AgentLeaderboard(app.signal_store.db_path)
    print(lb.render_markdown(args.regime))
    return 0


def cmd_alpha_report(args) -> int:
    import asyncio

    from sigforge.layer7_evolution.alpha.api_helpers import build_full_alpha_report
    from sigforge.layer7_evolution.alpha.report import render_json, render_text
    from sigforge.layer7_evolution.alpha.sample_progress import (
        build_live_sample_progress,
        render_sample_progress_feishu,
    )
    from sigforge.notifications.feishu import FeishuNotifier

    app = analysis_app()
    report = asyncio.run(build_full_alpha_report(app))
    if report is None:
        print("evaluation ledger not configured")
        return 1
    if args.json:
        print(render_json(report))
    else:
        print(render_text(report))

    if getattr(args, "push_feishu", False) and app.evaluation_ledger and app.settings:
        progress = build_live_sample_progress(app.evaluation_ledger, app.settings.alpha)
        resp = FeishuNotifier().send_text(render_sample_progress_feishu(progress))
        if not resp.get("ok"):
            print(f"feishu push failed: {resp}")
            return 1
    return 0


def _ops_gate_decay_monitor(app):
    if getattr(app, "settings", None) is None:
        return None
    from sigforge.layer7_evolution.alpha.ops_gate import build_alpha_decay_monitor

    return build_alpha_decay_monitor(
        app.settings.alpha,
        getattr(app, "signal_store", None),
    )


def cmd_ops_gate(args) -> int:
    import sys
    from dataclasses import asdict

    from sigforge.layer7_evolution.alpha.ops_gate import (
        capital_thin_limits_configured,
        evaluate_ops_gate,
        evaluate_ops_gate_phased,
        render_ops_gate_feishu,
        render_ops_gate_phased_feishu,
    )
    from sigforge.application.emergency_gate import is_emergency_active
    from sigforge.notifications.feishu import FeishuNotifier

    app = analysis_app()
    if app.evaluation_ledger is None or app.settings is None:
        print("evaluation ledger not configured", file=sys.stderr)
        return 1

    phase_arg = getattr(args, "phase", "all")
    phase: int | str = int(phase_arg) if phase_arg in {"1", "2"} else "all"
    emergency_active = False
    if app.pipeline is not None and app.pipeline.trading_context is not None:
        emergency_active = is_emergency_active(app.pipeline.trading_context)

    capital_ok = capital_thin_limits_configured(
        capital_thin_limits_v0=app.settings.execution.capital_thin_limits_v0,
        live_capital_max_usdt=app.settings.capital_thin_limits.live_capital_max_usdt,
    )

    if app.settings.execution.ops_gate_phases_v0:
        result = evaluate_ops_gate_phased(
            app.evaluation_ledger,
            app.settings.alpha,
            emergency_active=emergency_active,
            capital_configured=capital_ok,
            ft_health_ok=_freqtrade_health_ok(app.settings),
            decay_monitor=_ops_gate_decay_monitor(app),
            phase=phase,
        )
        render = render_ops_gate_phased_feishu(result)
        if args.json:
            print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
        else:
            print(render)
        if getattr(args, "push", False):
            resp = FeishuNotifier().send_text(render)
            if not resp.get("ok"):
                print(f"feishu push failed: {resp}", file=sys.stderr)
                return 1
        return 1 if result.verdict == "no_go" else 0

    result = evaluate_ops_gate(
        app.evaluation_ledger,
        app.settings.alpha,
        ft_health_ok=_freqtrade_health_ok(app.settings),
        decay_monitor=_ops_gate_decay_monitor(app),
    )
    if args.json:
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    else:
        print(render_ops_gate_feishu(result))

    if getattr(args, "push", False):
        resp = FeishuNotifier().send_text(render_ops_gate_feishu(result))
        if not resp.get("ok"):
            print(f"feishu push failed: {resp}", file=sys.stderr)
            return 1
    return 1 if result.verdict == "no_go" else 0


def cmd_daily_alpha(args) -> int:
    import asyncio
    import sys
    from datetime import date
    from pathlib import Path

    from sigforge.layer7_evolution.alpha.api_helpers import build_full_alpha_report
    from sigforge.layer7_evolution.alpha.report import render_json, render_text
    from sigforge.layer7_evolution.alpha.ops_gate import (
        evaluate_ops_gate,
        render_ops_gate_feishu,
    )
    from sigforge.notifications.feishu import FeishuNotifier

    app = analysis_app()
    report = asyncio.run(build_full_alpha_report(app))
    if report is None:
        print("evaluation ledger not configured", file=sys.stderr)
        return 1

    if not getattr(args, "quiet", False):
        print(render_text(report))

    out_dir = Path("data/ops")
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = date.today().isoformat()
    snapshot_path = out_dir / f"alpha-report-{stamp}.json"
    snapshot_path.write_text(render_json(report), encoding="utf-8")

    if not getattr(args, "no_push_feishu", False) and app.evaluation_ledger and app.settings:
        ops_result = evaluate_ops_gate(
            app.evaluation_ledger,
            app.settings.alpha,
            ft_health_ok=_freqtrade_health_ok(app.settings),
            decay_monitor=_ops_gate_decay_monitor(app),
        )
        resp = FeishuNotifier().send_text(render_ops_gate_feishu(ops_result))
        if not resp.get("ok"):
            print(f"feishu push failed: {resp}", file=sys.stderr)
            return 1
    return 0


def cmd_execution_gap(args) -> int:
    from sigforge.layer7_evolution.alpha.execution_gap import (
        build_execution_gap_report,
        render_execution_gap_json,
        render_execution_gap_text,
    )

    app = analysis_app()
    if app.evaluation_ledger is None:
        print("evaluation ledger not configured")
        return 1
    report = build_execution_gap_report(app.evaluation_ledger, limit=args.limit)
    if args.json:
        print(render_execution_gap_json(report))
    else:
        print(render_execution_gap_text(report))
    return 0


async def cmd_alpha_optimize(args) -> int:
    from sigforge.application.factory import build_app
    from sigforge.layer7_evolution.alpha.optimizer_run import run_alpha_optimize

    app = build_app("paper", with_execution=False)
    patch = await run_alpha_optimize(app, apply=args.apply)
    payload = patch.model_dump(mode="json")
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(patch.message)
        if patch.adjustments:
            print(f"  regime={patch.regime}  dry_run={patch.dry_run}")
            for agent_id, delta in patch.adjustments.items():
                print(f"    {agent_id}: {delta:+.4f}")
    return 0 if patch.adjustments or "不足" not in patch.message else 1


def cmd_weights_status(args) -> int:
    import json

    from sigforge.layer7_evolution.service import get_last_weight_patch
    from sigforge.layer7_evolution.weights_status import build_weights_status, render_weights_status_text

    status = build_weights_status(
        "config",
        regime=args.regime,
        last_patch=get_last_weight_patch(),
    )
    if args.json:
        print(json.dumps(status, ensure_ascii=False, indent=2))
    else:
        print(render_weights_status_text(status))
    return 0


async def cmd_first_order_evidence(args) -> int:
    """Sprint 3B: read-only first-order live evidence aggregation."""

    from pathlib import Path

    from sigforge.application.factory import _resolve_signal_bridge_path
    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer7_evolution.alpha.first_order_evidence import (
        build_first_order_evidence,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    config_dir = getattr(args, "config_dir", "config/soak_demo")
    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    data_dir.mkdir(parents=True, exist_ok=True)
    settings = load_sigforge_settings(config_dir)
    ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    bridge_path = _resolve_signal_bridge_path(settings, data_dir)
    evidence = build_first_order_evidence(ledger, bridge_path=bridge_path)
    from sigforge.layer7_evolution.alpha.operational_readiness import (
        build_operational_readiness,
    )

    readiness = build_operational_readiness(
        settings,
        heartbeat_path=data_dir / "health" / "sigforge_heartbeat.json",
    )
    evidence_dict = evidence.to_dict()
    evidence_dict["operational_readiness"] = readiness.to_dict()
    if getattr(args, "json", False):
        print(json.dumps(evidence_dict, ensure_ascii=False, indent=2, default=str))
    else:
        payload = evidence_dict
        print(f"first-order-evidence: status={payload['status']}")
        print(f"  fills={payload['fills']} engines={payload['engines']}")
        print(f"  latest_fill_ts={payload['latest_fill_ts']}")
        print(f"  tca={payload['tca']}")
        print(f"  pnl={payload['pnl']}")
        print(f"  regimes={payload['regimes']}")
        print(f"  paper_fills={payload['paper_fills']} (simulated)")
        print(f"  readiness_ok={payload['operational_readiness']['ok']}")
    return 0


def cmd_hitl_gate(args) -> int:
    """Sprint 4: read-only Small-Live HITL gate (fail-closed)."""

    import json

    from pathlib import Path

    from sigforge.application.factory import build_app
    from sigforge.application.hitl_gate import run_hitl_gate

    config_dir = getattr(args, "config_dir", "config/small_live")
    data_dir = Path(getattr(args, "data_dir", "data/small_live"))
    symbol = getattr(args, "symbol", "BTC/USDT")
    app = build_app(
        "paper",
        config_dir=config_dir,
        data_dir=data_dir,
        with_execution=True,
    )
    verdict = run_hitl_gate(
        app,
        symbol=symbol,
        heartbeat_path=data_dir / "health" / "sigforge_heartbeat.json",
    )
    payload = verdict.to_dict()
    if getattr(args, "check_fills", False):
        # Informational annex only: first-order evidence NEVER changes the gate
        # verdict (responsibility separation; Sprint 4 adjustment).
        from sigforge.application.factory import _resolve_signal_bridge_path
        from sigforge.layer7_evolution.alpha.first_order_evidence import (
            build_first_order_evidence,
        )

        evidence = build_first_order_evidence(
            app.evaluation_ledger,
            bridge_path=_resolve_signal_bridge_path(app.settings, data_dir),
        )
        payload["evidence"] = evidence.to_dict()
        payload["evidence"]["verdict_impact"] = "none"
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    else:
        print(f"hitl-gate: {verdict.verdict}")
        for reason in verdict.reasons:
            print(f"  - {reason}")
        print(f"  {verdict.human_approval_boundary}")
    return 0 if verdict.verdict == "READY" else 1


def cmd_observability_status(args) -> int:
    """Sprint 5: read-only unified observability status."""

    import json

    from pathlib import Path

    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer7_evolution.observability.status import (
        build_observability_status,
    )

    config_dir = getattr(args, "config_dir", "config/small_live")
    data_dir = Path(getattr(args, "data_dir", "data/small_live"))
    settings = load_sigforge_settings(config_dir)
    status = build_observability_status(data_dir, settings=settings)
    if getattr(args, "json", False):
        print(json.dumps(status.to_dict(), ensure_ascii=False, indent=2, default=str))
    else:
        payload = status.to_dict()
        print("observability-status (read-only)")
        for section in ("runtime_health", "watchdog", "recovery", "incidents", "alerts_channel"):
            value = payload[section]
            ok = value.get("available", True)
            print(f"  {section}: {'available' if ok else 'unavailable'} "
                  f"({value.get('reason', '')})")
    return 0


def cmd_model_manifest(args) -> int:
    """Sprint 6: read-only inspection of model run manifests."""

    import json

    from pathlib import Path

    from sigforge.application.factory import _rebase_artifact_dir
    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer2_forecast.training.manifest import load_run_manifests

    config_dir = getattr(args, "config_dir", "config")
    data_dir = Path(getattr(args, "data_dir", "data"))
    settings = load_sigforge_settings(config_dir)
    artifact_dir = getattr(args, "artifact_dir", None) or str(
        _rebase_artifact_dir(settings, data_dir).forecast.prediction.artifact_dir
    )
    manifests = load_run_manifests(artifact_dir)
    payload = {
        "artifact_dir": artifact_dir,
        "count": len(manifests),
        "manifests": [m.to_dict() for m in manifests],
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    else:
        print(f"model-manifest: {len(manifests)} manifest(s) in {artifact_dir}")
        for manifest in manifests:
            print(
                f"  {manifest.symbol} h{manifest.horizon} "
                f"model_id={manifest.model_id} "
                f"cfg={manifest.config_fingerprint[:12]}"
            )
    return 0


def cmd_model_promote(args) -> int:
    """Sprint 7: fail-closed promotion gate + append-only receipt via CLI.

    Reuses the Promotion Gate/Registry from Commit 1; this handler only
    orchestrates them (no duplicated governance logic).
    """

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.promotion import (
        FileEvidenceProvider,
        PromotionRegistry,
        promote,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    evidence_dir = Path(
        getattr(args, "evidence_dir", None) or (data_dir / "promotion" / "evidence")
    )
    registry = PromotionRegistry(data_dir / "promotion" / "promotion_registry.db")
    provider = FileEvidenceProvider(evidence_dir)
    verdict, record = promote(
        args.model_id,
        args.to_stage,
        registry=registry,
        evidence_provider=provider,
        human_approved=bool(getattr(args, "human_approve", False)),
        promoted_by=getattr(args, "promoted_by", "ops"),
    )
    payload = {
        "model_id": args.model_id,
        "target_stage": args.to_stage,
        "verdict": verdict.to_dict(),
        "receipt": record.to_dict() if record is not None else None,
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    else:
        status = "ALLOWED" if verdict.allowed else "BLOCKED"
        print(f"model-promote: {args.model_id} -> {args.to_stage}: {status}")
        for reason in verdict.reasons:
            print(f"  - {reason}")
        if record is not None:
            print(f"  receipt={record.receipt_hash}")
    return 0 if verdict.allowed and record is not None else 1


def cmd_promotion_history(args) -> int:
    """Sprint 7: read-only promotion history (never writes the registry)."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.promotion import PromotionRegistry

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "promotion" / "promotion_registry.db"
    if not db_path.exists():
        payload = {
            "model_id": args.model_id,
            "count": 0,
            "records": [],
            "current_stage": None,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        else:
            print(f"promotion-history: 0 record(s) for {args.model_id}")
        return 0
    registry = PromotionRegistry(db_path)
    records = registry.history(args.model_id)
    payload = {
        "model_id": args.model_id,
        "count": len(records),
        "records": [r.to_dict() for r in records],
        "current_stage": registry.current_stage(args.model_id),
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    else:
        print(f"promotion-history: {len(records)} record(s) for {args.model_id}")
        for record in records:
            print(
                f"  {record.promoted_at} {record.from_stage or '-'} "
                f"-> {record.to_stage} by={record.promoted_by} "
                f"receipt={record.receipt_hash[:12]}"
            )
    return 0


def cmd_model_validation(args) -> int:
    """Sprint 11: emit model-bound validation evidence envelopes.

    Computes nothing itself - it binds already-computed metrics (provided as
    flags) to model_id + manifest_fingerprint and writes Sprint 8 envelopes
    that the Promotion Gate can consume. Evidence emission only.
    """

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.validation import (
        build_model_validation_report,
        emit_validation_envelopes,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    evidence_dir = Path(
        getattr(args, "evidence_dir", None)
        or (data_dir / "promotion" / "evidence")
    )
    risk: dict = {}
    if getattr(args, "risk_json", None):
        risk = json.loads(args.risk_json)
    if getattr(args, "joint", False):
        from sigforge.layer2_forecast.validation import (
            build_joint_validation_report,
            emit_joint_validation_envelopes,
        )

        per_horizon = json.loads(args.per_horizon_metrics) if args.per_horizon_metrics else {}
        report = build_joint_validation_report(
            model_id=args.model_id,
            manifest_fingerprint=args.manifest_fingerprint,
            symbol=args.symbol,
            horizons=sorted({int(h) for h in per_horizon} | {args.horizon}),
            per_horizon=per_horizon,
            governance_verdict=getattr(args, "governance_verdict", "backlog"),
            simulated=bool(getattr(args, "simulated", False)),
        )
        written = emit_joint_validation_envelopes(
            report, stage=args.stage, evidence_dir=evidence_dir
        )
    else:
        report = build_model_validation_report(
            model_id=args.model_id,
            manifest_fingerprint=args.manifest_fingerprint,
            symbol=args.symbol,
            horizon=args.horizon,
            oos_ic_mean=getattr(args, "oos_ic_mean", None),
            oos_ic_ir=getattr(args, "oos_ic_ir", None),
            walk_forward_passed=bool(getattr(args, "walk_forward_passed", False)) or None,
            stability=getattr(args, "stability", None),
            decay=getattr(args, "decay", None),
            risk=risk,
            governance_verdict=getattr(args, "governance_verdict", "backlog"),
            simulated=bool(getattr(args, "simulated", False)),
        )
        written = emit_validation_envelopes(
            report, stage=args.stage, evidence_dir=evidence_dir
        )
    payload = {
        "report": report.to_dict(),
        "evidence_dir": str(evidence_dir),
        "written": written,
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    else:
        print(
            f"model-validation: {args.model_id} @ {args.stage} "
            f"oos_ic={report.oos_ic_mean} wf={report.walk_forward_passed}"
        )
        for name, fingerprint in written.items():
            print(f"  {name}.json -> {fingerprint}")
    return 0


def cmd_ensemble_snapshot(args) -> int:
    """Sprint 12: record an append-only ensemble governance snapshot."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.ensemble_governance import (
        EnsembleGovernanceRegistry,
        snapshot_from_weights,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    weights = json.loads(args.model_weights)
    manifests = json.loads(args.manifests) if getattr(args, "manifests", None) else {}
    promotion_registry = lifecycle_registry = None
    target_stage = getattr(args, "target_stage", "") or ""
    if target_stage:
        from sigforge.layer2_forecast.lifecycle import ModelLifecycleRegistry
        from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

        promo_path = data_dir / "promotion" / "promotion_registry.db"
        lifecycle_path = data_dir / "model_governance" / "model_lifecycle.db"
        if promo_path.exists():
            promotion_registry = PromotionRegistry(promo_path)
        if lifecycle_path.exists():
            lifecycle_registry = ModelLifecycleRegistry(lifecycle_path)
    snapshot = snapshot_from_weights(
        weights,
        manifests=manifests,
        config_fingerprint=getattr(args, "config_fingerprint", ""),
        weights_source=getattr(args, "weights_source", "manual"),
        promotion_registry=promotion_registry,
        lifecycle_registry=lifecycle_registry,
        target_stage=target_stage,
    )
    registry = EnsembleGovernanceRegistry(
        data_dir / "model_governance" / "ensemble_registry.db"
    )
    recorded = registry.record_snapshot(snapshot)
    if getattr(args, "json", False):
        print(json.dumps(recorded.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"ensemble-snapshot: v{recorded.version} "
            f"fingerprint={recorded.ensemble_fingerprint[:12]}"
        )
        for member in recorded.members:
            print(
                f"  {member.model_id} weight={member.weight} "
                f"role={member.role} mfp={member.manifest_fingerprint[:12]}"
            )
    return 0


def cmd_ensemble_status(args) -> int:
    """Sprint 12: read-only ensemble status (never writes the registry)."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.ensemble_governance import (
        EnsembleGovernanceRegistry,
        select_champion,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "ensemble_registry.db"
    if not db_path.exists():
        payload = {
            "available": False,
            "count": 0,
            "latest": None,
            "champion": None,
            "reasons": ["no ensemble registry for profile"],
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("ensemble-status: no registry (read-only, nothing to show)")
        return 0
    registry = EnsembleGovernanceRegistry(db_path)
    history = registry.history()
    latest = registry.latest()
    champion = None
    if latest is not None and not latest.champion_rejected_reason:
        champion = select_champion(latest.members)
    payload = {
        "available": True,
        "count": len(history),
        "latest": latest.to_dict() if latest is not None else None,
        "champion": champion.to_dict() if champion is not None else None,
        "champion_rejected_reason": (
            latest.champion_rejected_reason if latest is not None else None
        ),
        "excluded_members": (
            list(latest.excluded_members) if latest is not None else []
        ),
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"ensemble-status: {len(history)} snapshot(s)")
        if champion is not None:
            print(f"  champion={champion.model_id} weight={champion.weight}")
    return 0


def cmd_model_hypothesis_link(args) -> int:
    """Sprint 13: record an append-only model <-> hypothesis linkage."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.model_hypothesis import (
        ModelHypothesisLinkRegistry,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    registry = ModelHypothesisLinkRegistry(
        data_dir / "model_governance" / "model_hypothesis_links.db"
    )
    link = registry.record_link(
        model_id=args.model_id,
        hypothesis_id=args.hypothesis_id,
        source=getattr(args, "source", ""),
        expected_direction=getattr(args, "expected_direction", ""),
        effective_regime=getattr(args, "effective_regime", ""),
        symbol=getattr(args, "symbol", "BTC/USDT"),
    )
    if getattr(args, "json", False):
        print(json.dumps(link.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"model-hypothesis-link: {link.model_id} -> {link.hypothesis_id} "
            f"fp={link.link_fingerprint[:12]}"
        )
    return 0


def cmd_model_hypothesis_links(args) -> int:
    """Sprint 13: read-only hypothesis linkage history (never writes)."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.model_hypothesis import (
        ModelHypothesisLinkRegistry,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "model_hypothesis_links.db"
    if not db_path.exists():
        payload = {
            "model_id": args.model_id,
            "count": 0,
            "history": [],
            "latest": None,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"model-hypothesis-links: 0 link(s) for {args.model_id}")
        return 0
    registry = ModelHypothesisLinkRegistry(db_path)
    history = registry.history(args.model_id)
    latest = registry.latest(args.model_id)
    payload = {
        "model_id": args.model_id,
        "count": len(history),
        "history": [h.to_dict() for h in history],
        "latest": latest.to_dict() if latest is not None else None,
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"model-hypothesis-links: {len(history)} link(s) for {args.model_id}")
        for link in history:
            print(
                f"  {link.linked_at} {link.model_id} -> {link.hypothesis_id} "
                f"regime={link.effective_regime}"
            )
    return 0


def cmd_model_lifecycle(args) -> int:
    """Sprint 15: human-driven model lifecycle events (init/suspend/status)."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.lifecycle import (
        EVENT_DEMOTED,
        EVENT_KILLED,
        EVENT_SUSPENDED,
        ModelLifecycleRegistry,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "model_lifecycle.db"
    action = args.action
    if action == "status":
        if not db_path.exists():
            payload = {
                "model_id": args.model_id,
                "available": False,
                "state": "unknown",
                "count": 0,
                "history": [],
                "reasons": ["lifecycle registry not initialized (run init)"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(f"model-lifecycle status: not initialized for {args.model_id}")
            return 0
        registry = ModelLifecycleRegistry(db_path)
        history = registry.history(args.model_id)
        payload = {
            "model_id": args.model_id,
            "available": True,
            "state": registry.effective_state(args.model_id),
            "count": len(history),
            "history": [e.to_dict() for e in history],
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(
                f"model-lifecycle status: {args.model_id} -> "
                f"{payload['state']} ({len(history)} event(s))"
            )
        return 0

    registry = ModelLifecycleRegistry(db_path)
    if action == "init":
        event = registry.init(operator=getattr(args, "operator", "ops"))
    elif action == "suspend":
        if not args.model_id:
            print("model-lifecycle suspend requires --model-id")
            return 1
        event = registry.record_event(
            args.model_id,
            EVENT_SUSPENDED,
            reason=getattr(args, "reason", ""),
            operator=getattr(args, "operator", "ops"),
        )
    elif action == "revalidate":
        if not args.model_id:
            print("model-lifecycle revalidate requires --model-id")
            return 1
        event = registry.record_event(
            args.model_id,
            "REVALIDATED",
            reason=getattr(args, "reason", ""),
            operator=getattr(args, "operator", "ops"),
        )
    elif action == "demote":
        if not args.model_id or not args.to_stage:
            print("model-lifecycle demote requires --model-id and --to-stage")
            return 1
        event = registry.record_event(
            args.model_id,
            EVENT_DEMOTED,
            reason=getattr(args, "reason", ""),
            operator=getattr(args, "operator", "ops"),
            to_stage=args.to_stage,
        )
    elif action == "kill":
        if not args.model_id:
            print("model-lifecycle kill requires --model-id")
            return 1
        if getattr(args, "confirm", "") != "KILL_MODEL":
            print("model-lifecycle kill requires --confirm KILL_MODEL")
            return 1
        event = registry.record_event(
            args.model_id,
            EVENT_KILLED,
            reason=getattr(args, "reason", ""),
            operator=getattr(args, "operator", "ops"),
        )
    elif action == "check":
        if not db_path.exists():
            payload = {
                "model_id": args.model_id,
                "available": False,
                "state": "unknown",
                "is_killed": False,
                "demoted_to": None,
                "reasons": ["lifecycle registry not initialized (run init)"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(f"model-lifecycle check: not initialized for {args.model_id}")
            return 0
        registry = ModelLifecycleRegistry(db_path)
        demotion = registry.latest_demotion(args.model_id)
        payload = {
            "model_id": args.model_id,
            "available": True,
            "state": registry.effective_state(args.model_id),
            "is_killed": registry.is_killed(args.model_id),
            "demoted_to": demotion.to_stage if demotion is not None else None,
            "history_count": len(registry.history(args.model_id)),
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(
                f"model-lifecycle check: {args.model_id} state={payload['state']} "
                f"killed={payload['is_killed']} demoted_to={payload['demoted_to']}"
            )
        return 0
    else:
        print(f"unknown lifecycle action: {action}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(event.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"model-lifecycle {action}: {event.model_id} "
            f"receipt={event.receipt_hash[:12]}"
        )
    return 0


def cmd_model_health_check(args) -> int:
    """Sprint 15: read-only advisory model health (never suspends/writes)."""

    import json

    from sigforge.layer2_forecast.lifecycle import evaluate_model_health

    check = evaluate_model_health(
        decay=getattr(args, "decay", None),
        oos_ic_mean=getattr(args, "oos_ic_mean", None),
        walk_forward_passed=(
            True if getattr(args, "walk_forward_passed", False) else None
        ),
        risk_breach=bool(getattr(args, "risk_breach", False)),
    )
    if getattr(args, "json", False):
        print(json.dumps(check.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"model-health-check: healthy={check.healthy} "
            f"suspend_recommended={check.suspend_recommended}"
        )
        for reason in check.reasons:
            print(f"  - {reason}")
    return 0


def cmd_audit_reconcile(args) -> int:
    """Sprint 19: read-only runtime audit reconciliation (never writes)."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.reconciliation import reconcile_runtime_audit

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    report = reconcile_runtime_audit(data_dir)
    if getattr(args, "json", False):
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"audit-reconcile: ok={report.ok}")
        for finding in report.findings:
            print(f"  [{finding.severity}] {finding.code}: {finding.detail}")
    return 0 if report.ok else 1


def cmd_ensemble_trace(args) -> int:
    """Sprint 20: record/read forecast-ensemble traces (ops-triggered)."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.admission_receipt import AdmissionReceiptRegistry
    from sigforge.layer2_forecast.ensemble_governance import EnsembleGovernanceRegistry
    from sigforge.layer2_forecast.ensemble_trace import (
        ForecastEnsembleTraceRegistry,
        build_forecast_ensemble_trace,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    trace_db = data_dir / "model_governance" / "ensemble_trace.db"
    if args.action == "status":
        if not trace_db.exists():
            payload = {
                "trace_id": args.trace_id,
                "available": False,
                "reasons": ["no ensemble trace registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(f"ensemble-trace status: no trace for {args.trace_id}")
            return 0
        registry = ForecastEnsembleTraceRegistry(trace_db)
        history = registry.history(args.trace_id)
        latest = history[-1] if history else None
        payload = {
            "trace_id": args.trace_id,
            "available": True,
            "count": len(history),
            "latest": latest.to_dict() if latest is not None else None,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(
                f"ensemble-trace status: {args.trace_id} "
                f"({len(history)} record(s))"
            )
        return 0

    # record: read snapshot + receipts (read-only), then write the trace
    ensemble_registry = EnsembleGovernanceRegistry(
        data_dir / "model_governance" / "ensemble_registry.db"
    )
    receipt_registry = AdmissionReceiptRegistry(
        data_dir / "model_governance" / "admission_receipts.db"
    )
    latest_snapshot = ensemble_registry.latest()
    receipts_by_model: dict[str, Any] = {}
    for receipt in receipt_registry.history():
        if receipt.allowed:
            receipts_by_model.setdefault(receipt.model_id, receipt)
    model_ensemble = (
        json.loads(args.model_ensemble) if args.model_ensemble else {}
    )
    trace = build_forecast_ensemble_trace(
        trace_id=args.trace_id,
        symbol=args.symbol,
        horizon=args.horizon,
        model_ensemble=model_ensemble,
        ensemble_latest=latest_snapshot,
        receipts_by_model=receipts_by_model,
    )
    registry = ForecastEnsembleTraceRegistry(trace_db)
    registry.record(trace)
    if getattr(args, "json", False):
        print(json.dumps(trace.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"ensemble-trace record: {trace.trace_id} reconciled={trace.reconciled}"
        )
    return 0


def cmd_model_revalidation_status(args) -> int:
    """Sprint 21: read-only revalidation status (never writes)."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.lifecycle import (
        ModelLifecycleRegistry,
        evaluate_model_health,
    )
    from sigforge.layer2_forecast.revalidation import build_revalidation_status

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "model_lifecycle.db"
    if not db_path.exists():
        payload = {
            "model_id": args.model_id,
            "available": False,
            "reasons": ["lifecycle registry not initialized (run init)"],
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"model-revalidation-status: not initialized for {args.model_id}")
        return 0
    lifecycle = ModelLifecycleRegistry(db_path)
    health = evaluate_model_health(
        decay=getattr(args, "decay", None),
        oos_ic_mean=getattr(args, "oos_ic_mean", None),
        walk_forward_passed=(
            True if getattr(args, "walk_forward_passed", False) else None
        ),
        risk_breach=bool(getattr(args, "risk_breach", False)),
    )
    status = build_revalidation_status(
        model_id=args.model_id,
        lifecycle_registry=lifecycle,
        health_check=health,
        max_interval_days=getattr(args, "max_interval_days", 30),
    )
    payload = {"available": True, **status.to_dict()}
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"model-revalidation-status: {args.model_id} state={payload['state']} "
            f"due={payload['revalidation_due']} "
            f"suspend_recommended={payload['recommend_suspend']}"
        )
        for reason in payload["reasons"]:
            print(f"  - {reason}")
    return 0


def cmd_online_learning(args) -> int:
    """Sprint 22: online learning governance (policy/tick/proposal/status)."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.online_governance import (
        OnlineLearningGovernanceRegistry,
        build_online_governance_status,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    registry = OnlineLearningGovernanceRegistry(
        data_dir / "model_governance" / "online_learning.db"
    )
    action = args.action
    if action == "status":
        status = build_online_governance_status(registry)
        if getattr(args, "json", False):
            print(json.dumps(status.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(
                f"online-learning status: guarded={status.guarded} "
                f"ticks={status.tick_count} proposals={status.proposal_count}"
            )
        return 0
    if action == "policy":
        policy = registry.register_policy(
            enabled=str(getattr(args, "enabled", "false")).lower() == "true",
            mode=getattr(args, "mode", "dry_run"),
            scope=getattr(args, "scope", ""),
            config_fingerprint=getattr(args, "config_fingerprint", ""),
            operator=getattr(args, "operator", "ops"),
        )
        event = policy.to_dict()
    elif action == "tick":
        model_ids = [
            m.strip() for m in str(getattr(args, "model_ids", "")).split(",") if m.strip()
        ]
        decay = json.loads(args.decay_json) if getattr(args, "decay_json", None) else {}
        tick = registry.record_tick(
            model_ids=model_ids,
            decay_metrics=decay,
            operator=getattr(args, "operator", "ops"),
        )
        event = tick.to_dict()
    elif action == "proposal":
        if getattr(args, "status", ""):
            resolution = registry.resolve_proposal(
                args.proposal_id,
                status=args.status,
                operator=getattr(args, "operator", "ops"),
            )
            event = resolution.to_dict()
        else:
            proposal = registry.submit_proposal(
                model_id=args.model_id,
                patch_fingerprint=getattr(args, "patch_fingerprint", ""),
                operator=getattr(args, "operator", "ops"),
            )
            event = proposal.to_dict()
    else:
        print(f"unknown online-learning action: {action}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(event, ensure_ascii=False, indent=2))
    else:
        print(
            f"online-learning {action}: "
            f"{event.get('tick_id') or event.get('policy_id') or event.get('proposal_id') or ''}"
        )
    return 0


def cmd_portfolio_snapshot(args) -> int:
    """Sprint 23: record an append-only multi-asset portfolio snapshot."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.lifecycle import ModelLifecycleRegistry
    from sigforge.layer7_evolution.portfolio_governance import (
        MultiAssetPortfolioRegistry,
        build_portfolio_snapshot,
    )
    from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    promo_path = data_dir / "promotion" / "promotion_registry.db"
    lifecycle_path = data_dir / "model_governance" / "model_lifecycle.db"
    promotion_registry = PromotionRegistry(promo_path) if promo_path.exists() else None
    lifecycle_registry = (
        ModelLifecycleRegistry(lifecycle_path) if lifecycle_path.exists() else None
    )
    snapshot = build_portfolio_snapshot(
        universe=json.loads(args.universe),
        membership=json.loads(args.membership),
        allocation=json.loads(args.allocation),
        correlation_evidence=(
            json.loads(args.correlation_json)
            if getattr(args, "correlation_json", None)
            else {}
        ),
        target_stage=args.target_stage,
        config_fingerprint=getattr(args, "config_fingerprint", ""),
        promotion_registry=promotion_registry,
        lifecycle_registry=lifecycle_registry,
    )
    registry = MultiAssetPortfolioRegistry(
        data_dir / "model_governance" / "portfolio.db"
    )
    recorded = registry.record_snapshot(snapshot)
    if getattr(args, "json", False):
        print(json.dumps(recorded.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"portfolio-snapshot: v{recorded.version} "
            f"universe={len(recorded.universe)} "
            f"excluded={len(recorded.excluded_members)}"
        )
    return 0


def cmd_portfolio_status(args) -> int:
    """Sprint 23: read-only portfolio status (never writes)."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.portfolio_governance import (
        MultiAssetPortfolioRegistry,
        build_portfolio_status,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "portfolio.db"
    if not db_path.exists():
        payload = {
            "available": False,
            "latest": None,
            "count": 0,
            "reasons": ["no portfolio registry for profile"],
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("portfolio-status: no registry (read-only)")
        return 0
    status = build_portfolio_status(MultiAssetPortfolioRegistry(db_path))
    if getattr(args, "json", False):
        print(json.dumps(status.to_dict(), ensure_ascii=False, indent=2))
    else:
        latest = status.latest
        print(
            f"portfolio-status: {status.count} snapshot(s) "
            f"latest=v{latest.version if latest else '-'}"
        )
    return 0


def cmd_regime_model(args) -> int:
    """Sprint 24: regime/HMM detector register/status."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.regime_governance import (
        RegimeModelRegistry,
        build_regime_governance_status,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "regime_models.db"
    if args.action == "status":
        if not db_path.exists():
            payload = {
                "available": False,
                "latest_available": False,
                "latest": None,
                "evidence_count": 0,
                "reasons": ["no regime registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print("regime-model status: no registry (read-only)")
            return 0
        status = build_regime_governance_status(RegimeModelRegistry(db_path))
        if getattr(args, "json", False):
            print(json.dumps(status.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(
                f"regime-model status: latest_available={status.latest_available}"
            )
        return 0
    registry = RegimeModelRegistry(db_path)
    detector = registry.register(
        engine_type=args.engine_type,
        params_fingerprint=getattr(args, "params_fingerprint", ""),
        trained_on=getattr(args, "trained_on", ""),
        registered_by=getattr(args, "operator", "ops"),
    )
    if getattr(args, "json", False):
        print(json.dumps(detector.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"regime-model register: v{detector.version} "
            f"engine={detector.engine_type}"
        )
    return 0


def cmd_regime_evidence(args) -> int:
    """Sprint 24: emit regime evidence envelope (advisory, scope=system)."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.regime_governance import (
        RegimeEvidenceReport,
        RegimeModelRegistry,
        emit_regime_evidence_envelope,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    evidence_dir = Path(
        getattr(args, "evidence_dir", None) or (data_dir / "promotion" / "evidence")
    )
    registry = RegimeModelRegistry(
        data_dir / "model_governance" / "regime_models.db"
    )
    detector = next(
        (d for d in registry.history() if d.version == args.detector_version),
        None,
    )
    if detector is None:
        print(f"regime-evidence: detector v{args.detector_version} not found")
        return 1
    report = RegimeEvidenceReport(
        detector_version=args.detector_version,
        engine_type=detector.engine_type,
        dominant_regime=args.dominant,
        confidence=args.confidence,
        regime_probability=json.loads(args.probabilities_json),
        transition_matrix_fingerprint=getattr(
            args, "transition_matrix_fingerprint", None
        ),
        simulated=bool(getattr(args, "simulated", False)),
    )
    fingerprint = emit_regime_evidence_envelope(
        report, evidence_dir=evidence_dir
    )
    registry.record_evidence(args.detector_version, fingerprint)
    payload = {"fingerprint": fingerprint, "report": report.to_dict()}
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"regime-evidence emit: detector v{args.detector_version} "
            f"fingerprint={fingerprint[:12]}"
        )
    return 0


def cmd_regime_status(args) -> int:
    """Sprint 24: read-only regime governance status (never writes)."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.regime_governance import (
        RegimeModelRegistry,
        build_regime_governance_status,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "regime_models.db"
    if not db_path.exists():
        payload = {
            "available": False,
            "latest_available": False,
            "latest": None,
            "evidence_count": 0,
            "reasons": ["no regime registry for profile"],
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("regime-status: no registry (read-only)")
        return 0
    status = build_regime_governance_status(RegimeModelRegistry(db_path))
    if getattr(args, "json", False):
        print(json.dumps(status.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"regime-status: latest_available={status.latest_available}")
    return 0


def cmd_alpha_closure(args) -> int:
    """Sprint 25: alpha research lifecycle closure register/status."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.closure import (
        AlphaClosureRegistry,
        build_alpha_closure,
        build_alpha_closure_status,
    )
    from sigforge.layer7_evolution.alpha.model_hypothesis import (
        ModelHypothesisLinkRegistry,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "alpha_closure.db"
    if args.action == "status":
        if not db_path.exists():
            payload = {
                "hypothesis_id": args.hypothesis_id,
                "count": 0,
                "latest": None,
                "reasons": ["no alpha closure registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(
                    f"alpha-closure status: no registry for {args.hypothesis_id}"
                )
            return 0
        status = build_alpha_closure_status(
            AlphaClosureRegistry(db_path), args.hypothesis_id
        )
        if getattr(args, "json", False):
            print(json.dumps(status.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(
                f"alpha-closure status: {args.hypothesis_id} "
                f"({status.count} closure(s))"
            )
        return 0
    registry = AlphaClosureRegistry(db_path)
    link_registry = ModelHypothesisLinkRegistry(
        data_dir / "model_governance" / "model_hypothesis_links.db"
    )
    closure = build_alpha_closure(
        hypothesis_id=args.hypothesis_id,
        model_id=getattr(args, "model_id", ""),
        validation_envelopes=(
            json.loads(args.validation_envelopes)
            if getattr(args, "validation_envelopes", None)
            else {}
        ),
        promotion_stage=getattr(args, "promotion_stage", ""),
        promotion_receipt=getattr(args, "promotion_receipt", ""),
        research_evidence_fp=getattr(args, "research_evidence_fp", ""),
        registered_by=getattr(args, "operator", "ops"),
    )
    try:
        recorded = registry.record_closure(
            closure=closure, link_registry=link_registry
        )
    except ValueError as exc:
        print(f"alpha-closure register FAILED: {exc}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(recorded.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-closure register: {recorded.hypothesis_id} "
            f"closure={recorded.closure_id}"
        )
    return 0


def cmd_alpha_generation(args) -> int:
    """Sprint 26: alpha signal generation governance run/status."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.generation import (
        AlphaGenerationRegistry,
        build_alpha_generation_run,
        build_alpha_generation_status,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "alpha_generation.db"
    if args.action == "status":
        if not db_path.exists():
            payload = {
                "available": False,
                "count": 0,
                "latest": None,
                "reasons": ["no alpha generation registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print("alpha-generation status: no registry (read-only)")
            return 0
        status = build_alpha_generation_status(AlphaGenerationRegistry(db_path))
        if getattr(args, "json", False):
            print(json.dumps(status.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(f"alpha-generation status: {status.count} run(s)")
        return 0
    registry = AlphaGenerationRegistry(db_path)
    factor_ids = [
        f.strip()
        for f in str(getattr(args, "factor_ids", "")).split(",")
        if f.strip()
    ]
    drafts = (
        json.loads(args.drafts_json)
        if getattr(args, "drafts_json", None)
        else []
    )
    provenance = {
        "bars": getattr(args, "bars", 0),
        "first_ts": getattr(args, "first_ts", ""),
        "last_ts": getattr(args, "last_ts", ""),
    }
    run = build_alpha_generation_run(
        generator=getattr(args, "generator", ""),
        config_fingerprint=getattr(args, "config_fingerprint", ""),
        symbol=getattr(args, "symbol", ""),
        horizon=getattr(args, "horizon", 0),
        factor_ids=factor_ids,
        signal_count=getattr(args, "signal_count", 0),
        drafts=drafts,
        data_provenance=provenance,
        registered_by=getattr(args, "operator", "ops"),
    )
    try:
        recorded = registry.record_run(run=run)
    except ValueError as exc:
        print(f"alpha-generation run FAILED: {exc}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(recorded.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-generation run: {recorded.run_id} "
            f"generator={recorded.generator} signals={recorded.signal_count}"
        )
    return 0


def cmd_factor_closure(args) -> int:
    """Sprint 27: factor -> hypothesis -> signal closure register/status."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.factor_closure import (
        FactorHypothesisSignalClosureRegistry,
        build_factor_hypothesis_closure,
    )
    from sigforge.layer7_evolution.alpha.hypothesis_registry import (
        HypothesisRegistry,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "factor_closure.db"
    if args.action == "status":
        if not db_path.exists():
            payload = {
                "hypothesis_id": args.hypothesis_id,
                "count": 0,
                "latest": None,
                "reasons": ["no factor closure registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(
                    f"factor-closure status: no registry for {args.hypothesis_id}"
                )
            return 0
        registry = FactorHypothesisSignalClosureRegistry(db_path)
        history = registry.history(args.hypothesis_id)
        latest = history[-1] if history else None
        payload = {
            "hypothesis_id": args.hypothesis_id,
            "count": len(history),
            "latest": latest.to_dict() if latest is not None else None,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(
                f"factor-closure status: {args.hypothesis_id} "
                f"({len(history)} closure(s))"
            )
        return 0
    registry = FactorHypothesisSignalClosureRegistry(db_path)
    hypothesis_registry = HypothesisRegistry()
    closure = build_factor_hypothesis_closure(
        factor_id=getattr(args, "factor_id", ""),
        ic_envelope_fp=getattr(args, "ic_envelope_fp", ""),
        hypothesis_id=args.hypothesis_id,
        signal_spec=getattr(args, "signal_spec", ""),
        model_id=getattr(args, "model_id", ""),
        registered_by=getattr(args, "operator", "ops"),
    )
    try:
        recorded = registry.record_closure(
            closure=closure,
            hypothesis_exists=lambda hid: hypothesis_registry.get(hid) is not None,
        )
    except ValueError as exc:
        print(f"factor-closure register FAILED: {exc}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(recorded.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"factor-closure register: {recorded.factor_id} -> "
            f"{recorded.hypothesis_id} closure={recorded.closure_id}"
        )
    return 0


def cmd_orderbook_evidence(args) -> int:
    """Sprint 28: realtime orderbook alpha evidence (read-only + envelope emit)."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.realtime_alpha_evidence import (
        emit_realtime_alpha_evidence,
        realtime_orderbook_evidence,
    )

    store_path = Path(getattr(args, "store_path", "") or "")
    evidence_dir = Path(
        getattr(args, "evidence_dir", None)
        or (Path(getattr(args, "data_dir", "data/soak_testnet_v2")) / "promotion" / "evidence")
    )
    factor_ids = [
        f.strip()
        for f in str(getattr(args, "factor_ids", "")).split(",")
        if f.strip()
    ]
    if not store_path.exists():
        payload = {
            "no_data": True,
            "reasons": ["store path missing (fail-closed)"],
            "ic_mean": {},
            "oos_ic_mean": {},
            "factor_ids": factor_ids,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("orderbook-evidence realtime: NO_DATA (store missing)")
        return 1
    from sigforge.layer2_factor.store import FactorPanelStore

    store = FactorPanelStore(store_path)
    evidence = realtime_orderbook_evidence(
        store,
        factor_ids=factor_ids,
        exchange=getattr(args, "exchange", "binance_futures"),
        horizon=getattr(args, "horizon", "1m"),
        window_days=getattr(args, "window_days", 30),
    )
    fingerprint = None
    if not evidence.no_data:
        fingerprint = emit_realtime_alpha_evidence(
            evidence, evidence_dir=evidence_dir
        )
    payload = evidence.to_dict()
    payload["envelope_fingerprint"] = fingerprint
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"orderbook-evidence realtime: no_data={evidence.no_data} "
            f"windows={evidence.sample_windows}"
        )
    return 0 if not evidence.no_data else 1


def cmd_alpha_produce(args) -> int:
    """Production alpha signal: real factor panel -> signal -> S26/S28/S27."""

    import json

    from pathlib import Path

    from sigforge.layer2_factor.store import FactorPanelStore
    from sigforge.layer7_evolution.alpha.factor_closure import (
        FactorHypothesisSignalClosureRegistry,
    )
    from sigforge.layer7_evolution.alpha.generation import AlphaGenerationRegistry
    from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
    from sigforge.layer7_evolution.alpha.signal_production import (
        ProductionSignalProducer,
        maybe_record_closure,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    store_path = Path(getattr(args, "store_path", "") or (data_dir / "factor_panel.db"))
    if not store_path.exists():
        payload = {
            "signal": None,
            "reasons": ["factor panel store missing (fail-closed)"],
            "generation_run_id": None,
            "evidence_fingerprint": None,
            "closure_id": None,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("alpha-produce: NO_DATA (factor panel store missing)")
        return 1

    from sigforge.layer2_forecast.realtime_alpha_evidence import (
        emit_realtime_alpha_evidence,
        realtime_orderbook_evidence,
    )

    store = FactorPanelStore(store_path)
    generation_registry = AlphaGenerationRegistry(
        data_dir / "model_governance" / "alpha_generation.db"
    )
    closure_registry = FactorHypothesisSignalClosureRegistry(
        data_dir / "model_governance" / "factor_closure.db"
    )
    hypothesis_db = Path(
        getattr(args, "hypothesis_db", "")
        or (data_dir / "model_governance" / "hypotheses.db")
    )

    def hypothesis_exists(hypothesis_id: str) -> bool:
        if not hypothesis_db.exists():
            return False
        try:
            from sigforge.layer7_evolution.alpha.hypothesis_registry import (
                restore_from_ledger,
            )

            restored = restore_from_ledger(LifecycleLedger(hypothesis_db))
            return restored.get(hypothesis_id) is not None
        except Exception:  # noqa: BLE001 - fail-closed on ledger errors
            return False

    producer = ProductionSignalProducer(
        factor_store=store,
        generation_registry=generation_registry,
        closure_registry=closure_registry,
        hypothesis_id=getattr(args, "hypothesis_id", "ob_alpha_v1"),
        hypothesis_exists=hypothesis_exists,
    )
    measured_edge = None
    if getattr(args, "edge_from_evidence", False):
        from sigforge.layer7_evolution.alpha.evidence_validation import (
            validate_alpha_evidence,
        )
        from sigforge.layer7_evolution.alpha.measured_edge import (
            load_latest_measured_validation,
        )
        from sigforge.layer7_evolution.ledger import EvaluationLedger
        from sigforge.layer7_evolution.alpha.production_contract import (
            PRODUCTION_CONSERVATIVE_TCA_BPS,
            PRODUCTION_MIN_EDGE_BPS,
        )

        eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
        validation_record = load_latest_measured_validation(
            eval_ledger,
            getattr(args, "hypothesis_id", "ob_alpha_v1"),
        )
        measured_edge = validate_alpha_evidence(
            validation_record,
            hypothesis_id=getattr(args, "hypothesis_id", "ob_alpha_v1"),
            min_edge_bps=PRODUCTION_MIN_EDGE_BPS,
            tca_bps=PRODUCTION_CONSERVATIVE_TCA_BPS,
            expected_horizon=str(getattr(args, "horizon", 12)),
        )
        if measured_edge is None or not measured_edge.certified:
            payload = {
                "signal": None,
                "reasons": [
                    "edge-from-evidence FAIL-CLOSED: no certified measured "
                    "edge (missing/unmeasured/insufficient/stale/below "
                    "min_edge_bps)",
                ],
                "generation_run_id": None,
                "evidence_fingerprint": None,
                "closure_id": None,
                "measured_edge": None,
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print("alpha-produce --edge-from-evidence: FAIL-CLOSED")
            return 1
    result = producer.produce(
        symbol=getattr(args, "symbol", ""),
        horizon=getattr(args, "horizon", 12),
        exchange=getattr(args, "exchange", "binance_futures"),
        config_fingerprint=getattr(args, "config_fingerprint", ""),
        model_id=getattr(args, "model_id", ""),
        operator=getattr(args, "operator", "ops"),
        expected_edge_bps=(
            measured_edge.edge_bps if measured_edge is not None else None
        ),
    )
    if result.signal is None:
        payload = {
            "signal": None,
            "reasons": list(result.reasons),
            "generation_run_id": None,
            "evidence_fingerprint": None,
            "closure_id": None,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("alpha-produce: FAIL-CLOSED " + "; ".join(result.reasons))
        return 1

    evidence = realtime_orderbook_evidence(
        store,
        factor_ids=result.signal.factor_ids,
        exchange=getattr(args, "exchange", "binance_futures"),
        horizon=str(result.signal.horizon),
        window_days=getattr(args, "window_days", 7),
        min_windows=getattr(args, "min_windows", 10),
    )
    evidence_fingerprint = None
    closure = None
    if not evidence.no_data:
        evidence_dir = Path(
            getattr(args, "evidence_dir", "")
            or (data_dir / "promotion" / "evidence")
        )
        evidence_fingerprint = emit_realtime_alpha_evidence(
            evidence,
            evidence_dir=evidence_dir,
        )
        try:
            closure = maybe_record_closure(
                closure_registry,
                result.signal,
                ic_envelope_fp=evidence_fingerprint,
                hypothesis_exists=hypothesis_exists,
                operator=getattr(args, "operator", "ops"),
            )
        except ValueError as exc:
            print(f"alpha-produce: closure skipped: {exc}")

    run = result.generation_run
    payload = {
        "signal": result.signal.to_dict(),
        "generation_run_id": run.run_id if run is not None else None,
        "generation_receipt_hash": run.receipt_hash if run is not None else None,
        "evidence": evidence.to_dict(),
        "evidence_fingerprint": evidence_fingerprint,
        "closure_id": closure.closure_id if closure is not None else None,
        "closure_fingerprint": (
            closure.closure_fingerprint if closure is not None else None
        ),
        "measured_edge": (
            measured_edge.to_dict() if measured_edge is not None else None
        ),
        "reasons": [],
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-produce: alpha_ref={result.signal.alpha_ref} "
            f"edge={result.signal.expected_edge_bps or '-'} "
            f"run={run.run_id if run else '-'} "
            f"evidence={evidence_fingerprint or 'NO_DATA'} "
            f"closure={closure.closure_id if closure else '-'}"
        )
    return 0


def cmd_alpha_authority_readiness(args) -> int:
    """Wave K Phase 5: read-only authority readiness gate (never auto-enables)."""

    import json

    from sigforge.layer7_evolution.alpha.readiness_authority import (
        evaluate_authority_readiness,
    )
    from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS

    report = evaluate_authority_readiness(
        state_machine_complete=True,
        resolver_gating_ok=True,
        gate_consumer_ok=True,
        audit_binding_ok=True,
        comparison_ok=True,
        fail_closed_ok=True,
        default_path_zero_change=True,
        frozen_zone_zero_diff=True,
        canonical_hygiene_ok=True,
        expected_edge_bps=getattr(args, "edge_bps", None),
        edge_provenance=getattr(args, "edge_source", "none"),
        human_approved=bool(getattr(args, "approved", False)),
        integration_mode=getattr(args, "integration_mode", "audit_only"),
        min_edge_bps=PRODUCTION_MIN_EDGE_BPS,
    )
    if getattr(args, "json", False):
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-authority-readiness: technically={report.technically_ready} "
            f"evidence={report.evidence_ready} "
            f"operational={report.operationally_ready} "
            f"production_enablement={report.production_enablement_ready}"
        )
        for reason in report.reasons:
            print(f"  - {reason}")
    return 0 if report.production_enablement_ready else 1


def cmd_alpha_learning_triggers(args) -> int:
    """Wave L Phase 3: advisory learning-loop driver + H4 status view."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.learning_driver import (
        LearningLoopDriverConfig,
        h4_action_hint,
        run_learning_loop_driver,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    dec_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    registry_db = data_dir / "model_governance" / "alpha_registry.db"
    registry = None
    if registry_db.exists():
        from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
            AlphaLifecycleRegistry,
        )

        registry = AlphaLifecycleRegistry(registry_db)

    action = getattr(args, "action", "run")
    if action == "status":
        records: list[dict] = []
        for row in eval_ledger.by_kind("alpha_learning_trigger"):
            payload = dict(row.get("payload") or {})
            kind = str(payload.get("kind", ""))
            alpha_ref = str(payload.get("alpha_ref", ""))
            advisory = bool(payload.get("advisory_only", True))
            marker = (
                "HUMAN ACTION REQUIRED"
                if advisory
                else "informational"
            )
            records.append(
                {
                    "id": row.get("id"),
                    "created_at": row.get("created_at"),
                    "kind": kind,
                    "alpha_ref": alpha_ref,
                    "advisory_only": advisory,
                    "marker": marker,
                    "hint": h4_action_hint(kind, alpha_ref=alpha_ref or "<alpha_ref>"),
                }
            )
        payload_out = {
            "human_action_required": True,
            "count": len(records),
            "records": records,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload_out, ensure_ascii=False, indent=2))
        else:
            print(
                f"alpha-learning-triggers status: {len(records)} advisory "
                f"record(s) - HUMAN ACTION REQUIRED"
            )
            for record in records:
                print(
                    f"  - [{record['marker']}] {record['alpha_ref']}: "
                    f"{record['kind']} -> {record['hint']}"
                )
        return 0

    # run: operator-invoked on-demand driver call (force; advisory-only).
    result = run_learning_loop_driver(
        eval_ledger=eval_ledger,
        dec_ledger=dec_ledger,
        registry=registry,
        config=LearningLoopDriverConfig(
            operator=getattr(args, "operator", "ops"),
        ),
        force=True,
    )
    if result.skipped:
        payload = {
            "skipped": True,
            "reason": result.reason,
            "triggers": [],
            "no_data": False,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"alpha-learning-triggers run: SKIPPED - {result.reason}")
        return 0
    report = result.report
    if getattr(args, "json", False):
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        kinds = [t.kind for t in report.triggers]
        print(
            f"alpha-learning-triggers: triggers={len(report.triggers)} "
            f"kinds={sorted(set(kinds))} trades={report.total_trades} "
            f"no_data={report.no_data}"
        )
        for trigger in report.triggers:
            print(
                f"  - {trigger.alpha_ref}: {trigger.kind} (advisory_only=True)"
            )
    return 0


def cmd_alpha_combination_readiness(args) -> int:
    """Wave M Phase 5: read-only combination readiness gate (never enables)."""

    import json

    from sigforge.layer7_evolution.alpha.combination_readiness import (
        evaluate_combination_readiness,
    )

    report = evaluate_combination_readiness(
        combination_core_ok=True,
        decision_context_ok=True,
        weight_wiring_ok=True,
        comparison_ok=True,
        evidence_present=(
            int(getattr(args, "multi_alpha_count", 0) or 0) > 0
        ),
        evidence_source=getattr(args, "evidence_source", "none"),
        multi_alpha_count=int(getattr(args, "multi_alpha_count", 0) or 0),
        human_approved=bool(getattr(args, "approved", False)),
        integration_mode=getattr(args, "integration_mode", "audit_only"),
    )
    if getattr(args, "json", False):
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-combination-readiness: technically={report.technically_ready} "
            f"evidence={report.evidence_ready} "
            f"operational={report.operationally_ready} "
            f"production_enablement={report.production_enablement_ready}"
        )
        for reason in report.reasons:
            print(f"  - {reason}")
    return 0 if report.production_enablement_ready else 1


def cmd_alpha_runtime_readiness(args) -> int:
    """Wave N P5: read-only shadow runtime enablement readiness (no enable)."""

    import json

    from sigforge.layer7_evolution.alpha.runtime_readiness import (
        evaluate_runtime_enablement_readiness,
    )

    report = evaluate_runtime_enablement_readiness(
        provider_ok=True,
        shadow_runtime_ok=True,
        outcome_closure_ok=True,
        learning_driver_ok=True,
        evidence_source=getattr(args, "evidence_source", "none"),
        production_outcomes=int(
            getattr(args, "production_outcomes", 0) or 0
        ),
        human_approved=bool(getattr(args, "approved", False)),
        profile_enabled=bool(getattr(args, "profile_enabled", False)),
    )
    if getattr(args, "json", False):
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-runtime-readiness: technically={report.technically_ready} "
            f"evidence={report.evidence_ready} "
            f"operational={report.operationally_ready} "
            f"shadow_enablement={report.shadow_runtime_enablement_ready} "
            f"decision_authority={report.decision_authority_enabled}"
        )
        for reason in report.reasons:
            print(f"  - {reason}")
    return 0 if report.shadow_runtime_enablement_ready else 1


def cmd_multi_asset_signal(args) -> int:
    """Sprint 29: multi-asset signal snapshot/status."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.multi_asset_signal import (
        MultiAssetSignalRegistry,
        build_multi_asset_signal_snapshot,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "multi_asset_signal.db"
    if args.action == "status":
        if not db_path.exists():
            payload = {
                "available": False,
                "count": 0,
                "latest": None,
                "reasons": ["no multi-asset signal registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print("multi-asset-signal status: no registry (read-only)")
            return 0
        registry = MultiAssetSignalRegistry(db_path)
        history = registry.history()
        latest = history[-1] if history else None
        payload = {
            "available": bool(history),
            "count": len(history),
            "latest": latest.to_dict() if latest is not None else None,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(
                f"multi-asset-signal status: {len(history)} snapshot(s) "
                f"latest=v{latest.version if latest else '-'}"
            )
        return 0
    if not getattr(args, "universe", None) or not getattr(args, "per_symbol", None):
        print("multi-asset-signal snapshot requires --universe and --per-symbol")
        return 1
    registry = MultiAssetSignalRegistry(db_path)
    snapshot = build_multi_asset_signal_snapshot(
        universe=json.loads(args.universe),
        per_symbol=json.loads(args.per_symbol),
        cross_sectional_ic=(
            json.loads(args.cross_sectional_ic)
            if getattr(args, "cross_sectional_ic", None)
            else {}
        ),
        portfolio_version=getattr(args, "portfolio_version", None),
        config_fingerprint=getattr(args, "config_fingerprint", ""),
    )
    recorded = registry.record_snapshot(snapshot)
    if getattr(args, "json", False):
        print(json.dumps(recorded.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"multi-asset-signal snapshot: v{recorded.version} "
            f"universe={len(recorded.universe)} "
            f"excluded={len(recorded.excluded_symbols)}"
        )
    return 0


def cmd_alpha_generation_closure(args) -> int:
    """Sprint 30: generation closure register/status."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.generation import AlphaGenerationRegistry
    from sigforge.layer7_evolution.alpha.generation_closure import (
        AlphaGenerationClosureRegistry,
        build_alpha_generation_closure,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "alpha_generation_closure.db"
    if args.action == "status":
        if not db_path.exists():
            payload = {
                "available": False,
                "count": 0,
                "latest": None,
                "reasons": ["no alpha generation closure registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print("alpha-generation-closure status: no registry (read-only)")
            return 0
        registry = AlphaGenerationClosureRegistry(db_path)
        history = registry.history()
        latest = history[-1] if history else None
        payload = {
            "available": bool(history),
            "count": len(history),
            "latest": latest.to_dict() if latest is not None else None,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"alpha-generation-closure status: {len(history)} closure(s)")
        return 0
    registry = AlphaGenerationClosureRegistry(db_path)
    generation_registry = AlphaGenerationRegistry(
        data_dir / "model_governance" / "alpha_generation.db"
    )
    run_ids = {run.run_id for run in generation_registry.history()}
    closure = build_alpha_generation_closure(
        generation_run_id=args.generation_run_id,
        validation_envelopes=(
            json.loads(args.validation_envelopes)
            if getattr(args, "validation_envelopes", None)
            else {}
        ),
        promotion_stage=getattr(args, "promotion_stage", ""),
        promotion_receipt=getattr(args, "promotion_receipt", ""),
        registered_by=getattr(args, "operator", "ops"),
    )
    try:
        recorded = registry.record_closure(
            closure=closure,
            generation_run_exists=lambda rid: rid in run_ids,
        )
    except ValueError as exc:
        print(f"alpha-generation-closure register FAILED: {exc}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(recorded.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-generation-closure register: {recorded.generation_run_id} "
            f"closure={recorded.closure_id}"
        )
    return 0


def cmd_online_learning_eligibility(args) -> int:
    """Sprint 30: read-only online-learning eligibility (never enables)."""

    import json

    from sigforge.layer7_evolution.alpha.generation_closure import (
        evaluate_online_learning_eligibility,
    )

    eligibility = evaluate_online_learning_eligibility(
        generation_closed=bool(getattr(args, "generation_closed", False)),
        scorecard_stable=bool(getattr(args, "scorecard_stable", False)),
        drift_monitored=bool(getattr(args, "drift_monitored", False)),
        model_versioning_exists=bool(getattr(args, "model_versioning", False)),
        policy_dry_run=bool(getattr(args, "policy_dry_run", False)),
    )
    if getattr(args, "json", False):
        print(json.dumps(eligibility.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"online-learning-eligibility: eligible={eligibility.eligible}"
        )
        for reason in eligibility.reasons:
            print(f"  - {reason}")
    return 0


def cmd_alpha_attribution(args) -> int:
    """Wave G-A: read-only alpha attribution via decision-ledger trace."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.attribution import (
        build_alpha_attribution,
    )
    from sigforge.layer7_evolution.alpha.trace import AlphaTraceResolver
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    dec_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    resolver = AlphaTraceResolver(
        events_provider=lambda cid: dec_ledger.get_chain(cid)
    )
    kinds = [
        k.strip()
        for k in str(getattr(args, "kinds", "live_alpha,paper_alpha")).split(",")
        if k.strip()
    ]
    records: list[dict] = []
    for kind in kinds:
        records.extend(eval_ledger.by_kind(kind))
    alpha_refs = None
    if getattr(args, "auto", False):
        registry_db = data_dir / "model_governance" / "alpha_registry.db"
        if not registry_db.exists():
            payload = {
                "available": False,
                "reasons": ["no alpha registry for profile (fail-closed)"],
                "total_trades": 0,
                "resolved_count": 0,
                "unmatched_trades": 0,
                "coverage_ratio": 0.0,
                "per_alpha": {},
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print("alpha-attribution --auto: NO_DATA (no alpha registry)")
            return 1
        from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
            AlphaLifecycleRegistry,
        )

        alpha_refs = AlphaLifecycleRegistry(registry_db).all_refs()
    report = build_alpha_attribution(
        records,
        alpha_refs=alpha_refs,
        alpha_ref_resolver=resolver.resolve,
    )
    from sigforge.layer7_evolution.alpha.attribution import (
        evaluate_attribution_coverage,
    )

    verdict = evaluate_attribution_coverage(
        report,
        min_coverage=float(getattr(args, "min_coverage", 1.0) or 1.0),
        max_unmatched=int(getattr(args, "max_unmatched", 0) or 0),
    )
    if getattr(args, "json", False):
        payload = dict(report.to_dict())
        payload["coverage_gate"] = verdict.to_dict()
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-attribution: total={report.total_trades} "
            f"resolved={report.resolved_count} "
            f"unmatched={report.unmatched_trades} "
            f"coverage={report.coverage_ratio}"
        )
        print(
            f"coverage-gate: {'PASS' if verdict.passed else 'FAIL'} "
            f"(min_coverage={verdict.min_coverage} "
            f"max_unmatched={verdict.max_unmatched})"
        )
        for reason in verdict.reasons:
            print(f"  - {reason}")
    return 0 if verdict.passed else 1


def cmd_alpha_readiness(args) -> int:
    """Wave G-A: read-only production alpha readiness (READY != ENABLED)."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.generation_closure import (
        evaluate_online_learning_eligibility,
    )
    from sigforge.layer7_evolution.alpha.production_readiness import (
        assess_readiness_from_components,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    dec_db = data_dir / "sigforge_decision_ledger.db"
    eval_db = data_dir / "sigforge_evaluation.db"

    def bridge_ok() -> bool:
        from sigforge.layer7_evolution.alpha.runtime_bridge import (
            AlphaSignalRuntimeBridge,
        )

        return AlphaSignalRuntimeBridge() is not None

    def resolver_ok() -> bool:
        if not dec_db.exists():
            return False
        from sigforge.layer7_evolution.alpha.trace import AlphaTraceResolver
        from sigforge.persistence.decision_ledger import DecisionLedger

        ledger = DecisionLedger(dec_db)
        AlphaTraceResolver(events_provider=lambda cid: ledger.get_chain(cid))
        ledger.get_chain("__probe__")
        return True

    def attribution_ok() -> bool:
        if not eval_db.exists():
            return False
        from sigforge.layer7_evolution.ledger import EvaluationLedger

        EvaluationLedger(eval_db).count("live_alpha")
        return True

    def eligibility_ok() -> bool:
        return evaluate_online_learning_eligibility(
            generation_closed=bool(getattr(args, "generation_closed", False)),
            scorecard_stable=bool(getattr(args, "scorecard_stable", False)),
            drift_monitored=bool(getattr(args, "drift_monitored", False)),
            model_versioning_exists=bool(getattr(args, "model_versioning", False)),
            policy_dry_run=bool(getattr(args, "policy_dry_run", False)),
        ).eligible

    readiness = assess_readiness_from_components(
        bridge_probe=bridge_ok,
        trace_resolver_probe=resolver_ok,
        attribution_probe=attribution_ok,
        eligibility_probe=eligibility_ok,
    )
    if getattr(args, "json", False):
        print(json.dumps(readiness.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"alpha-readiness: ready={readiness.ready} enabled={readiness.enabled}")
        for reason in readiness.reasons:
            print(f"  - {reason}")
    return 0 if readiness.ready else 1


def cmd_alpha_registry(args) -> int:
    """Wave H1: alpha lifecycle registry register/status."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "alpha_registry.db"
    if args.action == "status":
        if not db_path.exists():
            payload = {
                "alpha_ref": args.alpha_ref,
                "available": False,
                "state": "unknown",
                "reasons": ["no alpha registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(f"alpha-registry status: no registry for {args.alpha_ref}")
            return 0
        status = AlphaLifecycleRegistry(db_path).status(args.alpha_ref)
        if getattr(args, "json", False):
            print(json.dumps(status, ensure_ascii=False, indent=2))
        else:
            print(
                f"alpha-registry status: {args.alpha_ref} -> "
                f"{status['state']} (available={status['available']})"
            )
        return 0
    registry = AlphaLifecycleRegistry(db_path)
    evidence = (
        json.loads(args.evidence)
        if getattr(args, "evidence", None)
        else {}
    )
    try:
        record = registry.register(
            alpha_ref=args.alpha_ref,
            hypothesis_id=getattr(args, "hypothesis_id", ""),
            model_id=getattr(args, "model_id", ""),
            source=getattr(args, "source", ""),
            evidence_fingerprints=evidence,
            generation_run_id=getattr(args, "generation_run_id", ""),
            closure_receipt=getattr(args, "closure_receipt", ""),
        )
    except ValueError as exc:
        print(f"alpha-registry register FAILED: {exc}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(record.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-registry register: {record.alpha_ref} "
            f"state={record.initial_state}"
        )
    return 0


def cmd_alpha_health(args) -> int:
    """Wave H2: read-only alpha health score."""

    import json
    from pathlib import Path

    from sigforge.layer7_evolution.alpha.lifecycle_governance.health import (
        build_alpha_health,
    )

    auto = bool(getattr(args, "auto", False))
    validation = (
        json.loads(args.validation_json)
        if getattr(args, "validation_json", None)
        else None
    )
    runtime = (
        json.loads(args.runtime_json)
        if getattr(args, "runtime_json", None)
        else None
    )
    decay = getattr(args, "decay", None)
    if auto and validation is None and runtime is None:
        data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
        db_path = data_dir / "model_governance" / "alpha_registry.db"
        if not db_path.exists():
            payload = {
                "alpha_ref": args.alpha_ref,
                "state": "not_scored",
                "score": None,
                "reasons": ["no alpha registry for profile (fail-closed)"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(f"alpha-health: no registry for {args.alpha_ref}")
            return 1
        from sigforge.layer7_evolution.alpha.evidence_provider import (
            build_evidence_provider,
        )
        from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
            AlphaLifecycleRegistry,
        )

        registry = AlphaLifecycleRegistry(db_path)
        provider = build_evidence_provider(data_dir, registry=registry)
        bundle = provider.resolve(args.alpha_ref)
        validation = bundle.validation
        runtime = bundle.runtime
        decay = bundle.decay
    health = build_alpha_health(
        alpha_ref=args.alpha_ref,
        validation=validation,
        runtime=runtime,
        decay=decay,
    )
    if getattr(args, "json", False):
        print(json.dumps(health.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-health: {args.alpha_ref} state={health.state} "
            f"score={health.score}"
        )
    return 0


def cmd_alpha_evidence(args) -> int:
    """Wave J: read-only alpha evidence assembly from profile ledgers."""

    import json
    from pathlib import Path

    from sigforge.layer7_evolution.alpha.evidence_provider import (
        build_evidence_provider,
    )
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "alpha_registry.db"
    if not db_path.exists():
        payload = {
            "alpha_ref": args.alpha_ref,
            "no_data": True,
            "reasons": ["no alpha registry for profile"],
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"alpha-evidence: no registry for {args.alpha_ref}")
        return 1
    registry = AlphaLifecycleRegistry(db_path)
    provider = build_evidence_provider(data_dir, registry=registry)
    bundle = provider.resolve(
        args.alpha_ref,
        window_days=getattr(args, "window_days", 0),
        min_coverage=getattr(args, "min_coverage", 0.0),
    )
    if getattr(args, "json", False):
        print(json.dumps(bundle.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-evidence: {args.alpha_ref} no_data={bundle.no_data} "
            f"sources={list(bundle.sources)} stale={bundle.stale}"
        )
    return 0 if not bundle.no_data else 1


def cmd_alpha_decay(args) -> int:
    """Wave H3: read-only alpha decay assessment."""

    import json

    from sigforge.layer7_evolution.alpha.lifecycle_governance.decay import (
        assess_alpha_decay,
    )

    assessment = assess_alpha_decay(
        alpha_ref=args.alpha_ref,
        decay=getattr(args, "decay", None),
        threshold=getattr(args, "threshold", 0.5),
        trend=getattr(args, "trend", None),
        health_state=getattr(args, "health_state", None),
    )
    if getattr(args, "json", False):
        print(json.dumps(assessment.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-decay: {args.alpha_ref} breach={assessment.breach} "
            f"suspend_recommended={assessment.recommend_suspend} "
            f"retire_recommended={assessment.recommend_retire}"
        )
    return 0


def cmd_alpha_lifecycle(args) -> int:
    """Wave H4: alpha promotion governance (human CLI)."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "alpha_registry.db"
    if args.action == "state":
        if not db_path.exists():
            payload = {
                "alpha_ref": args.alpha_ref,
                "available": False,
                "state": "unknown",
                "reasons": ["no alpha registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(f"alpha-lifecycle state: no registry for {args.alpha_ref}")
            return 0
        status = AlphaLifecycleRegistry(db_path).status(args.alpha_ref)
        if getattr(args, "json", False):
            print(json.dumps(status, ensure_ascii=False, indent=2))
        else:
            print(
                f"alpha-lifecycle state: {args.alpha_ref} -> "
                f"{status['state']}"
            )
        return 0

    registry = AlphaLifecycleRegistry(db_path)
    from sigforge.layer7_evolution.alpha.lifecycle_governance.promotion import (
        AlphaPromotionGovernance,
    )

    gov = AlphaPromotionGovernance(registry)
    to_state = ""
    if args.action == "promote":
        to_state = getattr(args, "to", "")
        if to_state not in ("shadow", "live"):
            print("alpha-lifecycle promote requires --to shadow|live")
            return 1
    elif args.action == "suspend":
        to_state = "suspended"
    elif args.action == "retire":
        to_state = "retired"
        if getattr(args, "confirm", "") != "RETIRE_ALPHA":
            print("alpha-lifecycle retire requires --confirm RETIRE_ALPHA")
            return 1

    health = None
    if getattr(args, "health_json", None):
        from sigforge.layer7_evolution.alpha.lifecycle_governance.health import (
            build_alpha_health,
        )

        payload = json.loads(args.health_json)
        health = build_alpha_health(
            alpha_ref=args.alpha_ref,
            validation=payload.get("validation"),
            runtime=payload.get("runtime"),
            decay=payload.get("decay"),
        )
    decay_assessment = None
    if getattr(args, "decay_json", None):
        from sigforge.layer7_evolution.alpha.lifecycle_governance.decay import (
            assess_alpha_decay,
        )

        payload = json.loads(args.decay_json)
        decay_assessment = assess_alpha_decay(
            alpha_ref=args.alpha_ref,
            decay=payload.get("decay"),
            threshold=payload.get("threshold", 0.5),
            trend=payload.get("trend"),
            health_state=payload.get("health_state"),
        )
    try:
        event = gov.transition(
            args.alpha_ref,
            to_state,
            reason=getattr(args, "reason", ""),
            operator=getattr(args, "operator", "ops"),
            human_approved=bool(getattr(args, "human_approve", False)),
            health=health,
            decay_assessment=decay_assessment,
        )
    except ValueError as exc:
        print(f"alpha-lifecycle {args.action} FAILED: {exc}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(event.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-lifecycle {args.action}: {args.alpha_ref} "
            f"{event.from_state} -> {event.to_state}"
        )
    return 0


def cmd_alpha_runtime_resolve(args) -> int:
    """Wave I P3: read-only alpha runtime resolver.

    Signals are supplied by the production chain via --signals-json; the
    resolver only filters candidates by governance eligibility. Never invents
    signals.
    """

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.lifecycle_governance.decay import (
        assess_alpha_decay,
    )
    from sigforge.layer7_evolution.alpha.lifecycle_governance.health import (
        build_alpha_health,
    )
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.alpha.lifecycle_governance.runtime_resolver import (
        AlphaRuntimeResolver,
    )
    from sigforge.layer7_evolution.alpha.runtime_bridge import AlphaSignalInput

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "alpha_registry.db"
    candidate_refs = [
        r.strip()
        for r in str(getattr(args, "candidate_refs", "")).split(",")
        if r.strip()
    ]
    signals = json.loads(args.signals_json)
    health_map = (
        json.loads(args.health_json) if getattr(args, "health_json", None) else {}
    )
    decay_map = (
        json.loads(args.decay_json) if getattr(args, "decay_json", None) else {}
    )
    auto = bool(getattr(args, "auto", False))
    if auto and db_path.exists() and (not health_map or not decay_map):
        from sigforge.layer7_evolution.alpha.evidence_provider import (
            build_evidence_provider,
        )

        registry_probe = AlphaLifecycleRegistry(db_path)
        provider = build_evidence_provider(data_dir, registry=registry_probe)
        for ref in candidate_refs:
            bundle = provider.resolve(ref)
            if ref not in health_map:
                health_map[ref] = {
                    "validation": bundle.validation,
                    "runtime": bundle.runtime,
                    "decay": bundle.decay,
                }
            if ref not in decay_map:
                decay_map[ref] = (
                    {"decay": bundle.decay, "threshold": 0.5}
                    if bundle.decay is not None
                    else {}
                )
    if not db_path.exists():
        payload = {
            "symbol": args.symbol,
            "regime": getattr(args, "regime", ""),
            "mode": getattr(args, "mode", "live"),
            "eligible": [],
            "rejected": [
                {"alpha_ref": ref, "reasons": ["no alpha registry for profile"]}
                for ref in candidate_refs
            ],
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("alpha-runtime-resolve: no registry (fail-closed)")
        return 1
    registry = AlphaLifecycleRegistry(db_path)

    def signal_provider(alpha_ref: str):
        payload = signals.get(alpha_ref)
        if not payload:
            return None
        return AlphaSignalInput(**payload)

    def health_provider(alpha_ref: str):
        payload = health_map.get(alpha_ref)
        if not payload:
            return None
        return build_alpha_health(
            alpha_ref=alpha_ref,
            validation=payload.get("validation"),
            runtime=payload.get("runtime"),
            decay=payload.get("decay"),
        )

    def decay_provider(alpha_ref: str):
        payload = decay_map.get(alpha_ref)
        if not payload:
            return None
        return assess_alpha_decay(
            alpha_ref=alpha_ref,
            decay=payload.get("decay"),
            threshold=payload.get("threshold", 0.5),
            trend=payload.get("trend"),
            health_state=payload.get("health_state"),
        )

    resolver = AlphaRuntimeResolver(
        registry=registry,
        health_provider=health_provider,
        decay_provider=decay_provider,
        signal_provider=signal_provider,
    )
    resolved = resolver.resolve(
        candidate_refs,
        symbol=getattr(args, "symbol", "BTC/USDT"),
        regime=getattr(args, "regime", ""),
        mode=getattr(args, "mode", "live"),
    )
    if getattr(args, "json", False):
        print(json.dumps(resolved.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-runtime-resolve: {len(resolved.eligible)} eligible / "
            f"{len(resolved.rejected)} rejected"
        )
    return 0


def cmd_offline_sizing_train(args) -> int:
    from sigforge.application.factory import build_app
    from sigforge.layer7_evolution.rl.offline_sizing import (
        save_offline_sizing_policy,
        train_offline_sizing_policy,
    )

    app = build_app("paper", with_execution=False)
    if app.evaluation_ledger is None or app.settings is None:
        print("offline sizing requires evaluation ledger")
        return 1
    evo = app.settings.evolution
    policy = train_offline_sizing_policy(
        app.evaluation_ledger,
        min_samples=evo.offline_sizing_min_samples,
    )
    path = save_offline_sizing_policy(evo.offline_sizing_path, policy)
    if args.apply:
        print("note: set evolution.offline_sizing_enabled: true in config and restart serve")
    payload = {
        "path": str(path),
        "size_multiplier": policy.size_multiplier,
        "sharpe": policy.sharpe,
        "max_drawdown_pct": policy.max_drawdown_pct,
        "win_rate": policy.win_rate,
        "sample_n": policy.sample_n,
        "message": policy.message,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"offline-sizing saved to {path}")
        print(
            f"  multiplier={policy.size_multiplier:.3f} samples={policy.sample_n} "
            f"sharpe={policy.sharpe} max_dd_pct={policy.max_drawdown_pct}"
        )
        if policy.message:
            print(f"  {policy.message}")
    return 0 if policy.sample_n >= evo.offline_sizing_min_samples else 1


def cmd_certification_decide(args) -> int:
    """Run the unique Certification Authority on a sealed EvidencePackage.

    DEC-CERTAUTH-2026-09-16 / CHG-2026-09-015: certification is a
    research-unit/strategy-version lifecycle event triggered by an explicit
    governance command - never an hourly or runtime decision path.
    """
    import json
    from pathlib import Path

    from sigforge.application.decision_store import DecisionStore
    from sigforge.application.research_certification import evaluate_evidence_package
    from sigforge.contracts.evidence_package import EvidencePackage

    try:
        package = EvidencePackage.load(Path(args.package))
    except Exception as exc:  # noqa: BLE001 - fail-closed CLI error reporting
        print(f"ERROR: invalid evidence package: {exc}")
        return 2

    decision = evaluate_evidence_package(package)

    target = Path(args.out)
    store = DecisionStore([target])
    written = store.write(decision, target)

    payload = {
        "decision": decision.decision,
        "decision_id": decision.decision_id,
        "decision_fingerprint": decision.decision_fingerprint,
        "evidence_fingerprint": decision.evidence_fingerprint,
        "package_id": package.package_id,
        "criteria_results": decision.criteria_results,
        "decision_reason": decision.decision_reason,
        "artifact": str(written),
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, sort_keys=True, indent=2))
    else:
        print("decision:", decision.decision)
        print("decision_id:", decision.decision_id)
        print("evidence_fingerprint:", decision.evidence_fingerprint)
        print("artifact:", written)
    if decision.decision == "INVALID":
        return 2
    return 0


def cmd_strategy_definition_register(args) -> int:
    """Register one human-authored CanonicalStrategyDefinition (SG-02).

    The canonical producer already exists (`StrategyDefinitionRegistry.register`);
    this command is only its caller. Per SG-02 the definition is the *source* of
    `strategy_identity` / `strategy_version`, so every value must come from the
    supplied file: nothing is inferred from a hypothesis, model version, feature
    version or strategy id.

    It writes only the definition catalog. It never writes Production Strategy
    Authority, never certifies, and never makes anything ACTIVE.
    """
    import json
    from pathlib import Path

    from sigforge.application.strategy_definition_registry import (
        StrategyDefinitionRegistry,
        StrategyDefinitionRegistryError,
    )
    from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition

    source = Path(args.file)
    try:
        document = json.loads(source.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - fail-closed CLI error reporting
        print(f"ERROR: unreadable strategy definition: {exc}")
        return 2
    if isinstance(document, dict) and "definition" in document:
        document = document["definition"]
    try:
        definition = CanonicalStrategyDefinition.model_validate(document)
    except Exception as exc:  # noqa: BLE001 - fail-closed CLI error reporting
        print(f"ERROR: invalid canonical strategy definition: {exc}")
        return 2

    registry_path = Path(args.registry)
    registry = StrategyDefinitionRegistry(registry_path)
    try:
        stored = registry.register(definition)
        resolved = registry.resolve(stored.strategy_version_ref)
    except StrategyDefinitionRegistryError as exc:
        print(f"ERROR: {exc}")
        return 2
    if resolved.canonical_payload() != stored.canonical_payload():
        print("ERROR: STRATEGY_DEFINITION_ROUND_TRIP_MISMATCH")
        return 2

    payload = {
        "strategy_identity": stored.strategy_identity,
        "strategy_version": stored.strategy_version,
        "strategy_version_ref": stored.strategy_version_ref,
        "strategy_lineage_id": stored.strategy_lineage_id,
        "source_hypothesis_ref": stored.source_hypothesis_ref,
        "registry": str(registry_path),
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, sort_keys=True, indent=2))
    else:
        print("strategy_identity:", stored.strategy_identity)
        print("strategy_version:", stored.strategy_version)
        print("strategy_version_ref:", stored.strategy_version_ref)
        print("registry:", registry_path)
        print("note: registration is a catalog write only; no authority is granted")
    return 0
