"""One-shot adapter for the fixed CS-MAPT pair in the canonical Python workbench."""
from __future__ import annotations

import json
import math
import re
from datetime import date, datetime, timezone
from pathlib import Path

from sigforge.application.research_records import RecordError, claim, spec_sha256
from sigforge.indicators.series import DAY_MS, MINUTE_MS
from sigforge.layer7_evolution.research.paired_momentum import CASES

KIND = "cs_mapt_pair"
RUNTIME_SCOPE = "ASSESSMENT_LEDGER_ONLY"
FULL_RUNTIME_SCOPE = "FULL_PAIR_THREE_FOLD"
ALLOWED_RUNTIME_SCOPES = (RUNTIME_SCOPE, FULL_RUNTIME_SCOPE)
GRANT = Path("docs/governance/cs_mapt_first_pair_owner.json")
L2_GRANT = Path("docs/governance/cs_mapt_l2_owner.json")
START, END, FINAL_OPEN = "2026-06-28", "2026-09-26", "2026-09-18T00:01:00+00:00"
INPUTS = frozenset({
    "pit", "instrument_identity_and_status", "bar_vintage", "calendar", "settlement_order_and_publication",
    "rules", "fees", "margin", "execution", "impact_evidence", "stress_inputs", "admissible_snapshot",
})
L2_INPUTS = frozenset({"admissible_snapshot", "cost_assumptions", "settlement_observations"})
CODE = (
    "src/sigforge/application/cs_mapt_pair_job.py",
    "src/sigforge/application/research_authoring.py",
    "src/sigforge/application/research_records.py",
    "src/sigforge/application/cs_mapt_preflight.py",
    "src/sigforge/application/research_runs.py",
    "scripts/research/research_run.py",
    "src/sigforge/layer7_evolution/research/paired_replay.py",
    "src/sigforge/layer7_evolution/research/paired_execution_adapter.py",
    "src/sigforge/layer7_evolution/research/paired_momentum.py",
)
CLAIM = Path("research/cs_mapt_pair/attempt")
L2_CLAIM = Path("research/cs_mapt_l2/attempt")
BUDGET = {"alpha": list(CASES), "risk": 1, "attempts": 1, "retries": 0}


def _ref(base: Path, relative: str, sha: str) -> Path:
    from sigforge.application.cs_mapt_preflight import _digest

    p = (base / relative).resolve(strict=True)
    if (Path(relative).is_absolute() or not p.is_relative_to(base) or not p.is_file()
            or not re.fullmatch(r"[0-9a-f]{64}", sha) or _digest(p, lf=False) != sha):
        raise ValueError("PAIR_SOURCE_FINGERPRINT")
    return p


def _l2_contract(data_dir: Path, root: Path):
    """Validate an owner-signed L2 hypothetical-cost exploration contract (never promotes to L3)."""
    root = root.resolve()
    data = data_dir.resolve()
    path = root / L2_GRANT
    if not path.is_file():
        raise RecordError(409, "PAIR_MODE_NOT_ADMITTED", "L1 and L2 require a separate governing contract")
    try:
        grant = json.loads(path.read_bytes())
        now = datetime.now(timezone.utc)
        if (grant["schema"] != "cs_mapt_l2_owner/1"
                or grant["scope"] != "L2_HYPOTHETICAL_COST_EXPLORATION"
                or grant["promotion_to_l3_forbidden"] is not True
                or grant["holdout"] is not False
                or grant["authorizes_orders"] is not False
                or not Path(grant["workspace"]).is_absolute()
                or Path(grant["workspace"]).resolve() != data
                or grant["budget"] != BUDGET
                or not grant["owner"].strip()
                or not datetime.fromisoformat(grant["not_before"]) <= now < datetime.fromisoformat(grant["expires"])
                or (data / "research/cs_mapt_l2/REVOKED").exists()):
            raise ValueError("PAIR_L2_AUTHORITY_SCOPE")
        if set(grant["code_sha256"]) != set(CODE):
            raise ValueError("PAIR_L2_CODE_BINDINGS")
        for relative, sha in grant["code_sha256"].items():
            _ref(root, relative, sha)
        refs = grant["inputs"]
        if set(refs) != L2_INPUTS:
            raise ValueError("PAIR_L2_UNBOUND_INPUTS")
        files = {key: _ref(data, item["file"], item["sha256"]) for key, item in refs.items()}
        assumptions = json.loads(files["cost_assumptions"].read_bytes())
        if (assumptions.get("schema") != "cs_mapt_l2_cost_assumptions/1"
                or not isinstance(assumptions.get("taker_bps"), (int, float))
                or not 0 <= float(assumptions["taker_bps"]) < 10_000
                or not isinstance(assumptions.get("slippage_bps"), (int, float))
                or not 0 <= float(assumptions["slippage_bps"]) < 10_000
                or not isinstance(assumptions.get("sensitivity_grid_bps"), list)
                or not assumptions["sensitivity_grid_bps"]):
            raise ValueError("PAIR_L2_COST_ASSUMPTIONS_INVALID")
        snapshot = json.loads(files["admissible_snapshot"].read_bytes())
        if snapshot.get("holdout") is not False:
            raise ValueError("PAIR_L2_HOLDOUT_FORBIDDEN")
        return grant, files, snapshot
    except RecordError:
        raise
    except (KeyError, OSError, ValueError, TypeError, AttributeError) as exc:
        reason = str(exc) if re.fullmatch(r"PAIR_[A-Z0-9_]+", str(exc)) else type(exc).__name__
        raise RecordError(409, "PAIR_L2_BINDINGS_INVALID", "L2 hypothetical-cost preflight failed",
                          report={"reason": reason}) from exc


def _contract(data_dir: Path, root: Path):
    from sigforge.application.cs_mapt_preflight import _SPEC_SHA, check_registered_pair

    root = root.resolve()
    data = data_dir.resolve()
    path = root / GRANT
    if not path.is_file():
        raise RecordError(409, "PAIR_OWNER_MANIFEST_REQUIRED", "the fixed pair has no owner manifest")
    try:
        grant = json.loads(path.read_bytes())
        now = datetime.now(timezone.utc)
        runtime_scope = grant.get("runtime_scope")
        if (grant["schema"] != "cs_mapt_pair_owner/1" or grant["scope"] != "L3_RESEARCH_ONLY"
                or runtime_scope not in ALLOWED_RUNTIME_SCOPES or not Path(grant["workspace"]).is_absolute()
                or Path(grant["workspace"]).resolve() != data or grant["proposal_sha256"] != _SPEC_SHA
                or grant["budget"] != BUDGET or grant["holdout"] is not False
                or grant["authorizes_orders"] is not False or not grant["owner"].strip()
                or not datetime.fromisoformat(grant["not_before"]) <= now < datetime.fromisoformat(grant["expires"])
                or (data / "research/cs_mapt_pair/REVOKED").exists()):
            raise ValueError("PAIR_AUTHORITY_SCOPE")
        if set(grant["code_sha256"]) != set(CODE):
            raise ValueError("PAIR_CODE_BINDINGS")
        for relative, sha in grant["code_sha256"].items():
            _ref(root, relative, sha)
        if set(check_registered_pair(root)["repo_files"].values()) != {"MATCH"}:
            raise ValueError("PAIR_PROPOSAL_COMPONENT_DRIFT")
        refs = grant["inputs"]
        if set(refs) != INPUTS:
            raise ValueError("PAIR_UNBOUND_INPUTS")
        # Hash verification only during preflight. OHLCV and labels remain undecoded.
        files = {key: _ref(data, item["file"], item["sha256"]) for key, item in refs.items()}
        snapshot = json.loads(files["admissible_snapshot"].read_bytes())
        if (snapshot["schema"] != "cs_mapt_pair_snapshot/1"
                or snapshot["assessment_utc"] != [START, END] or snapshot["holdout"] is not False):
            raise ValueError("PAIR_SNAPSHOT_WINDOW")
        _check_metadata(files, snapshot)
        for item in snapshot["panels"].values():
            _ref(data, item["file"], item["sha256"])
        return grant, files, snapshot
    except (KeyError, OSError, ValueError, TypeError, AttributeError) as exc:
        reason = str(exc) if re.fullmatch(r"PAIR_[A-Z_]+", str(exc)) else type(exc).__name__
        raise RecordError(409, "PAIR_BINDINGS_INVALID", "pair input or authority preflight failed",
                          report={"reason": reason}) from exc


def check(data_dir: Path, payload, root: Path, _today: date):
    mode = payload.get("mode")
    if mode == "L2":
        if (data_dir / L2_CLAIM).exists():
            raise RecordError(409, "PAIR_L2_ATTEMPT_CONSUMED", "this workspace already holds the L2 pair attempt")
        grant, _, _ = _l2_contract(data_dir, root)
        spec = {
            "mode": "L2",
            "result_label": "HYPOTHETICAL_COST_EXPLORATION",
            "grant_sha256": spec_sha256(grant),
            "snapshot_sha256": grant["inputs"]["admissible_snapshot"]["sha256"],
            "cost_assumptions_sha256": grant["inputs"]["cost_assumptions"]["sha256"],
            "budget": BUDGET,
        }
        return spec, {"status": "OWNER_CONFIRMATION_REQUIRED", "mode": "L2",
                      "result_label": "HYPOTHETICAL_COST_EXPLORATION",
                      "research_only": True, "authorizes_orders": False}
    if mode != "L3":
        raise RecordError(409, "PAIR_MODE_NOT_ADMITTED", "L1 and L2 require a separate governing contract")
    if (data_dir / CLAIM).exists():
        raise RecordError(409, "PAIR_ATTEMPT_CONSUMED", "this workspace already holds the one pair attempt")
    grant, _, _ = _contract(data_dir, root)
    spec = {"mode": "L3", "runtime_scope": grant["runtime_scope"], "grant_sha256": spec_sha256(grant),
            "proposal_sha256": grant["proposal_sha256"],
            "snapshot_sha256": grant["inputs"]["admissible_snapshot"]["sha256"], "budget": BUDGET}
    return spec, {"status": "OWNER_CONFIRMATION_REQUIRED", "research_only": True, "authorizes_orders": False}


def form(data_dir: Path, root: Path, _today: date) -> dict:
    reason = None
    if (data_dir / CLAIM).exists():
        reason = "PAIR_ATTEMPT_CONSUMED"
    elif not (root / GRANT).is_file():
        reason = "PAIR_OWNER_MANIFEST_REQUIRED"
    return {"status": "BLOCKED" if reason else "PREFLIGHT_REQUIRED", "reason": reason,
            "research_only": True, "authorizes_orders": False}


def confirm_spec(data_dir: Path, root: Path, record: dict, owner: str, confirmation: str | None) -> None:
    spec, _ = check(data_dir, record["spec"], root, datetime.now(timezone.utc).date())
    grant_path = root / (L2_GRANT if spec.get("mode") == "L2" else GRANT)
    grant = json.loads(grant_path.read_bytes())
    if (spec != record["spec"] or confirmation != spec_sha256(spec)
            or spec["grant_sha256"] != spec_sha256(grant) or owner != grant["owner"]):
        raise RecordError(409, "PAIR_APPROVAL_SCOPE", "record, owner and spec digest must match the current grant")


def _ms(day: str) -> int:
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp() * 1000)


def _raw(path: Path):
    return json.loads(path.read_bytes())


def _constant_terms(rows: list, start: int, end: int, keys: tuple[str, ...]) -> dict:
    """A boundary may change provenance. Economic changes stop the current adapter."""
    cursor = start
    first = None
    for row in sorted(rows, key=lambda r: r["from_ms"]):
        if row["until_ms"] <= start or row["from_ms"] >= end:
            continue
        if (max(start, row["from_ms"]) != cursor or row["until_ms"] <= cursor
                or row["available_ms"] > cursor or not re.fullmatch("[0-9a-f]{64}", row["source_sha256"])):
            raise ValueError("PAIR_RULE_GAP_OR_OVERLAP")
        cursor = min(end, row["until_ms"])
        values = {k: row[k] for k in keys}
        if first is not None and values != first:
            raise ValueError("PAIR_TIME_VARYING_TERMS_REQUIRE_ADAPTER")
        first = values
    if cursor != end or first is None:
        raise ValueError("PAIR_RULE_GAP")
    return first


def _check_metadata(files: dict, snapshot: dict):
    """Reject known unsupported economic or PIT evidence before a trial can be claimed."""
    start, end = _ms(START), _ms(END)
    lo = start - 3 * MINUTE_MS
    members = _raw(files["pit"])
    rosters = {}
    for row in members:
        clock = row["decision_ms"]
        if (clock in rosters or not start < clock < end or not row["effective_ms"] <= clock
                or not row["published_ms"] <= clock or not row["source_id"]
                or len(set(row["members"])) != 20 or len(row["members"]) != 20):
            raise ValueError("PAIR_PIT_ROSTER")
        rosters[clock] = row["members"]
    symbols = tuple(sorted({s for roster in rosters.values() for s in roster}))
    if set(snapshot["panels"]) != set(symbols) or set(rosters) != set(range(start+MINUTE_MS, end, DAY_MS)):
        raise ValueError("PAIR_PIT_COVERAGE")
    identity = _raw(files["instrument_identity_and_status"])
    if set(identity) != set(symbols) or len({x["instrument_id"] for x in identity.values()}) != len(symbols):
        raise ValueError("PAIR_INSTRUMENT_IDENTITY")
    rules = _raw(files["rules"])
    fees = _raw(files["fees"])
    margins = _raw(files["margin"])
    timings = _raw(files["bar_vintage"])
    calendar = _raw(files["calendar"])
    impact = _raw(files["impact_evidence"])
    execution_rules = _raw(files["execution"])
    stress = _raw(files["stress_inputs"])
    if (impact["taker_impact_bps"] != 3.5 or impact["participation"] != .01
            or execution_rules["settlement_order"] != "OLD_POSITION_BEFORE_FILLS"
            or execution_rules["delay_minutes"] != [1, 2]
            or stress["stress_loss"] != .10 or stress["gap_fraction"] != .02):
        raise ValueError("PAIR_EXECUTION_POLICY_MISMATCH")

    from sigforge.layer7_evolution.research.paired_execution_adapter import (
        parse_fee_schedule,
        parse_margin_schedule,
        parse_rule_schedule,
    )

    rule_schedules, fee_schedules, margin_schedules = {}, {}, {}
    for symbol in symbols:
        ident = identity[symbol]
        status = [x for x in ident["states"] if x["effective_from_ms"] < end and x["valid_until_ms"] > lo]
        if (ident["venue"] != "BINANCE_USDM" or ident["symbol"] != symbol or ident["contract_type"] != "PERPETUAL"
                or not ident["instrument_id"] or snapshot["panels"][symbol]["instrument_id"] != ident["instrument_id"]
                or timings[symbol]["available_at"] != "OBSERVED" or timings[symbol]["revisions"] != "NONE_VERIFIED"):
            raise ValueError("PAIR_PANEL_IDENTITY_OR_VINTAGE")
        if not status or any(x["available_at_ms"] > x["effective_from_ms"] for x in status):
            raise ValueError("PAIR_STATUS_CLOCK")
        cursor = lo
        for state in sorted(status, key=lambda x: x["effective_from_ms"]):
            if max(lo, state["effective_from_ms"]) != cursor:
                raise ValueError("PAIR_STATUS_GAP_OR_OVERLAP")
            cursor = min(end, state["valid_until_ms"])
        if cursor != end:
            raise ValueError("PAIR_STATUS_GAP")
        r_sched = parse_rule_schedule(rules[symbol], lo, end)
        f_sched = parse_fee_schedule(fees[symbol], lo, end)
        m_sched = parse_margin_schedule(margins[symbol], lo, end)
        if any(m.leverage != 1 for m in m_sched):
            raise ValueError("PAIR_MARGIN_OR_PRECISION_UNSUPPORTED")
        if (any(not lo <= t <= end for t in calendar[symbol])
                or not calendar[symbol] or calendar[symbol] != sorted(set(calendar[symbol]))):
            raise ValueError("PAIR_INVALID_SETTLEMENT_CALENDAR")
        rule_schedules[symbol] = r_sched
        fee_schedules[symbol] = f_sched
        margin_schedules[symbol] = m_sched
    return rosters, symbols, identity, timings, calendar, execution_rules, (rule_schedules, fee_schedules, margin_schedules)


def _replay(data: Path, files: dict, snapshot: dict, inputs_sha: str) -> dict:
    import numpy as np

    from sigforge.contracts.funding_semantics import FundingIndex
    from sigforge.indicators.series import OHLCVSeries
    from sigforge.layer7_evolution.research.historical_precision import (
        HistoricalPrecisionRecord, HistoricalPrecisionRegistry, audit_universe_historical_precision,
    )
    from sigforge.layer7_evolution.research.market_snapshot import ContractState, MarketHistory
    from sigforge.layer7_evolution.research.paired_replay import replay_segment
    from sigforge.layer7_evolution.research.planned_risk import RiskBudget
    from sigforge.layer7_evolution.research.shared_capital_portfolio import AssetBarPanel, SharedPortfolioSpec
    from sigforge.layer7_evolution.research.shared_events import SharedExecution

    start, end = _ms(START), _ms(END)
    lo = start - 3 * MINUTE_MS
    rosters, symbols, identity, timings, calendar, execution_rules, schedules = _check_metadata(files, snapshot)
    rule_schedules, fee_schedules, margin_schedules = schedules
    settlement = _raw(files["settlement_order_and_publication"])
    trade, marks, histories, statuses, maintenance, events, available, rates = ({} for _ in range(8))
    states, precision = [], []
    ts = np.arange(lo, end, MINUTE_MS, dtype=np.int64)
    first_fee = fee_schedules[symbols[0]][0].taker_bps
    first_liq = margin_schedules[symbols[0]][0].tiers[0].liquidation_bps
    for symbol in symbols:
        ident = identity[symbol]
        if (ident["venue"] != "BINANCE_USDM" or not ident["instrument_id"] or ident["symbol"] != symbol
                or ident["contract_type"] != "PERPETUAL"):
            raise ValueError("PAIR_INSTRUMENT_METADATA")
        incoming = [ContractState(symbol=symbol, **row) for row in ident["states"]]
        states.extend(incoming)
        previous = sorted(incoming, key=lambda x: x.effective_from_ms)
        if (not previous or any(x.valid_until_ms is None or x.available_at_ms > x.effective_from_ms
                                for x in previous)):
            raise ValueError("PAIR_STATUS_CLOCK")
        status = np.full(len(ts), "", dtype="<U10")
        for state in previous:
            a, b = np.searchsorted(ts, [state.effective_from_ms, state.valid_until_ms])
            if np.any(status[a:b] != ""):
                raise ValueError("PAIR_STATUS_OVERLAP")
            status[a:b] = state.status
        if not np.all(status != ""):
            raise ValueError("PAIR_STATUS_GAP")
        statuses[symbol] = status
        r0 = rule_schedules[symbol][0]
        precision.append(HistoricalPrecisionRecord(
            symbol, lo, end,
            tick_size=r0.tick_size, qty_step=r0.qty_step, min_qty=r0.min_qty,
            min_notional=r0.min_notional, point_value=r0.point_value,
            source="bound historical intervals", source_sha256=inputs_sha,
        ))
        maintenance[symbol] = margin_schedules[symbol][0].tiers[0].maintenance_margin_rate

        panel = snapshot["panels"][symbol]
        if (panel["instrument_id"] != ident["instrument_id"] or timings[symbol]["available_at"] != "OBSERVED"
                or timings[symbol]["revisions"] != "NONE_VERIFIED"):
            raise ValueError("PAIR_PANEL_IDENTITY_OR_VINTAGE")
        with np.load(_ref(data, panel["file"], panel["sha256"]), allow_pickle=False) as values:
            if not np.array_equal(values["ts"], ts):
                raise ValueError("PAIR_PANEL_CLOCK")
            for prefix in ("trade", "mark"):
                if (not np.array_equal(values[prefix+"_open_available_ms"], ts)
                        or not np.array_equal(values[prefix+"_close_available_ms"], ts + MINUTE_MS)):
                    raise ValueError("PAIR_MINUTE_AVAILABILITY_UNSUPPORTED")
            for kind, dst in (("trade", trade), ("mark", marks)):
                dst[symbol] = AssetBarPanel(symbol, **{k: values[f"{kind}_{k}"]
                                                       for k in ("open", "high", "low", "close", "volume")})
            hours = OHLCVSeries(ts=values["hour_ts"], timeframe_minutes=60, **{
                k: values[f"hour_{k}"] for k in ("open", "high", "low", "close", "volume", "quote_volume")
            })
            if (len(hours.ts) < 121 or int(hours.ts[0]) < _ms("2025-10-27")
                    or int(hours.ts[-1]) + 60*MINUTE_MS > end):
                raise ValueError("PAIR_HOURLY_WINDOW")
            histories[symbol] = MarketHistory(hours, values["hour_available_ms"], panel["sha256"], symbol=symbol)
        row = settlement[symbol]
        rates[symbol] = FundingIndex([(item["ms"], item["rate"]) for item in row])
        events[symbol] = [(item["ms"], item["mark"]) for item in row]
        available[symbol] = [(item["ms"], item["available_ms"]) for item in row]
        if any(not lo <= item["ms"] <= end for item in row) or any(not lo <= t <= end for t in calendar[symbol]):
            raise ValueError("PAIR_OUTSIDE_SETTLEMENT_WINDOW")
    spec = SharedPortfolioSpec(symbols, bar_hours=1/60, vol_window=3, fee_bps=first_fee,
                               max_volume_participation=.01, max_drawdown_halt=.1, max_weight_per_asset=.25,
                               liquidate_at_end=False, require_historical_precision=True)
    execution = SharedExecution("CS", RiskBudget(.10, .02), {}, marks, events, statuses, maintenance,
                                first_liq, inputs_sha, inputs_sha, available)
    precision_audit = audit_universe_historical_precision(symbols, window_start_ms=lo, window_end_ms=end,
                                                          registry=HistoricalPrecisionRegistry(precision))
    final_open = int(datetime.fromisoformat(FINAL_OPEN).timestamp() * 1000)
    if snapshot.get("segments"):
        from sigforge.layer7_evolution.research.paired_execution_adapter import replay_full_pair_folds

        full_receipt = replay_full_pair_folds(
            ts_full=ts, panels_full=trade, marks_full=marks, statuses_full=statuses,
            histories=histories, states=states, rosters=rosters, spec=spec,
            execution_template=execution, precision_audit=precision_audit,
            rates=rates, calendar=calendar, segments=snapshot["segments"],
            rule_schedules=rule_schedules, fee_schedules=fee_schedules,
            margin_schedules=margin_schedules,
        )
        receipt = full_receipt["segments"].get("evaluation") or next(iter(full_receipt["segments"].values()))
        receipt = {**receipt, "segments": full_receipt["segments"],
                   "primary_statistics": full_receipt["primary_statistics"]}
    else:
        receipt = replay_segment(ts, trade, histories, states, rosters, spec, execution, precision_audit,
                                 rates, calendar, start=start, end=end, final_open=final_open,
                                 rule_schedules=rule_schedules, fee_schedules=fee_schedules,
                                 margin_schedules=margin_schedules, include_primary_statistics=True)
    # An official mark alone does not resolve intraminute account event order.
    from bisect import bisect_left

    event_clocks = {s: sorted(item["ms"] for item in settlement[s]) for s in symbols}
    verified = execution_rules.get("verified_near_settlement_keys", {})
    for arm in receipt["arms"].values():
        for fill in arm["fills"]:
            symbol, when = fill["symbol"], fill["fill_ts_ms"]
            events = event_clocks[symbol]
            i = bisect_left(events, when - MINUTE_MS)
            while i < len(events) and events[i] <= when + MINUTE_MS:
                if str(events[i]) not in verified.get(symbol, {}):
                    raise ValueError("PAIR_UNVERIFIED_NEAR_SETTLEMENT_FILL_ORDER")
                i += 1
    return receipt


def reserve(data_dir: Path, record: dict, now: datetime) -> None:
    from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord, append_exploration
    from sigforge.layer7_evolution.research.validation_diagnostics import DEFAULT_LEDGER_RELPATH

    ledger = data_dir / DEFAULT_LEDGER_RELPATH
    if ledger.with_name("lock.json").exists():
        raise RecordError(409, "PAIR_EXPLORATION_LOCKED", "the exploration ledger is locked")
    mode = (record.get("spec") or {}).get("mode", "L3")
    claim_rel = L2_CLAIM if mode == "L2" else CLAIM
    payload = {"record_id": record["record_id"], "pair_spec_sha256": record["spec_sha256"], "budget": BUDGET,
               "mode": mode, "at_utc": now.isoformat()}
    try:
        target = data_dir / claim_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        claim(target, payload)
    except FileExistsError as exc:
        raise RecordError(409, "PAIR_ATTEMPT_CONSUMED", "the pair attempt has been claimed") from exc
    append_exploration(ExplorationRecord(
        record["record_id"] + "-BATCH", record["record_id"], now.date().isoformat(),
        f"CS-MAPT paired reservation ({mode})",
        "RECORDED", 5, {**payload, "kind": KIND, "reservation": "ONE_SHOT_BOUND_BEFORE_REPLAY"},
    ), ledger)


def _replay_l2(data: Path, files: dict, snapshot: dict, inputs_sha: str) -> dict:
    """Execute hypothetical-cost L2 exploration under signed cost assumptions & sensitivity grid."""
    import numpy as np

    from sigforge.contracts.funding_semantics import FundingIndex
    from sigforge.indicators.series import OHLCVSeries
    from sigforge.layer7_evolution.research.historical_precision import (
        HistoricalPrecisionRecord, HistoricalPrecisionRegistry, audit_universe_historical_precision,
    )
    from sigforge.layer7_evolution.research.market_snapshot import ContractState, MarketHistory
    from sigforge.layer7_evolution.research.paired_replay import replay_segment
    from sigforge.layer7_evolution.research.planned_risk import RiskBudget
    from sigforge.layer7_evolution.research.shared_capital_portfolio import AssetBarPanel, SharedPortfolioSpec
    from sigforge.layer7_evolution.research.shared_events import SharedExecution

    assumptions = _raw(files["cost_assumptions"])
    settlement_obs = _raw(files["settlement_observations"])
    start = _ms(snapshot["window_utc"][0])
    end = _ms(snapshot["window_utc"][1])
    final_open = int(datetime.fromisoformat(snapshot["final_open_utc"]).timestamp() * 1000)
    lo = start - 3 * MINUTE_MS
    ts = np.arange(lo, end, MINUTE_MS, dtype=np.int64)
    symbols = tuple(sorted(snapshot["panels"]))
    rosters = {clock: list(symbols) for clock in range(start + MINUTE_MS, end, DAY_MS)}
    trade, marks, histories, statuses, maintenance, events, available, rates = ({} for _ in range(8))
    states, precision = [], []
    approx_rules = assumptions.get("precision_proxy", {
        "tick_size": 1e-4, "qty_step": 1e-3, "min_qty": 1e-3, "min_notional": 5.0, "point_value": 1.0,
    })
    approx_mmr = float(assumptions.get("maintenance_fraction", 0.05))
    approx_liq = float(assumptions.get("liquidation_bps", 50.0))
    for sym in symbols:
        states.append(ContractState(sym, "TRADING", lo, end, lo))
        statuses[sym] = np.full(len(ts), "TRADING", dtype="<U10")
        maintenance[sym] = approx_mmr
        precision.append(HistoricalPrecisionRecord(
            sym, lo, end, **approx_rules,
            source="L2_SIGNED_HYPOTHETICAL_PROXY", source_sha256=inputs_sha,
        ))
        panel = snapshot["panels"][sym]
        with np.load(_ref(data, panel["file"], panel["sha256"]), allow_pickle=False) as values:
            if not np.array_equal(values["ts"], ts):
                raise ValueError("PAIR_L2_PANEL_CLOCK")
            for kind, dst in (("trade", trade), ("mark", marks)):
                dst[sym] = AssetBarPanel(sym, **{k: values[f"{kind}_{k}"]
                                                 for k in ("open", "high", "low", "close", "volume")})
            hours = OHLCVSeries(ts=values["hour_ts"], timeframe_minutes=60, **{
                k: values[f"hour_{k}"] for k in ("open", "high", "low", "close", "volume", "quote_volume")
            })
            histories[sym] = MarketHistory(hours, values["hour_available_ms"], panel["sha256"], symbol=sym)
        row = settlement_obs[sym]
        rates[sym] = FundingIndex([(item["ms"], item["rate"]) for item in row])
        events[sym] = [(item["ms"], item["mark"]) for item in row]
        available[sym] = [(item["ms"], item["ms"]) for item in row]
    calendar = {s: [t for t, _ in events[s]] for s in symbols}
    precision_audit = audit_universe_historical_precision(symbols, window_start_ms=lo, window_end_ms=end,
                                                          registry=HistoricalPrecisionRegistry(precision))
    grid_results = {}
    for fee_bps in assumptions["sensitivity_grid_bps"]:
        spec = SharedPortfolioSpec(
            symbols, bar_hours=1/60, vol_window=3, fee_bps=float(fee_bps),
            slippage_bps=float(assumptions["slippage_bps"]),
            max_volume_participation=float(assumptions.get("participation", 0.01)),
            max_drawdown_halt=0.1, max_weight_per_asset=0.25,
            liquidate_at_end=False, require_historical_precision=True,
        )
        execution = SharedExecution("CS", RiskBudget(0.10, 0.02), {}, marks, events, statuses, maintenance,
                                    approx_liq, inputs_sha, inputs_sha, available)
        grid_results[str(fee_bps)] = replay_segment(
            ts, trade, histories, states, rosters, spec, execution, precision_audit,
            rates, calendar, start=start, end=end, final_open=final_open,
            include_primary_statistics=True,
        )
    base_key = str(assumptions["taker_bps"])
    primary = grid_results.get(base_key) or next(iter(grid_results.values()))
    return {
        **primary,
        "sensitivity_grid": {k: {"contrasts": v["contrasts"], "primary_statistics": v.get("primary_statistics")}
                             for k, v in grid_results.items()},
        "cost_assumptions": assumptions,
        "promotion_to_l3_forbidden": True,
    }


def run(data_dir: Path, record: dict, directory: Path, root: Path) -> tuple[dict, list]:
    from sigforge.layer7_evolution.research.exploration_accounting import _read_all
    from sigforge.layer7_evolution.research.validation_diagnostics import DEFAULT_LEDGER_RELPATH

    data = data_dir.resolve()
    mode = (record.get("spec") or {}).get("mode", "L3")
    claim_rel = L2_CLAIM if mode == "L2" else CLAIM
    grant, files, snapshot = _l2_contract(data, root) if mode == "L2" else _contract(data, root)
    payload = _raw(data / claim_rel / "claim.json")
    digest = spec_sha256(record["spec"])
    if (record["status"] != "APPROVED" or record["decided_by"] != grant["owner"]
            or digest != record["spec_sha256"] or digest != record["confirmed_pair_sha256"]
            or spec_sha256(grant) != record["spec"]["grant_sha256"]
            or payload["record_id"] != record["record_id"] or payload["pair_spec_sha256"] != digest
            or payload["budget"] != BUDGET or (directory / "result.json").exists()):
        raise ValueError("PAIR_GRANT_OR_RESERVATION_CHANGED")
    ledger = data / DEFAULT_LEDGER_RELPATH
    reserved = [r for r in _read_all(ledger) if r["exploration_id"] == record["record_id"] + "-BATCH"]
    if (ledger.with_name("lock.json").exists() or len(reserved) != 1
            or reserved[0]["tests_conducted"] != 5 or reserved[0]["parameters"].get("pair_spec_sha256") != digest):
        raise ValueError("PAIR_RESERVATION_NOT_RECONCILED")
    (data / claim_rel / "started").mkdir(exist_ok=False)
    if mode == "L2":
        result = _replay_l2(data, files, snapshot, record["spec"]["snapshot_sha256"])
        return {**result, **payload, "mode": "L2", "result_status": "HYPOTHETICAL_COST_EXPLORATION",
                "qualification": "NOT_CERTIFIED", "promotion_to_l3_forbidden": True,
                "summary": {"mode": "L2", "result_status": "HYPOTHETICAL_COST_EXPLORATION",
                            "contrasts": result["contrasts"],
                            "primary_statistics": result.get("primary_statistics"),
                            "qualification": "NOT_CERTIFIED"}}, []
    result = _replay(data, files, snapshot, record["spec"]["snapshot_sha256"])
    return {**result, **payload, "mode": "L3", "result_status": "EXPLORATORY_LEDGER",
            "qualification": "NOT_CERTIFIED", "segment": [START, END], "scope": grant["runtime_scope"],
            "summary": {"mode": "L3", "contrasts": result["contrasts"],
                        "primary_statistics": result.get("primary_statistics"),
                        "qualification": "NOT_CERTIFIED"}}, []
