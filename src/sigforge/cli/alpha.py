from __future__ import annotations

import argparse
import asyncio
import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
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

_DEFAULT_DATA_DIR = Path("data")
_LEDGER_DB_NAME = "alpha_lifecycle.db"
_DRAFT_STORE_NAME = "alpha_drafts.json"


def _paths(data_dir: str | None) -> tuple[Path, Path]:
    base = Path(data_dir or _DEFAULT_DATA_DIR)
    return base / _LEDGER_DB_NAME, base / _DRAFT_STORE_NAME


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
    from sigforge.layer7_evolution.alpha.draft import DraftStore
    from sigforge.layer7_evolution.alpha.experiment import (
        ExperimentConfig,
        run_experiment,
        simulate_experiment,
        validate_cycle_id,
    )
    from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective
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
            result = run_experiment(
                directive=directive,
                registry=registry,
                evaluation=evaluation,
                config=config,
                store=store,
                cycle_id=cycle_id,
                seed=args.seed,
                cycle_floor=args.cycle_floor,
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
        return 0 if result.schedule["passed"] else 1
    finally:
        ledger.close()

def register_parsers(sub: argparse._SubParsersAction) -> None:
    alpha = sub.add_parser("alpha", help="A2 Alpha research: draft pipeline / memory")
    alpha_sub = alpha.add_subparsers(dest="alpha_command", required=True)

    draft = alpha_sub.add_parser("draft", help="Create a structured hypothesis draft")
    draft.add_argument("symbol", nargs="?", default="BTC/USDT")
    draft.add_argument("--source", default="", help="V1 source (factor_id or signal spec)")
    draft.add_argument("--direction", choices=["long", "short", "neutral"], default="")
    draft.add_argument("--regime", choices=["trending", "ranging", "high_volatility", "event_risk", "all"], default="")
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
    experiment_run.add_argument("--data-dir", dest="data_dir", default=None)
    experiment_run.add_argument("--json", action="store_true")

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
    cycle_advance.add_argument("--data-dir", dest="data_dir", default=None)
    cycle_advance.add_argument("--json", action="store_true")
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
    if cmd == "experiment":
        if args.alpha_experiment_command == "run":
            return cmd_alpha_experiment(args)
        return 1
    return 1
