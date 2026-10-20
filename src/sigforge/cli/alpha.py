from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import tempfile
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

from sigforge.layer7_evolution.alpha.draft import (
    DraftHypothesis,
    DraftStore,
    ReviewState,
    approve_draft,
    check_draft_against_memory,
    draft_from_legacy,
    mark_reviewed,
    reject_draft,
    validate_draft_contract,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import (
    HypothesisRegistry,
    restore_from_ledger,
)
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.memory import build_memory_view

if TYPE_CHECKING:
    from sigforge.layer7_evolution.alpha.spec import SourceSpec

_DEFAULT_DATA_DIR = Path("data")
_LEDGER_DB_NAME = "alpha_lifecycle.db"
_DRAFT_STORE_NAME = "alpha_drafts.json"


def _paths(data_dir: str | None) -> tuple[Path, Path]:
    base = Path(data_dir or _DEFAULT_DATA_DIR)
    return base / _LEDGER_DB_NAME, base / _DRAFT_STORE_NAME

def _validate_store_paths(
    data_dir: str | None,
    factor_override: str | None,
    signal_override: str | None,
) -> tuple[Path, Path]:
    """Resolve factor / signal store db paths (defaults follow app settings)."""
    base = Path(data_dir or _DEFAULT_DATA_DIR)
    factor = Path(factor_override) if factor_override else base / "factor_panel.db"
    signal = Path(signal_override) if signal_override else base / "sigforge_signals.db"
    return factor, signal


def _parse_validate_source(raw: str) -> "SourceSpec":
    """Parse --source into a SourceSpec (factor:<id> | signal:<spec>)."""
    from sigforge.layer7_evolution.alpha.spec import SourceSpec

    if raw.startswith("factor:"):
        return SourceSpec.for_factor(raw[len("factor:"):])
    if raw.startswith("signal:"):
        return SourceSpec.for_signal(raw[len("signal:"):])
    raise ValueError("--source must be 'factor:<id>' or 'signal:<spec>'")


def _eval_db_path(args) -> Path:
    """EvaluationLedger path for B5 outcome commands (--eval-db wins)."""
    if args.eval_db:
        return Path(args.eval_db)
    db_path, _ = _paths(args.data_dir)
    return db_path.parent / "sigforge_evaluation.db"


def _outcome_policy_template():
    from sigforge.layer7_evolution.bandit.arms import ARM_IDS
    from sigforge.layer7_evolution.bandit.context import CONTEXT_DIM
    from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB

    return DiscountedLinUCB(arms=ARM_IDS, dim=CONTEXT_DIM, alpha=1.0, gamma=0.98)


def _context_vector(raw: str | None):
    import numpy as np

    from sigforge.layer7_evolution.bandit.context import CONTEXT_DIM

    if raw is None:
        return np.zeros(CONTEXT_DIM, dtype=float)
    try:
        values = json.loads(raw)
    except ValueError as exc:
        raise ValueError(f"invalid --context-json: {exc}") from None
    if not isinstance(values, list) or not all(isinstance(v, (int, float)) for v in values):
        raise ValueError("--context-json must be a JSON list of numbers")
    return np.array(values, dtype=float)

def _load_registry(db_path: Path) -> tuple[HypothesisRegistry, LifecycleLedger]:
    """File-backed registry over the Lifecycle Ledger (cross-cycle Memory).

    Rebuilds the projection from the ledger, reviving draft-approved
    hypotheses (H06+) that are not builtins (restore_from_ledger).
    """
    ledger = LifecycleLedger(db_path)
    return restore_from_ledger(ledger), ledger


def _parse_ic_range(raw: str) -> tuple[float, float]:
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 2:
        raise argparse.ArgumentTypeError("expected LO,HI")
    try:
        return float(parts[0]), float(parts[1])
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid number in {raw!r}") from None


def _seed_from_legacy(args) -> DraftHypothesis:
    """Data injection: seed the draft from the deprecated legacy generator."""
    from sigforge.cli.helpers import analysis_app
    from sigforge.layer3_research.hypothesis import generate_factor_hypothesis

    app = analysis_app()
    snapshot = asyncio.run(app.hub.get_snapshot(args.symbol))
    legacy = asyncio.run(
        generate_factor_hypothesis(
            args.symbol,
            snapshot,
            snapshot.news,
            use_llm=not args.no_llm,
        )
    )
    return draft_from_legacy(legacy, author_of_record=args.author or "", symbol=args.symbol).draft


def _draft_from_args(args) -> DraftHypothesis:
    seed = _seed_from_legacy(args) if args.from_legacy else None
    source = args.source or (seed.source if seed else "")
    return DraftHypothesis(
        draft_id="",
        source=source,
        expected_direction=args.direction or (seed.expected_direction if seed else ""),
        effective_regime=args.regime or (seed.effective_regime if seed else ""),
        falsifiable_ic_range=args.ic_range or (seed.falsifiable_ic_range if seed else None),
        invalidation_condition=args.invalidation or (seed.invalidation_condition if seed else ""),
        description=args.description or (seed.description if seed else ""),
        name=args.name or (seed.name if seed else ""),
        rationale=args.rationale or (seed.rationale if seed else ""),
        author_of_record=args.author or (seed.author_of_record if seed else ""),
        symbol=args.symbol,
        provenance=(
            tuple(x.strip() for x in args.provenance.split(",") if x.strip())
            if args.provenance
            else (seed.provenance if seed else ())
        ),
        extends_prior=args.extends or (seed.extends_prior if seed else None),
        human_override=args.override or (seed.human_override if seed else None),
    )


def _new_draft_id() -> str:
    from sigforge.layer7_evolution.alpha.draft import new_draft_id as gen

    return gen()


def _parse_csv(raw: str) -> list[str]:
    return [x.strip() for x in raw.split(",") if x.strip()]


def _parse_lineage(raw: str):
    """Parse --allowed-lineage codes; empty -> all six LineageBasis codes."""
    from sigforge.layer7_evolution.alpha.lineage import LineageBasis
    from sigforge.layer7_evolution.alpha.research_directive import ALL_LINEAGE_BASES

    if not raw:
        return ALL_LINEAGE_BASES
    try:
        return tuple(LineageBasis(code) for code in _parse_csv(raw))
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid lineage code in {raw!r}") from None


def _new_batch_id() -> str:
    return f"B-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}-{uuid4().hex[:6]}"


def _draft_line(d: DraftHypothesis) -> str:
    state = "" if d.review_state is ReviewState.PENDING else f" [{d.review_state.value}]"
    batch = f" batch={d.batch_id}" if d.batch_id else ""
    return (f"{d.draft_id}  {d.source:24} {d.expected_direction or '-':8} "
            f"{d.effective_regime or '-':16} author={d.author_of_record or '-'}{state}{batch}")


def cmd_alpha_validate(args: argparse.Namespace) -> int:
    """EP1 Phase 3 - production wiring validation for one hypothesis.

    Human-triggered (W2/ADR-0501): the CLI never approves. This runs the real
    chain run_validation (measure -> scorecard -> spec gate -> evidence ->
    lifecycle transition) for one registered hypothesis.

    Source resolution: --source factor:<id> | signal:<spec> when given;
    otherwise defaults to factor:<hypothesis.source> (the factor-path
    convention shared with the canonical validation entry). Signal specs additionally require
    --symbol (single-symbol time-series IC, ADR-0506 AD-1).

    --dry-run runs the full chain against throwaway copies of the involved
    stores; production db files are byte-identical afterwards.
    """
    from sigforge.layer2_factor.store import FactorPanelStore
    from sigforge.layer7_evolution.alpha.regime_label import RegimeLabelStore
    from sigforge.layer7_evolution.alpha.spec import SourceSpec
    from sigforge.layer7_evolution.alpha.validation_runner import (
        can_auto_validate,
        run_validation,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.signal_store import SignalStore

    db_path, _ = _paths(args.data_dir)
    factor_db, signal_db = _validate_store_paths(
        args.data_dir, args.factor_db, args.signal_db
    )
    eval_db = db_path.parent / "sigforge_evaluation.db"

    tmp = None
    ledger = None
    try:
        if args.dry_run:
            tmp = tempfile.TemporaryDirectory(prefix="sf_validate_dryrun_")
            tmp_dir = Path(tmp.name)
            for src, name in (
                (db_path, "alpha_lifecycle.db"),
                (eval_db, "sigforge_evaluation.db"),
                (factor_db, "factor_panel.db"),
                (signal_db, "sigforge_signals.db"),
            ):
                if src.exists():
                    shutil.copy2(src, tmp_dir / name)
            db_path = tmp_dir / "alpha_lifecycle.db"
            eval_db = tmp_dir / "sigforge_evaluation.db"
            factor_db = tmp_dir / "factor_panel.db"
            signal_db = tmp_dir / "sigforge_signals.db"

        registry, ledger = _load_registry(db_path)
        try:
            hypothesis = registry.get(args.hypothesis)
            if hypothesis is None:
                print(f"error: hypothesis {args.hypothesis} not registered")
                return 1
            ok, skip_reason = can_auto_validate(
                effective_regime=hypothesis.effective_regime,
                current_status=hypothesis.status,
            )
            if not ok:
                print(f"validate {args.hypothesis}: skipped ({skip_reason})")
                return 0
            try:
                if args.source:
                    spec = _parse_validate_source(args.source)
                else:
                    spec = SourceSpec.for_factor(hypothesis.source)
            except ValueError as exc:
                print(f"error: {exc}")
                return 1
            if spec.signal_spec is not None and not args.symbol:
                print("error: --symbol is required for signal source specs")
                return 1

            try:
                evaluation = EvaluationLedger(eval_db)
            except Exception as exc:
                print(f"error: cannot open evaluation ledger: {exc}")
                return 1
            if spec.factor_id is not None:
                factor_store = FactorPanelStore(factor_db)
                signal_store = None
            else:
                factor_store = None
                signal_store = SignalStore(signal_db)
            label_provider = None
            label_db = getattr(args, "regime_label_db", None)
            if label_db:
                label_store = RegimeLabelStore(label_db)
                try:
                    label_provider = label_store.label_provider(args.symbol or "BTC/USDT")
                finally:
                    label_store.close()
            run = run_validation(
                registry,
                evaluation,
                hypothesis_id=args.hypothesis,
                source_spec=spec,
                factor_store=factor_store,
                signal_store=signal_store,
                symbol=args.symbol or "",
                label_provider=label_provider,
                since_iso=getattr(args, "since", None) or None,
            )
        except Exception as exc:
            print(f"error: validation failed: {exc}")
            return 1
        finally:
            if ledger is not None:
                ledger.close()

        if args.json:
            print(json.dumps(run.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(
                f"validate {args.hypothesis}: gate={run.gate_status} "
                f"judgment={run.judgment} ic_mean={run.ic_mean} "
                f"normalized_ic_mean={run.normalized_ic_mean} sample_n={run.sample_n} "
                f"status_after={run.status_after} reason={run.reason_primary} "
                f"wr_source={run.window_returns_source}"
            )
            if run.skipped_reason:
                print(f"  skipped: {run.skipped_reason}")
        return 0
    finally:
        if tmp is not None:
            try:
                tmp.cleanup()
            except OSError:
                # Windows may briefly hold the temp sqlite file; harmless.
                pass


def cmd_alpha_campaign_status(args: argparse.Namespace) -> int:
    """H07-style OOS accumulation readiness (read-only, zero writes).

    Reads the factor panel read-only (URI mode=ro + query_only) and computes
    post-cutoff timestamps / C1-C3 remaining for an arbitrary hypothesis
    cutoff. Never creates or modifies files; the registry contract is only
    read when data/alpha_lifecycle.db already exists.
    """
    from sigforge.layer7_evolution.alpha.campaign_readiness import (
        campaign_readiness,
        load_distinct_panel_ts,
    )

    data_dir = Path(args.data_dir or _DEFAULT_DATA_DIR)
    panel_db = (
        Path(args.panel_db)
        if args.panel_db
        else data_dir / "factor_panel_phase13.db"
    )
    ts = load_distinct_panel_ts(panel_db, exchange=args.exchange)
    report = campaign_readiness(
        ts,
        args.cutoff,
        window_days=int(args.window_days),
        independent_windows=int(args.independent_windows),
    )
    payload: dict = {
        "hypothesis_id": args.hypothesis,
        "panel_db": str(panel_db),
        "exchange": args.exchange,
        **report,
    }
    lifecycle_db = data_dir / _LEDGER_DB_NAME
    if lifecycle_db.is_file():
        try:
            registry, ledger = _load_registry(lifecycle_db)
            try:
                hypothesis = registry.get(args.hypothesis)
                payload["hypothesis"] = (
                    {
                        "status": hypothesis.status,
                        "source": hypothesis.source,
                        "source_type": hypothesis.source_type,
                        "symbol": hypothesis.symbol,
                        "expected_direction": hypothesis.expected_direction,
                        "effective_regime": hypothesis.effective_regime,
                        "falsifiable_ic_range": list(hypothesis.falsifiable_ic_range),
                        "invalidation_condition": hypothesis.invalidation_condition,
                    }
                    if hypothesis is not None
                    else None
                )
            finally:
                ledger.close()
        except Exception:  # noqa: BLE001 - readiness must never fail on registry
            payload["hypothesis"] = None
    else:
        payload["hypothesis"] = None

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"campaign-status {args.hypothesis}: {report['readiness']} "
            f"(post_cutoff={report['post_approval_ts_count']}/"
            f"{report['required_total_post_approval_ts']})"
        )
    return 0


def cmd_alpha_regime_label(args: argparse.Namespace) -> int:
    """Annotate PIT regime labels via daily OHLCV + fg history (ADR-0510 AD-1/AD-5).

    Incremental and idempotent: existing labels for pit_v1 are skipped; only
    ts with a successful PIT window are written (no fallback / no unknown
    entries / no future backfill - D7). Failed ts are reported; the CLI
    returns non-zero when any annotation failed (HR-2: validation never
    depends on this succeeding).
    """
    import asyncio
    from datetime import date, datetime, timedelta, timezone

    from sigforge.layer1_data.models import DataKind, DataQuery, OHLCVBar
    from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource
    from sigforge.layer1_data.sources.social import FearGreedSource
    from sigforge.layer7_evolution.alpha.regime_label import (
        RegimeLabelStore,
        annotate_regime_labels,
    )

    symbol = args.symbol or "BTC/USDT"
    since = args.since
    until = args.until
    lookback_days = getattr(args, "lookback_days", 70) or 70
    label_db = Path(getattr(args, "label_db", None) or (
        Path(args.data_dir or _DEFAULT_DATA_DIR) / "regime_labels.db"
    ))

    start = date.fromisoformat(since) if since else date.today() - timedelta(days=365)
    end = date.fromisoformat(until) if until else date.today()
    if start > end:
        print("error: --since must be <= --until")
        return 1
    ts_list: list[str] = []
    day = start
    while day <= end:
        ts_list.append(day.isoformat())
        day += timedelta(days=1)

    ohlcv = CcxtOHLCVSource()
    fg = FearGreedSource()

    async def _fetch_all_bars() -> list[OHLCVBar]:
        end_ms = int(datetime(end.year, end.month, end.day, tzinfo=timezone.utc).timestamp() * 1000)
        since_ms = end_ms - (lookback_days + len(ts_list)) * 86400 * 1000
        query = DataQuery(
            symbol=symbol, kind=DataKind.OHLCV, timeframe="1d",
            limit=lookback_days + len(ts_list) + 5, since=since_ms,
        )
        raw = await ohlcv.fetch(query)
        return [
            OHLCVBar(
                timestamp=r["timestamp"], open=r["open"], high=r["high"],
                low=r["low"], close=r["close"], volume=r["volume"],
            )
            for r in raw
        ]

    async def _fetch_fg_history() -> list[tuple[str, int]]:
        return await fg.fetch_history(365)

    try:
        all_bars = asyncio.run(_fetch_all_bars())
        fg_history = asyncio.run(_fetch_fg_history())
    except Exception:
        # Offline / data-source failure (L6): no bars -> every ts fails
        # annotation (reported, non-zero exit); validation never depends on
        # this succeeding (HR-2). No fallback rows are written (D7).
        all_bars = []
        fg_history = []

    def ohlcv_provider(day_str: str, lb: int) -> list[OHLCVBar]:
        day_ms = int(datetime.fromisoformat(day_str).replace(tzinfo=timezone.utc).timestamp() * 1000)
        window = [b for b in all_bars if b.timestamp <= day_ms]  # data[:ts] (HR-1)
        return window[-lb:]

    def fg_provider(day_str: str):
        # fg(ts) = newest historical entry with date <= ts (ADR-0510 AD-3)
        for fg_date, value in fg_history:
            if fg_date <= day_str:
                return value
        return None

    store = RegimeLabelStore(label_db)
    try:
        result = annotate_regime_labels(
            store, symbol,
            ts_list=ts_list,
            ohlcv_provider=ohlcv_provider,
            fg_provider=fg_provider,
            lookback_days=lookback_days,
        )
    finally:
        store.close()

    if getattr(args, "json", False):
        print(json.dumps({"symbol": symbol, **result}, ensure_ascii=False, indent=2))
    else:
        print(
            f"regime label {symbol}: labelled={result['labelled']} "
            f"skipped_existing={result['skipped_existing']} failed={result['failed']}"
        )
    return 1 if result["failed"] else 0


def cmd_alpha_draft(args: argparse.Namespace) -> int:
    db_path, store_path = _paths(args.data_dir)
    draft = replace(_draft_from_args(args), draft_id=_new_draft_id())
    contract = validate_draft_contract(draft)
    registry, ledger = _load_registry(db_path)
    try:
        memories = build_memory_view(registry)
    finally:
        ledger.close()
    memory_check = check_draft_against_memory(draft, memories)
    store = DraftStore(store_path)
    store.save(draft)

    payload = {
        "draft_id": draft.draft_id,
        "contract": contract.to_dict(),
        "memory": memory_check.to_dict(),
        "saved_to": str(store.path),
    }
    if args.json:
        print(json.dumps({**payload, "draft": draft.to_dict()}, ensure_ascii=False, indent=2))
        return 0
    print(f"draft {draft.draft_id} saved to {store.path}")
    print(f"  source={draft.source} direction={draft.expected_direction or '-'} "
          f"regime={draft.effective_regime or '-'}")
    print(f"  ic_range={draft.falsifiable_ic_range or '-'}")
    print(f"  contract={'ok' if contract.ok else 'incomplete: ' + ', '.join(contract.failed)}")
    if memory_check.collides:
        print(f"  memory=COLLISION with {', '.join(memory_check.killed_hypothesis_ids)} "
              f"-> {'allowed (' + (memory_check.reason_primary or '') + ')' if memory_check.allowed else 'BLOCKED: requires --extends or --override'}")
    return 0


def cmd_alpha_list(args: argparse.Namespace) -> int:
    _, store_path = _paths(args.data_dir)
    store = DraftStore(store_path)
    drafts = store.all()
    batch = getattr(args, "batch", None)
    if batch:
        drafts = [d for d in drafts if d.batch_id == batch]
    if args.json:
        print(json.dumps({"count": len(drafts), "drafts": [d.to_dict() for d in drafts]},
                         ensure_ascii=False, indent=2))
        return 0
    if not drafts:
        print("(no drafts)")
        return 0
    group = getattr(args, "group", None)
    if group:
        grouped: dict[str, list[DraftHypothesis]] = {}
        for d in drafts:
            key = {
                "source": d.source,
                "lineage": d.lineage.basis.value if d.lineage else "no-lineage",
                "state": d.review_state.value,
            }[group]
            grouped.setdefault(key, []).append(d)
        for key in sorted(grouped):
            print(f"[{key}]")
            for d in grouped[key]:
                print(_draft_line(d))
        return 0
    for d in drafts:
        print(_draft_line(d))
    return 0


def _approve_batch(args: argparse.Namespace, store: DraftStore, db_path: Path) -> int:
    """Batch approval (I11): every queue item (PENDING + all-pass) in the batch.

    Each approval writes a Lifecycle Ledger creation event with
    author_of_record = the approving human; approved drafts are removed
    (the Ledger owns the truth, A2 behavior).
    """
    from sigforge.layer7_evolution.alpha.batch import queue_by_batch

    candidates = queue_by_batch(store.all()).get(args.batch, [])
    registry, ledger = _load_registry(db_path)
    decisions: list[dict] = []
    try:
        memories = build_memory_view(registry)
        for draft in candidates:
            decision = approve_draft(
                draft,
                registry,
                memories=memories,
                author_of_record=args.author or "",
            )
            if decision.action == "approved":
                store.remove(draft.draft_id)
            decisions.append(decision.to_dict())
    finally:
        ledger.close()
    approved = sum(1 for d in decisions if d["action"] == "approved")
    blocked = sum(1 for d in decisions if d["action"] == "blocked")
    if args.json:
        print(json.dumps(
            {"batch": args.batch, "approved": approved, "blocked": blocked,
             "decisions": decisions},
            ensure_ascii=False, indent=2,
        ))
        return 0 if blocked == 0 else 1
    print(f"batch {args.batch}: approved={approved} blocked={blocked}")
    for d in decisions:
        print(f"  {d['draft_id']}: {d['action']} {d.get('hypothesis_id') or ''} {d['reason']}")
    return 0 if blocked == 0 else 1


def cmd_alpha_approve(args: argparse.Namespace) -> int:
    db_path, store_path = _paths(args.data_dir)
    store = DraftStore(store_path)
    if getattr(args, "batch", None):
        return _approve_batch(args, store, db_path)
    if not args.draft_id:
        print("error: either draft_id or --batch is required")
        return 1
    draft = store.load(args.draft_id)
    if draft is None:
        print(f"draft not found: {args.draft_id}")
        return 1
    registry, ledger = _load_registry(db_path)
    try:
        memories = build_memory_view(registry)
        decision = approve_draft(
            draft,
            registry,
            memories=memories,
            author_of_record=args.author or "",
        )
    finally:
        ledger.close()
    if decision.action == "approved":
        store.remove(draft.draft_id)
    if args.json:
        print(json.dumps(decision.to_dict(), ensure_ascii=False, indent=2))
        return 0 if decision.action == "approved" else 1
    if decision.action == "approved":
        print(f"approved {draft.draft_id} -> {decision.hypothesis_id} (author of record in Ledger)")
        return 0
    print(f"NOT approved: {decision.reason}" +
          (f" (failed: {', '.join(decision.failed)})" if decision.failed else ""))
    return 1


def _reject_batch(args: argparse.Namespace, store: DraftStore) -> int:
    """Batch rejection (I11): every PENDING item in the batch -> REJECTED.

    --veto is the whole-batch veto path: the reason defaults to a veto record
    naming the author; terminal states keep the reason for the audit trail.
    """
    drafts = [d for d in store.all() if d.batch_id == args.batch]
    pending = [d for d in drafts if d.review_state is ReviewState.PENDING]
    if args.veto:
        reason = args.reason or f"vetoed by {args.author or 'human'}"
    else:
        reason = args.reason or "rejected by batch review"
    for draft in pending:
        decision = reject_draft(draft, reason=reason)
        store.save(mark_reviewed(draft, state=ReviewState.REJECTED, reason=decision.reason))
    if args.json:
        print(json.dumps(
            {"batch": args.batch, "rejected": len(pending),
             "reason": reason, "veto": bool(args.veto)},
            ensure_ascii=False, indent=2,
        ))
        return 0
    print(f"batch {args.batch}: rejected={len(pending)} reason={reason}")
    return 0


def cmd_alpha_reject(args: argparse.Namespace) -> int:
    _, store_path = _paths(args.data_dir)
    store = DraftStore(store_path)
    if getattr(args, "batch", None):
        return _reject_batch(args, store)
    if not args.draft_id:
        print("error: either draft_id or --batch is required")
        return 1
    draft = store.load(args.draft_id)
    if draft is None:
        print(f"draft not found: {args.draft_id}")
        return 1
    decision = reject_draft(draft, reason=args.reason or "")
    # ADR-0501 AD-9: REJECTED keeps a terminal state + reason for the audit
    # trail. (A2 M4 removed rejected drafts; this is an operational change.)
    store.save(mark_reviewed(draft, state=ReviewState.REJECTED, reason=decision.reason))
    if args.json:
        print(json.dumps(decision.to_dict(), ensure_ascii=False, indent=2))
        return 0
    print(f"rejected {draft.draft_id}: {decision.reason}")
    return 0


def cmd_alpha_agent_draft(args: argparse.Namespace) -> int:
    """B1 batch generation (I11): directive -> generate -> G1-G5 -> queue.

    Builds a ResearchDirective from CLI flags, runs the generator (rule or
    LLM), applies machine gates + batch dedup, and persists the survivors
    (PENDING, all-pass) and eliminated items (ELIMINATED, reason_code) to the
    draft store. Machines never write to the Lifecycle Ledger.
    """
    from sigforge.layer7_evolution.alpha.batch import DraftBatch, process_batch
    from sigforge.layer7_evolution.alpha.research_agent import generate_drafts
    from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective

    db_path, store_path = _paths(args.data_dir)
    directive = ResearchDirective(
        symbols=_parse_csv(args.symbols),
        sources=_parse_csv(args.sources),
        contexts=_parse_csv(args.contexts),
        budget=args.budget,
        allowed_lineage=_parse_lineage(args.allowed_lineage),
        reference_cycle=args.reference_cycle,
    )
    registry, ledger = _load_registry(db_path)
    try:
        memories = build_memory_view(registry)
    finally:
        ledger.close()
    drafts = asyncio.run(generate_drafts(
        directive,
        memories=memories,
        seed=args.seed,
        use_llm=not args.no_llm,
    ))
    batch_id = _new_batch_id()
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    result = process_batch(
        drafts, directive=directive, memories=memories,
        batch_id=batch_id, generated_at=generated_at,
    )
    store = DraftStore(store_path)
    for draft in (*result.survivors, *result.eliminated):
        store.save(draft)
    batch = DraftBatch(
        batch_id=batch_id,
        directive_hash=directive.directive_hash(),
        generated_at=generated_at,
        items=tuple(d.draft_id for d in (*result.survivors, *result.eliminated)),
    )
    payload = {
        "batch": batch.to_dict(),
        "survivors": [d.to_dict() for d in result.survivors],
        "eliminated": [d.to_dict() for d in result.eliminated],
        "queue": [d.draft_id for d in result.survivors],
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    print(f"batch {batch.batch_id} (directive {batch.directive_hash[:8]}): "
          f"{len(result.survivors)} queued, {len(result.eliminated)} eliminated")
    for draft in result.eliminated:
        print(f"  eliminated {draft.draft_id}: {draft.review_reason or 'machine gate failed'}")
    for draft in result.survivors:
        print(f"  queued    {_draft_line(draft)}")
    return 0


def cmd_alpha_cycle_check(args: argparse.Namespace) -> int:
    """Run A2 exit-gate assertions (A-D) for the cycle (sf alpha cycle check)."""
    from sigforge.layer7_evolution.alpha.cycle import run_cycle_validation
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    db_path, _ = _paths(args.data_dir)
    eval_path = Path(args.eval_db) if args.eval_db else db_path.parent / "sigforge_evaluation.db"
    registry, ledger = _load_registry(db_path)
    evaluation = EvaluationLedger(eval_path)
    try:
        report = run_cycle_validation(
            registry,
            evaluation_ledger=evaluation,
            cycle_start=args.cycle_start,
        )
    finally:
        ledger.close()
    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        return 0 if report.passed else 1
    status = "PASS" if report.passed else "FAIL"
    print(f"cycle validation: {status}  (cycle_start={report.cycle_start or '-'})")
    print(f"  cycle1 passed={report.cycle1.get('passed')} killed={report.cycle1.get('killed')} "
          f"backlog={report.cycle1.get('backlog')}")
    print(f"  cycle2 passed={report.cycle2.get('passed')} killed={report.cycle2.get('killed')} "
          f"backlog={report.cycle2.get('backlog')}")
    print(f"  death_reasons={report.cycle1.get('death_reasons')}")
    for check in report.checks:
        mark = "OK" if check.ok else "FAIL"
        suffix = f" violations={list(check.violations)}" if check.violations else ""
        print(f"  {check.name}: {mark}{suffix}")
    return 0 if report.passed else 1


def cmd_alpha_cycle_advance(args: argparse.Namespace) -> int:
    """B4: strict-order cycle advance (sf alpha cycle advance, ADR-0504 BC-2).

    Exit codes: 0 ADVANCED; 1 BLOCKED or REJECTED (or hard failure).
    --dry-run computes the full decision with zero writes: the CycleLedger is
    lazy (no alpha_cycle.db file) and the EvaluationLedger is only opened when
    the file already exists (advance's write path is cycle_ledger.append only).
    """
    from sigforge.layer7_evolution.alpha.cycle import advance_cycle
    from sigforge.layer7_evolution.alpha.cycle_ledger import (
        CYCLE_STATUS_ADVANCED,
        CycleLedger,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    db_path, _ = _paths(args.data_dir)
    eval_path = Path(args.eval_db) if args.eval_db else db_path.parent / "sigforge_evaluation.db"
    registry, ledger = _load_registry(db_path)
    cycle_db = CycleLedger(db_path.parent / "alpha_cycle.db")
    evaluation = EvaluationLedger(eval_path) if eval_path.exists() else None
    try:
            outcome = advance_cycle(
                registry,
                cycle_ledger=cycle_db,
                evaluation=evaluation,
                lifecycle_ledger=ledger,
                cycle_id=args.cycle,
                dry_run=args.dry_run,
                boundary_override=getattr(args, "boundary", None) or None,
            )
    finally:
        ledger.close()
        cycle_db.close()

    if args.json:
        print(json.dumps(outcome.to_dict(), ensure_ascii=False, indent=2))
        return 0 if outcome.status == CYCLE_STATUS_ADVANCED else 1

    if outcome.status == "REJECTED":
        print(f"cycle advance: REJECTED  (cycle={outcome.cycle_id})")
        print(f"  reason: {outcome.reason}")
        return 1
    print(f"cycle advance: {outcome.status}  (cycle={outcome.cycle_id})")
    print(f"  cycle_start: {outcome.cycle_start or '-'}")
    print(f"  boundary: {outcome.boundary or '-'}")
    print(f"  cursor: {outcome.cursor_before or '-'} -> {outcome.cursor_after or '-'}")
    if args.dry_run:
        print("  dry-run: no writes (appended=False)")
    if outcome.report is not None:
        for check in outcome.report.checks:
            if check.ok:
                print(f"  {check.name}: OK")
            elif check.name == "a_collision_justification":
                print(f"  {check.name}: FAIL violations={list(check.violations)}")
            else:
                print(f"  {check.name}: WARN violations={list(check.violations)}")
    return 0 if outcome.status == CYCLE_STATUS_ADVANCED else 1


def cmd_alpha_graph_deaths(args: argparse.Namespace) -> int:
    """B2 I8: killed hypotheses grouped by source / regime / reason (read-only)."""
    from sigforge.layer7_evolution.alpha.knowledge_graph import build_graph, deaths

    db_path, _ = _paths(args.data_dir)
    registry, ledger = _load_registry(db_path)
    try:
        graph = build_graph(registry, lifecycle_ledger=ledger)
        result = deaths(graph, group_by=args.group_by)
    finally:
        ledger.close()
    payload = {group: [c.to_dict() for c in causes] for group, causes in result.items()}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    if not payload:
        print("no death causes recorded")
        return 0
    for group, causes in sorted(payload.items()):
        print(f"{group}:")
        for c in causes:
            print(f"  {c['hypothesis_id']}  reason={c['reason_primary']}  killed_at={c['killed_at']}")
    return 0


def cmd_alpha_graph_trace(args: argparse.Namespace) -> int:
    """B2 I8: upstream / downstream lineage chain for one hypothesis."""
    from sigforge.layer7_evolution.alpha.knowledge_graph import build_graph, lineage_trace

    db_path, _ = _paths(args.data_dir)
    registry, ledger = _load_registry(db_path)
    try:
        graph = build_graph(registry, lifecycle_ledger=ledger)
        trace = lineage_trace(graph, args.hypothesis_id)
    except KeyError:
        print(f"unknown hypothesis_id: {args.hypothesis_id}")
        return 1
    finally:
        ledger.close()
    if args.json:
        print(json.dumps(trace, ensure_ascii=False, indent=2))
        return 0
    prov = trace["lineage_provenance"]
    if prov == "unknown":
        prov_label = "unknown (no lineage evidence)"
    else:
        prov_label = prov
    print(f"trace {trace['hypothesis_id']} (provenance={prov_label})")
    if trace["upstream"]:
        print("  upstream:")
        for hop in trace["upstream"]:
            print(f"    hop{hop['hop']} {hop['hypothesis_id']} [{hop['edge_type']}]")
    else:
        print("  upstream: -")
    if trace["downstream"]:
        print("  downstream:")
        for hop in trace["downstream"]:
            print(f"    hop{hop['hop']} {hop['hypothesis_id']} [{hop['edge_type']}]")
    else:
        print("  downstream: -")
    if trace["cycle_detected"]:
        print("  warning: lineage cycle detected (report only, trace terminated)")
    return 0


def cmd_alpha_graph_exhausted(args: argparse.Namespace) -> int:
    """B2 I8: derived source exhaustion (BD-7), query-only, never persisted."""
    from sigforge.layer7_evolution.alpha.knowledge_graph import build_graph, sources_exhausted

    db_path, _ = _paths(args.data_dir)
    registry, ledger = _load_registry(db_path)
    try:
        graph = build_graph(registry, lifecycle_ledger=ledger)
        result = sources_exhausted(graph, min_deaths=args.min_deaths)
    finally:
        ledger.close()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    for row in result:
        mark = "EXHAUSTED" if row["exhausted"] else "-"
        print(f"{row['source']:<24} killed={row['killed_count']:<2} "
              f"survivors={row['survivor_count']:<2} {mark}")
    return 0


def cmd_alpha_graph_neighbors(args: argparse.Namespace) -> int:
    """B2 I8: advisory semantic neighbors for a claim (Jaccard v0.1)."""
    from sigforge.layer7_evolution.alpha.knowledge_graph import build_graph, semantic_neighbors

    claim: dict = {}
    if args.source:
        claim["source"] = args.source
    if args.expected_direction:
        claim["expected_direction"] = args.expected_direction
    if args.context:
        claim["context"] = args.context
    if args.name:
        claim["name"] = args.name
    if args.description:
        claim["description"] = args.description
    if not claim:
        print("provide at least one claim field (--source / --direction / --context / --name / --description)")
        return 1

    db_path, _ = _paths(args.data_dir)
    registry, ledger = _load_registry(db_path)
    try:
        graph = build_graph(registry, lifecycle_ledger=ledger)
        result = semantic_neighbors(graph, claim, top_k=args.top_k)
    finally:
        ledger.close()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    print(f"matcher {result['matcher_version']} (advisory only):")
    if not result["neighbors"]:
        print("  no neighbors")
    for neighbor in result["neighbors"]:
        print(f"  {neighbor['hypothesis_id']}  score={neighbor['score']}")
    return 0


def cmd_alpha_graph_collisions(args: argparse.Namespace) -> int:
    """B2 I8: (source, regime) collision view feeding M5 exit assertions."""
    from sigforge.layer7_evolution.alpha.knowledge_graph import build_graph, collision_view

    db_path, _ = _paths(args.data_dir)
    registry, ledger = _load_registry(db_path)
    try:
        graph = build_graph(registry, lifecycle_ledger=ledger)
        result = collision_view(graph, cycle_start=args.cycle_start)
    finally:
        ledger.close()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 1
    status = "PASS" if result["ok"] else "FAIL"
    print(f"collision view: {status}  collisions={len(result['collisions'])} "
          f"violations={result['violations']}")
    return 0 if result["ok"] else 1


def cmd_alpha_experiment(args: argparse.Namespace) -> int:
    """B3 experiment run (I7): directive + config -> gates -> queue -> digest.

    W2 (ADR-0501): the CLI never approves — the loop stops at the queue;
    approval stays with `sf alpha approve` (human channel). --dry-run is a
    read-only scheduling simulation (BE-6): zero writes — no EvaluationLedger
    is opened, no DraftStore save, no Ledger transitions.
    """
    from sigforge.layer2_factor.store import FactorPanelStore
    from sigforge.layer7_evolution.alpha.regime_label import RegimeLabelStore
    from sigforge.persistence.signal_store import SignalStore
    from sigforge.layer7_evolution.alpha.draft import DraftStore
    from sigforge.layer7_evolution.alpha.experiment import (
        ExperimentConfig,
        run_experiment,
        simulate_experiment,
        validate_cycle_id,
    )
    from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective
    from sigforge.layer7_evolution.alpha.validation_runner import make_validate_hook
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    cycle_id = args.cycle
    try:
        validate_cycle_id(cycle_id)  # format always enforced before any work
    except ValueError as exc:
        print(f"error: {exc}")
        return 1
    db_path, store_path = _paths(args.data_dir)
    config = ExperimentConfig(
        min_interval_seconds=args.min_interval or 0.0,
        max_rounds=args.max_rounds,
    )
    directive = ResearchDirective(
        symbols=_parse_csv(args.symbols),
        sources=_parse_csv(args.sources),
        contexts=_parse_csv(args.contexts),
        budget=args.budget,
        allowed_lineage=_parse_lineage(args.allowed_lineage),
        reference_cycle=cycle_id,
    )
    registry, ledger = _load_registry(db_path)
    try:
        store = DraftStore(store_path)
        if args.dry_run:
            result = simulate_experiment(
                directive=directive,
                registry=registry,
                config=config,
                cycle_id=cycle_id,
                seed=args.seed,
                evaluation=None,
                cycle_floor=args.cycle_floor,
            )
        else:
            evaluation = EvaluationLedger(db_path.parent / "sigforge_evaluation.db")
            factor_db, signal_db = _validate_store_paths(
                args.data_dir, getattr(args, "factor_db", None),
                getattr(args, "signal_db", None),
            )
            signal_store = SignalStore(signal_db) if signal_db else None
            label_provider = None
            label_db = getattr(args, "regime_label_db", None)
            if label_db:
                label_store = RegimeLabelStore(label_db)
                try:
                    label_provider = label_store.label_provider(
                        getattr(args, "symbol", None) or "BTC/USDT"
                    )
                finally:
                    label_store.close()
            hook = make_validate_hook(
                registry, evaluation, FactorPanelStore(factor_db),
                signal_store=signal_store,
                default_symbol=getattr(args, "symbol", None) or "BTC/USDT",
                label_provider=label_provider,
            )
            result = run_experiment(
                directive=directive,
                registry=registry,
                evaluation=evaluation,
                config=config,
                store=store,
                cycle_id=cycle_id,
                seed=args.seed,
                cycle_floor=args.cycle_floor,
                validate_hook=hook,
            )
        if args.json:
            print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
            return 0 if result.schedule["passed"] else 1
        print(
            f"experiment {cycle_id}: schedule="
            + ("PASS" if result.schedule["passed"] else "REJECT")
            + (f" ({result.schedule['reason']})" if result.schedule.get("reason") else "")
        )
        for warning in result.warnings:
            print(f"  warning: {warning}")
        for r in result.rounds:
            print(
                f"  round {r.round_index} [{r.batch_id}]: generated={r.generated} "
                f"filtered={r.filtered} skipped={r.skipped} queued={r.queued}"
            )
            if r.queue_ids:
                print(f"    queue: {', '.join(r.queue_ids)}")
            print(
                f"    digest: passed={len(r.digest['passed'])} "
                f"killed={len(r.digest['killed'])} backlog={len(r.digest['backlog'])}"
            )
            print(
                f"    snapshot: total={r.snapshot_total} auto_validated={r.auto_validated} "
                f"deferred={r.deferred} unsupported={r.unsupported} "
                f"guardrail_skipped={r.guardrail_skipped}"
            )
            for cand in r.per_candidate:
                gs = cand.get("gate_status")
                sr = cand.get("skipped_reason") or ""
                line = f"    validate {cand.get('hypothesis_id')}: gate={gs}"
                if sr:
                    line += f" skipped={sr}"
                print(line)
            for hid, err in r.hook_errors:
                print(f"    hook_error {hid}: {err}")
        return 0 if result.schedule["passed"] else 1
    finally:
        ledger.close()


def cmd_alpha_outcome_reward(args: argparse.Namespace) -> int:
    """B5 reward layer: compute + persist calibrated reward only; policy untouched (G-4)."""
    from sigforge.layer7_evolution.bandit.reward import EvaluationLedgerRewardHook
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    ledger = EvaluationLedger(_eval_db_path(args))
    hook = EvaluationLedgerRewardHook(ledger)
    try:
        reward = hook.peek_reward(args.trace) if args.dry_run else hook.reward_from_outcome(args.trace)
    except ValueError as exc:
        print(f"error: {exc}")
        return 1
    if reward is None:
        print(f"error: no parsable paper_alpha outcome for trace {args.trace!r}")
        return 1
    result = {
        "trace_id": args.trace,
        "reward": reward,
        "dry_run": args.dry_run,
        "wrote_reward": not args.dry_run,
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        suffix = " (dry-run, no write)" if args.dry_run else ""
        print(f"reward {args.trace}: {reward:.6f}{suffix}")
    return 0


def cmd_alpha_outcome_settle(args: argparse.Namespace) -> int:
    """B5 settle layer: full outcome reinjection (reward + policy update) (G-4)."""
    from sigforge.layer7_evolution.bandit.outcome_query import OutcomeQuery
    from sigforge.layer7_evolution.bandit.outcome_replay import rebuild_policy_from_ledger
    from sigforge.layer7_evolution.bandit.recorder import BanditRecorder
    from sigforge.layer7_evolution.bandit.reward import (
        EvaluationLedgerRewardHook,
        RewardConfig,
    )
    from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    ledger = EvaluationLedger(_eval_db_path(args))
    hook = EvaluationLedgerRewardHook(ledger)
    query = OutcomeQuery(ledger)
    prior = query.by_trace(args.trace) or {}

    arm = args.arm or prior.get("arm")
    if not arm:
        print(f"error: no attributed arm for trace {args.trace!r}; pass --arm")
        return 1
    hypothesis_id = args.hypothesis_id or prior.get("hypothesis_id") or ""
    try:
        context = _context_vector(args.context_json)
    except ValueError as exc:
        print(f"error: {exc}")
        return 1
    symbol = args.symbol or ""
    if not symbol:
        for rec in ledger.by_kind("paper_alpha"):
            if rec["trace_id"] == args.trace and rec["symbol"]:
                symbol = str(rec["symbol"])
                break

    template = _outcome_policy_template()
    try:
        if args.dry_run:
            if prior.get("voided"):
                print(f"error: trace {args.trace!r} is voided; settlement rejected")
                return 1
            if prior.get("applied_count", 0) > 0:
                print(f"error: trace {args.trace!r} already has an applied settlement; re-settle rejected")
                return 1
            reward = hook.peek_reward(args.trace)
            if reward is None:
                print(f"error: no parsable paper_alpha outcome for trace {args.trace!r}")
                return 1
            scratch = template.from_state(rebuild_policy_from_ledger(ledger, policy=template))
            scratch.update(arm, context, reward)
            result = {
                "trace_id": args.trace,
                "hypothesis_id": hypothesis_id,
                "arm": arm,
                "reward": reward,
                "dry_run": True,
                "would_apply": True,
                "policy_state": scratch.to_state(),
            }
        else:
            policy = template.from_state(rebuild_policy_from_ledger(ledger, policy=template))
            recorder = BanditRecorder(
                ledger=ledger,
                policy=policy,
                scorecard=StrategyScorecard(),
                reward_config=RewardConfig(),
            )
            out = recorder.settle_from_outcome(
                trace_id=args.trace,
                context=context,
                symbol=symbol,
                attributed_arm=arm,
                hypothesis_id=hypothesis_id,
                reward_hook=hook,
            )
            result = {
                "trace_id": args.trace,
                "hypothesis_id": hypothesis_id,
                "arm": out.get("arm"),
                "reward": out.get("reward"),
                "applied": out.get("applied", False),
                "skip_reason": out.get("skip_reason"),
                "dry_run": False,
            }
    except (ValueError, KeyError) as exc:
        print(f"error: {exc}")
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(
            f"settle {args.trace}: arm={result.get('arm')} reward={result.get('reward')} "
            f"applied={result.get('applied', result.get('would_apply'))}"
        )
    return 0


def cmd_alpha_outcome_rollback(args: argparse.Namespace) -> int:
    """B5 rollback: void a trace (append-only) + rebuild policy via checkpoint replay."""
    from sigforge.layer7_evolution.bandit.outcome_replay import (
        is_voided,
        rebuild_policy_from_ledger,
        void_reward,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    ledger = EvaluationLedger(_eval_db_path(args))
    template = _outcome_policy_template()
    already = is_voided(ledger, args.trace)
    wrote = False
    if not args.dry_run:
        wrote = void_reward(ledger, trace_id=args.trace, reason=args.reason or "")
    rebuilt = rebuild_policy_from_ledger(ledger, policy=template)
    result = {
        "trace_id": args.trace,
        "dry_run": args.dry_run,
        "already_voided": already,
        "wrote_void": wrote,
        "policy_state": rebuilt,
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        status = "already voided" if already else ("dry-run, no write" if args.dry_run else "voided")
        print(f"rollback {args.trace}: {status}; policy state rebuilt")
    return 0


def cmd_alpha_outcome_query(args: argparse.Namespace) -> int:
    """B5 query: read-only aggregation by trace / hypothesis / arm."""
    from sigforge.layer7_evolution.bandit.outcome_query import OutcomeQuery
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    ledger = EvaluationLedger(_eval_db_path(args))
    query = OutcomeQuery(ledger)
    if args.by == "trace":
        result = query.by_trace(args.value)
        if result is None:
            result = {"trace_id": args.value, "records": 0}
    elif args.by == "hypothesis":
        result = query.by_hypothesis(args.value)
    elif args.by == "arm":
        result = query.by_arm(args.value)
    else:  # argparse choices guard; defensive
        print(f"error: unknown query key {args.by!r}")
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"{args.by}={args.value}: {json.dumps(result, ensure_ascii=False)}")
    return 0

def cmd_alpha_claim_assess(args: argparse.Namespace) -> int:
    """ADR-0514 claim gate: read-only Alpha Validity audit for one hypothesis.

    Zero-write to any Ledger / Registry / lifecycle. Claim submissions may be
    recorded as claim-plane artifacts with --record-submission; --dry-run
    produces a verdict with no artifact writes at all.
    """
    from sigforge.layer7_evolution.alpha.claim_evidence import ClaimSubmission
    from sigforge.layer7_evolution.alpha.claim_policy import ClaimPolicy
    from sigforge.layer7_evolution.alpha.claim_verdict import (
        evaluate_claim,
        verdict_markdown,
        write_report,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    try:
        submission = ClaimSubmission(
            hypothesis_id=args.hypothesis,
            claim_type=args.claim_type,
            data_cutoff=args.data_cutoff,
            window_end=args.window_end,
            universe_version=args.universe_version,
            fingerprint=args.fingerprint,
            panel_db=args.panel_db,
            label_version=args.label_version,
            label_coverage=args.label_coverage,
            label_source=args.label_source,
            cycle_db=args.cycle_db,
            seed=args.seed,
        )
    except ValueError as exc:
        print(f"error: {exc}")
        return 1

    eval_db = _eval_db_path(args)
    lifecycle_db, _ = _paths(args.data_dir)
    submissions_dir = args.submissions_dir or str(Path(_DEFAULT_DATA_DIR) / "claim_submissions")
    record = args.record_submission or (not args.dry_run)
    try:
        evaluation = EvaluationLedger(eval_db)
        verdict = evaluate_claim(
            submission,
            evaluation,
            policy=ClaimPolicy(),
            expected_direction=args.direction,
            falsifiable_ic_range=args.ic_range,
            effective_regime=args.regime,
            lifecycle_db=lifecycle_db,
            submissions_dir=submissions_dir,
            record=record,
        )
    except Exception as exc:
        print(f"error: claim evaluation failed: {exc}")
        return 1

    report_paths = None
    if args.out_dir and not args.dry_run:
        try:
            report_paths = write_report(verdict, args.out_dir)
        except OSError as exc:
            print(f"error: cannot write report: {exc}")
            return 1
    if args.json:
        print(json.dumps(verdict.to_dict(), ensure_ascii=False, indent=2))
    elif args.md:
        print(verdict_markdown(verdict))
    else:
        print(
            f"claim {verdict.hypothesis_id}: status={verdict.status} "
            f"reason={verdict.reason} evidence={verdict.evidence_count} "
            f"complete_windows={verdict.complete_windows}"
        )
        if verdict.detail:
            print(f"  detail: {verdict.detail}")
        if report_paths:
            print(f"  report: {report_paths[0]}")
    return 0


def register_parsers(sub: argparse._SubParsersAction) -> None:
    alpha = sub.add_parser("alpha", help="A2 Alpha research: draft pipeline / memory")
    alpha_sub = alpha.add_subparsers(dest="alpha_command", required=True)

    draft = alpha_sub.add_parser("draft", help="Create a structured hypothesis draft")
    draft.add_argument("symbol", nargs="?", default="BTC/USDT")
    draft.add_argument("--source", default="", help="V1 source (factor_id or signal spec)")
    draft.add_argument("--direction", choices=["long", "short", "neutral", "both"], default="")
    draft.add_argument("--regime", choices=["trending", "ranging", "high_volatility", "all"], default="")
    draft.add_argument("--ic-range", dest="ic_range", type=_parse_ic_range, metavar="LO,HI")
    draft.add_argument("--invalidation", default="")
    draft.add_argument("--name", default="")
    draft.add_argument("--description", default="")
    draft.add_argument("--rationale", default="")
    draft.add_argument("--author", default="")
    draft.add_argument("--provenance", default="", help="comma-separated hypothesis ids referenced")
    draft.add_argument("--extends", default=None, help="killed hypothesis id this draft extends")
    draft.add_argument("--override", default=None, help="human override evidence for a killed (source,regime)")
    draft.add_argument("--from-legacy", action="store_true",
                       help="seed source/description from legacy generator (rule path)")
    draft.add_argument("--no-llm", action="store_true")
    draft.add_argument("--data-dir", dest="data_dir", default=None)
    draft.add_argument("--json", action="store_true")

    lst = alpha_sub.add_parser("list", help="List drafts (batch / grouped views)")
    lst.add_argument("--batch", "--round", dest="batch", default=None,
                     help="filter by batch id (a B1 round = one batch)")
    lst.add_argument("--group", choices=["source", "lineage", "state"], default=None,
                     help="group output by source / lineage / review state")
    lst.add_argument("--data-dir", dest="data_dir", default=None)
    lst.add_argument("--json", action="store_true")

    approve = alpha_sub.add_parser("approve", help="Approve a draft or batch (author of record -> Lifecycle Ledger)")
    approve.add_argument("draft_id", nargs="?", help="draft id (omit with --batch)")
    approve.add_argument("--batch", default=None, help="approve all queue items in the batch")
    approve.add_argument("--author", default="")
    approve.add_argument("--data-dir", dest="data_dir", default=None)
    approve.add_argument("--json", action="store_true")

    reject = alpha_sub.add_parser("reject", help="Reject a draft or batch (terminal state + reason)")
    reject.add_argument("draft_id", nargs="?", help="draft id (omit with --batch)")
    reject.add_argument("--batch", default=None, help="reject all PENDING items in the batch")
    reject.add_argument("--veto", action="store_true", help="whole-batch veto")
    reject.add_argument("--reason", default="")
    reject.add_argument("--author", default="")
    reject.add_argument("--data-dir", dest="data_dir", default=None)
    reject.add_argument("--json", action="store_true")

    validate = alpha_sub.add_parser(
        "validate", help="EP1 production wiring: validate one hypothesis (human-triggered)"
    )
    validate.add_argument("--hypothesis", required=True,
                          help="registered hypothesis id")
    validate.add_argument("--source", default="",
                          help="factor:<id> | signal:<spec> (default: factor:<hypothesis.source>)")
    validate.add_argument("--symbol", default="",
                          help="symbol for signal specs (required for signal path)")
    validate.add_argument("--data-dir", dest="data_dir", default=None)
    validate.add_argument("--factor-db", dest="factor_db", default=None,
                          help="override factor panel db path")
    validate.add_argument("--signal-db", dest="signal_db", default=None,
                          help="override signal store db path")
    validate.add_argument("--dry-run", action="store_true",
                          help="full chain on throwaway copies; zero production writes")
    validate.add_argument("--regime-label-db", dest="regime_label_db", default=None,
                          help="regime label db (PIT label slicing, ADR-0510)")
    validate.add_argument("--since", default=None,
                          help="ISO data cutoff for factor OOS filtering (only ts > cutoff; "
                               "<200 samples fails closed, zero writes)")
    validate.add_argument("--json", action="store_true")

    campaign = alpha_sub.add_parser(
        "campaign-status",
        help="H07-style OOS accumulation readiness (read-only, zero writes)",
    )
    campaign.add_argument("--hypothesis", default="H07",
                          help="hypothesis id (default H07)")
    campaign.add_argument("--cutoff", required=True,
                          help="ISO data cutoff / OOS start (registration timestamp)")
    campaign.add_argument("--panel-db", dest="panel_db", default=None,
                          help="factor panel db (default: data/factor_panel_phase13.db)")
    campaign.add_argument("--exchange", default="binance")
    campaign.add_argument("--window-days", dest="window_days", type=int, default=210)
    campaign.add_argument("--independent-windows", dest="independent_windows",
                          type=int, default=3)
    campaign.add_argument("--data-dir", dest="data_dir", default=None)
    campaign.add_argument("--json", action="store_true")


    agent = alpha_sub.add_parser("agent", help="B1 research agent: batch generation -> gates -> queue")
    agent_sub = agent.add_subparsers(dest="agent_command", required=True)
    agent_draft = agent_sub.add_parser("draft", help="Generate a draft batch from a ResearchDirective")
    agent_draft.add_argument("--symbols", default="BTC/USDT", help="comma-separated symbols")
    agent_draft.add_argument("--sources", default="",
                             help="comma-separated source whitelist (empty = bounded panel pool)")
    agent_draft.add_argument("--contexts", default="", help="comma-separated context dimensions")
    agent_draft.add_argument("--budget", type=int, default=20, help="machine draft cap per round")
    agent_draft.add_argument("--reference-cycle", dest="reference_cycle", required=True,
                             help="Memory anchor cycle id (required: collision verdicts pin memory_snapshot_ref to this cycle)")
    agent_draft.add_argument("--allowed-lineage", dest="allowed_lineage", default="",
                             help="comma-separated LineageBasis codes (empty = all six)")
    agent_draft.add_argument("--seed", type=int, default=None,
                             help="deterministic seed (same directive + seed replays)")
    agent_draft.add_argument("--no-llm", action="store_true", help="rule path only")
    agent_draft.add_argument("--data-dir", dest="data_dir", default=None)
    agent_draft.add_argument("--json", action="store_true")

    experiment = alpha_sub.add_parser("experiment", help="B3 automated experimentation: schedule + queue rounds")
    experiment_sub = experiment.add_subparsers(dest="alpha_experiment_command", required=True)
    experiment_run = experiment_sub.add_parser("run", help="Run one experiment (gates -> generate -> queue -> digest)")
    experiment_run.add_argument("--cycle", required=True,
                                help="cycle id B3C-<n> (format always enforced; BF-1 方案 A advisory on monotonicity)")
    experiment_run.add_argument("--symbols", default="BTC/USDT", help="comma-separated symbols")
    experiment_run.add_argument("--sources", default="",
                                help="comma-separated source whitelist (empty = bounded panel pool)")
    experiment_run.add_argument("--contexts", default="", help="comma-separated context dimensions")
    experiment_run.add_argument("--budget", type=int, default=20, help="machine draft cap per round")
    experiment_run.add_argument("--allowed-lineage", dest="allowed_lineage", default="",
                                help="comma-separated LineageBasis codes (empty = all six)")
    experiment_run.add_argument("--seed", type=int, default=None,
                                help="deterministic seed (same directive + seed replays)")
    experiment_run.add_argument("--max-rounds", dest="max_rounds", type=int, default=1,
                                help="manual round cap (BE-3)")
    experiment_run.add_argument("--min-interval", dest="min_interval", type=float, default=0.0,
                                help="minimum seconds between runs (BE-3; 0 = no gate)")
    experiment_run.add_argument("--cycle-floor", dest="cycle_floor", type=int, default=None,
                                help="operator reference for the advisory monotonicity warning")
    experiment_run.add_argument("--dry-run", action="store_true",
                                help="read-only scheduling simulation (BE-6; zero writes)")
    experiment_run.add_argument("--factor-db", dest="factor_db", default=None,
                                help="factor panel db path override (round-start auto-validation)")
    experiment_run.add_argument("--signal-db", dest="signal_db", default=None,
                                help="signal store db path override (signal auto-validation)")
    experiment_run.add_argument("--symbol", dest="symbol", default=None,
                                help="default symbol for signal auto-validation (default BTC/USDT)")
    experiment_run.add_argument("--regime-label-db", dest="regime_label_db", default=None,
                                help="regime label db (PIT label slicing, ADR-0510)")
    experiment_run.add_argument("--data-dir", dest="data_dir", default=None)
    experiment_run.add_argument("--json", action="store_true")

    regime = alpha_sub.add_parser("regime", help="Regime PIT labels: annotate / query (ADR-0510)")
    regime_sub = regime.add_subparsers(dest="alpha_regime_command", required=True)

    regime_label = regime_sub.add_parser("label", help="Annotate PIT regime labels (incremental idempotent)")
    regime_label.add_argument("--symbol", default="BTC/USDT")
    regime_label.add_argument("--since", default=None, help="ISO date (default: 365 days back)")
    regime_label.add_argument("--until", default=None, help="ISO date (default: today)")
    regime_label.add_argument("--lookback-days", dest="lookback_days", type=int, default=70,
                              help="OHLCV window length for MA20/MA50 (default 70)")
    regime_label.add_argument("--label-db", dest="label_db", default=None)
    regime_label.add_argument("--data-dir", dest="data_dir", default=None)
    regime_label.add_argument("--json", action="store_true")

    cycle = alpha_sub.add_parser("cycle", help="Cycle validation: digest + A2 exit assertions")
    graph = alpha_sub.add_parser("graph", help="B2 Alpha Knowledge Graph: read-only query primitives")
    graph_sub = graph.add_subparsers(dest="alpha_graph_command", required=True)

    graph_deaths = graph_sub.add_parser("deaths", help="Killed hypotheses grouped by source / regime / reason")
    graph_deaths.add_argument("--group-by", dest="group_by", choices=["source", "regime", "reason"], default="source")
    graph_deaths.add_argument("--data-dir", dest="data_dir", default=None)
    graph_deaths.add_argument("--json", action="store_true")

    graph_trace = graph_sub.add_parser("trace", help="Upstream / downstream lineage chain for one hypothesis")
    graph_trace.add_argument("hypothesis_id")
    graph_trace.add_argument("--data-dir", dest="data_dir", default=None)
    graph_trace.add_argument("--json", action="store_true")

    graph_exhausted = graph_sub.add_parser("exhausted", help="Sources exhausted (BD-7): >= min-deaths kills, no survivors")
    graph_exhausted.add_argument("--min-deaths", dest="min_deaths", type=int, default=2)
    graph_exhausted.add_argument("--data-dir", dest="data_dir", default=None)
    graph_exhausted.add_argument("--json", action="store_true")

    graph_neighbors = graph_sub.add_parser("neighbors", help="Advisory semantic neighbors for a claim (Jaccard v0.1)")
    graph_neighbors.add_argument("--source", default="")
    graph_neighbors.add_argument("--direction", dest="expected_direction",
                                 choices=["long", "short", "neutral"], default="")
    graph_neighbors.add_argument("--context", default="")
    graph_neighbors.add_argument("--name", default="")
    graph_neighbors.add_argument("--description", default="")
    graph_neighbors.add_argument("--top-k", dest="top_k", type=int, default=5)
    graph_neighbors.add_argument("--data-dir", dest="data_dir", default=None)
    graph_neighbors.add_argument("--json", action="store_true")

    graph_collisions = graph_sub.add_parser("collisions", help="(source, regime) collision view with lineage justification")
    graph_collisions.add_argument("--cycle-start", default=None,
                                  help="ISO timestamp separating cycle 1 / cycle 2")
    graph_collisions.add_argument("--data-dir", dest="data_dir", default=None)
    graph_collisions.add_argument("--json", action="store_true")

    cycle_sub = cycle.add_subparsers(dest="alpha_cycle_command", required=True)
    cycle_check = cycle_sub.add_parser("check", help="Run exit-gate assertions (A-D) for the cycle")
    cycle_check.add_argument("--cycle-start", default=None,
                             help="ISO timestamp separating cycle 1 / cycle 2")
    cycle_check.add_argument("--eval-db", default=None,
                             help="EvaluationLedger path with validation evidence")
    cycle_check.add_argument("--data-dir", dest="data_dir", default=None)
    cycle_check.add_argument("--json", action="store_true")

    cycle_advance = cycle_sub.add_parser(
        "advance", help="B4 cycle advance: strict-order gate + A-D assertions (ADR-0504)"
    )
    cycle_advance.add_argument("--cycle", required=True,
                               help="cycle id B3C-<n> (strict order: n == cursor+1; first cycle B3C-1)")
    cycle_advance.add_argument("--dry-run", action="store_true",
                               help="compute the full decision with zero writes (no alpha_cycle.db)")
    cycle_advance.add_argument("--eval-db", default=None,
                               help="EvaluationLedger path with validation evidence")
    cycle_advance.add_argument(
        "--boundary", default=None,
        help="explicit window boundary (ISO) written to the ADVANCED event "
             "(H07 per-window campaign; default = terminal-event derivation)",
    )
    cycle_advance.add_argument("--data-dir", dest="data_dir", default=None)
    cycle_advance.add_argument("--json", action="store_true")

    outcome = alpha_sub.add_parser("outcome", help="B5 outcome wiring: reward / settle / rollback / query (ADR-0505)")
    outcome_sub = outcome.add_subparsers(dest="alpha_outcome_command", required=True)

    outcome_reward = outcome_sub.add_parser(
        "reward", help="compute + persist calibrated reward only; policy untouched (G-4)"
    )
    outcome_reward.add_argument("--trace", required=True)
    outcome_reward.add_argument("--data-dir", dest="data_dir", default=None)
    outcome_reward.add_argument("--eval-db", default=None)
    outcome_reward.add_argument("--dry-run", action="store_true")
    outcome_reward.add_argument("--json", action="store_true")

    outcome_settle = outcome_sub.add_parser(
        "settle", help="full outcome settlement: reward + policy update (G-4)"
    )
    outcome_settle.add_argument("--trace", required=True)
    outcome_settle.add_argument("--arm", default=None,
                                help="attributed arm (school id); defaults to last settled arm")
    outcome_settle.add_argument("--hypothesis", dest="hypothesis_id", default=None)
    outcome_settle.add_argument("--symbol", default=None)
    outcome_settle.add_argument("--context-json", default=None,
                                help="JSON list of context values (default: zero vector of CONTEXT_DIM)")
    outcome_settle.add_argument("--data-dir", dest="data_dir", default=None)
    outcome_settle.add_argument("--eval-db", default=None)
    outcome_settle.add_argument("--dry-run", action="store_true")
    outcome_settle.add_argument("--json", action="store_true")

    outcome_rollback = outcome_sub.add_parser(
        "rollback", help="void a trace (append-only) + rebuild policy via checkpoint replay"
    )
    outcome_rollback.add_argument("--trace", required=True)
    outcome_rollback.add_argument("--reason", default="")
    outcome_rollback.add_argument("--data-dir", dest="data_dir", default=None)
    outcome_rollback.add_argument("--eval-db", default=None)
    outcome_rollback.add_argument("--dry-run", action="store_true")
    outcome_rollback.add_argument("--json", action="store_true")

    outcome_query = outcome_sub.add_parser(
        "query", help="read-only aggregation by trace / hypothesis / arm"
    )
    outcome_query.add_argument("--by", choices=("trace", "hypothesis", "arm"), required=True)
    outcome_query.add_argument("--value", required=True)
    outcome_query.add_argument("--data-dir", dest="data_dir", default=None)
    outcome_query.add_argument("--eval-db", default=None)
    outcome_query.add_argument("--json", action="store_true")

    claim = alpha_sub.add_parser(
        "claim", help="ADR-0514 claim gate: read-only Alpha Validity audit"
    )
    claim_sub = claim.add_subparsers(dest="alpha_claim_command", required=True)
    claim_assess = claim_sub.add_parser(
        "assess", help="Evaluate one hypothesis claim (zero-write)"
    )
    claim_assess.add_argument("--hypothesis", required=True)
    claim_assess.add_argument(
        "--type", dest="claim_type", required=True,
        choices=["all", "per_regime", "cross_regime", "falsified"],
    )
    claim_assess.add_argument(
        "--direction", dest="direction", required=True,
        choices=["long", "short", "neutral", "both"],
    )
    claim_assess.add_argument(
        "--ic-range", dest="ic_range", type=_parse_ic_range, metavar="LO,HI",
        required=True,
    )
    claim_assess.add_argument(
        "--regime", default="all",
        choices=["trending", "ranging", "high_volatility", "all"],
    )
    claim_assess.add_argument("--data-dir", dest="data_dir", default=None)
    claim_assess.add_argument("--eval-db", dest="eval_db", default=None)
    claim_assess.add_argument("--panel-db", dest="panel_db", required=True)
    claim_assess.add_argument("--universe", dest="universe_version", default="binance_spot_v1")
    claim_assess.add_argument("--fingerprint", default="")
    claim_assess.add_argument(
        "--data-cutoff", dest="data_cutoff", required=True,
        help="ISO date (research freeze boundary)",
    )
    claim_assess.add_argument("--window-end", dest="window_end", required=True, help="ISO date")
    claim_assess.add_argument("--label-version", dest="label_version", default="")
    claim_assess.add_argument("--label-coverage", dest="label_coverage", type=float, default=None)
    claim_assess.add_argument("--label-source", dest="label_source", default="")
    claim_assess.add_argument(
        "--cycle-db", dest="cycle_db", default="",
        help="CycleLedger db path (alpha_cycle.db) for PERSIST-3 real cycle boundaries",
    )
    claim_assess.add_argument("--seed", type=int, default=0)
    claim_assess.add_argument("--submissions-dir", dest="submissions_dir", default=None)
    claim_assess.add_argument("--record-submission", action="store_true")
    claim_assess.add_argument("--out-dir", dest="out_dir", default=None)
    claim_assess.add_argument("--json", action="store_true")
    claim_assess.add_argument("--md", action="store_true")
    claim_assess.add_argument(
        "--dry-run", action="store_true",
        help="compute the verdict with zero artifact writes",
    )


def dispatch(command: str, args: argparse.Namespace) -> int | None:
    if command != "alpha":
        return None
    cmd = args.alpha_command
    if cmd == "draft":
        return cmd_alpha_draft(args)
    if cmd == "list":
        return cmd_alpha_list(args)
    if cmd == "approve":
        return cmd_alpha_approve(args)
    if cmd == "reject":
        return cmd_alpha_reject(args)
    if cmd == "validate":
        return cmd_alpha_validate(args)
    if cmd == "campaign-status":
        return cmd_alpha_campaign_status(args)

    if cmd == "graph":
        gcmd = args.alpha_graph_command
        if gcmd == "deaths":
            return cmd_alpha_graph_deaths(args)
        if gcmd == "trace":
            return cmd_alpha_graph_trace(args)
        if gcmd == "exhausted":
            return cmd_alpha_graph_exhausted(args)
        if gcmd == "neighbors":
            return cmd_alpha_graph_neighbors(args)
        if gcmd == "collisions":
            return cmd_alpha_graph_collisions(args)
        return 1
    if cmd == "cycle":
        if args.alpha_cycle_command == "check":
            return cmd_alpha_cycle_check(args)
        if args.alpha_cycle_command == "advance":
            return cmd_alpha_cycle_advance(args)
        return 1
    if cmd == "agent":
        if args.agent_command == "draft":
            return cmd_alpha_agent_draft(args)
        return 1
    if cmd == "regime":
        if args.alpha_regime_command == "label":
            return cmd_alpha_regime_label(args)
        return 1
    if cmd == "experiment":
        if args.alpha_experiment_command == "run":
            return cmd_alpha_experiment(args)
        return 1
    if cmd == "outcome":
        ocmd = args.alpha_outcome_command
        if ocmd == "reward":
            return cmd_alpha_outcome_reward(args)
        if ocmd == "settle":
            return cmd_alpha_outcome_settle(args)
        if ocmd == "rollback":
            return cmd_alpha_outcome_rollback(args)
        if ocmd == "query":
            return cmd_alpha_outcome_query(args)
        return 1
    if cmd == "claim":
        if args.alpha_claim_command == "assess":
            return cmd_alpha_claim_assess(args)
        return 1
    return 1
