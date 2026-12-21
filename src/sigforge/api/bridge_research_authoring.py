"""Research authoring bridge: hypothesis records and run-once objects (HG-RESEARCH-AUTHORING-1111,
CHG-2026-11-071).

Routes (the reads are public like the other ``/api/research`` reads; every write needs the API key, ``api/auth``):

- ``GET  /api/research/hypotheses``                       records, what each was turned into, what the form offers;
- ``POST /api/research/hypotheses``                       write one record (no approval: it reads no data);
- ``POST /api/research/hypotheses/{hypothesis_id}/drop``  give an idea up, with who and why (the record stays);
- ``GET  /api/research/strategy-specs``                   strategy specs with their run state, the form, the budget;
- ``GET  /api/research/strategy-specs/{record_id}``       one spec with its full result and the tail of its log;
- ``POST /api/research/strategy-interview``               ask the next question, or return one weekly spec draft;
- ``POST /api/research/strategy-specs``                   check (``dry_run``) or propose a spec;
- ``POST /api/research/strategy-specs/{record_id}/approve``  the owner approves: the one run starts;
- ``POST /api/research/strategy-specs/{record_id}/decline``  the owner refuses (recorded);
- ``POST /api/research/strategy-specs/{record_id}/withdraw`` the submitter takes it back;
- ``POST /api/research/strategy-specs/{record_id}/retry``    start a run again that failed without a result;
- ``GET  /api/research/model-experiments`` and the same six routes under it: model experiments (several factors
  combined into one score by a whitelisted model, walk-forward);
- ``GET  /api/research/mining-runs`` and the same six routes under it: factor mining runs (a bounded random search
  over the expression language with a placebo; at most one a data quarter).

A hypothesis record is a note and is never edited. A run-once object is exploration evidence: its checks read no
return, its run happens in a child process after the owner typed the record id again and a name, and it counts
as an exploration trial. Nothing here preregisters, qualifies, certifies or authorizes anything, and nothing here
reaches the trader.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from sigforge.api.workspace import workspace_data_dir
from sigforge.application import gianluca_wave_service as gws
from sigforge.application import research_authoring as ra
from sigforge.application import research_diagnostics_view as rdv
from sigforge.application import research_hypotheses as rh
from sigforge.application import research_hypothesis_assist as rha
from sigforge.application import strategy_interview as siv
from sigforge.application.research_records import RecordError

router = APIRouter(prefix="/api", tags=["frontend-bridge-research-authoring"])


def _data(request: Request) -> Path:
    return workspace_data_dir(request) or Path("data")


def _refused(exc: RecordError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail={"code": exc.code, "message": str(exc), "report": exc.report})


class HypothesisBody(BaseModel):
    kind: str = Field(description="factor or strategy")
    statement: str = Field(description="what is believed")
    mechanism: str = Field(description="why it would hold")
    direction: str = Field(description="a factor: long, short or unspecified; a strategy: both, long_only, "
                                       "short_only or unspecified")
    literature: list[str] = Field(default_factory=list, description="literature registry ids; may be empty")
    other_sources: list[dict[str, Any]] = Field(default_factory=list, description="sources that are not registry "
                                                "papers: {note, url?} each, at most five")
    data_families: list[str] = Field(description="price, funding, derivative_metrics")
    frequency: str = Field(description="how often the idea trades: weekly, daily or intraday")
    shape: str = Field(description="what it decides on: cross_section, single_asset_timing or event")
    extra_data: list[str] = Field(default_factory=list, description="data beyond the research stores: intraday_bars, "
                                             "order_book, classification_or_fundamentals, other")
    falsification: str = Field(description="which result refutes it")
    plan: list[str] = Field(default_factory=list, description="validation paths in order, among those the idea's "
                                        "frequency, shape and data allow; empty when none can take it")
    supersedes: str | None = Field(default=None, description="the record this one replaces")
    created_by: str
    source: str = Field(default="human", description="human or ai")


class HypothesisDropBody(BaseModel):
    by: str = Field(description="who gives the idea up")
    reason: str


class HypothesisAssistBody(BaseModel):
    idea_text: str = Field(min_length=1, max_length=12000, description="free-text strategy or factor idea")
    locale: str = Field(default="zh", description="zh or en")


@router.post("/research/hypotheses/assist")
async def bridge_hypothesis_assist(request: Request, body: HypothesisAssistBody) -> dict[str, Any]:
    """Parse a raw strategy or factor idea into hypothesis form fields, gap checks, and next-step draft."""
    return await rha.assist_hypothesis(_data(request), body.idea_text, locale=body.locale)


@router.get("/research/hypotheses")
async def bridge_hypotheses(request: Request) -> dict[str, Any]:
    """Hypothesis records (newest first), their links, and the choices of the form."""
    return await run_in_threadpool(rh.hypothesis_view, _data(request))


@router.post("/research/hypotheses")
async def bridge_hypothesis_record(request: Request, body: HypothesisBody) -> dict[str, Any]:
    """Write one hypothesis record. Nothing is read from the data and no trial is spent."""
    try:
        return {"hypothesis": await run_in_threadpool(rh.record_hypothesis, _data(request), body.model_dump())}
    except RecordError as exc:
        raise _refused(exc) from exc


@router.post("/research/hypotheses/{hypothesis_id}/drop")
async def bridge_hypothesis_drop(request: Request, hypothesis_id: str, body: HypothesisDropBody) -> dict[str, Any]:
    """Give a hypothesis up; the record and everything linked to it stay."""
    try:
        return await run_in_threadpool(rh.drop_hypothesis, _data(request), hypothesis_id, by=body.by,
                                       reason=body.reason)
    except RecordError as exc:
        raise _refused(exc) from exc


@router.delete("/research/hypotheses/{hypothesis_id}")
async def bridge_hypothesis_delete(request: Request, hypothesis_id: str) -> dict[str, Any]:
    """Delete an unlinked hypothesis record after confirmation."""
    try:
        return await run_in_threadpool(rh.delete_hypothesis, _data(request), hypothesis_id)
    except RecordError as exc:
        raise _refused(exc) from exc


# --- run-once objects ---------------------------------------------------------------------------------------------

class DecisionBody(BaseModel):
    confirm: str = Field(description="the record id typed again by the owner")
    approved_by: str = Field(description="the name of the owner, recorded with the decision")
    note: str = ""


class WithdrawBody(BaseModel):
    by: str = Field(description="who withdraws the proposal")
    note: str = ""


class DeleteRecordBody(BaseModel):
    by: str = ""


class InterviewTurn(BaseModel):
    role: str = Field(description="user or assistant")
    content: str = Field(min_length=1, max_length=4000)


class StrategyInterviewBody(BaseModel):
    messages: list[InterviewTurn] = Field(min_length=1, max_length=16)
    locale: str = Field(default="zh", description="zh or en")


@router.post("/research/strategy-interview")
async def bridge_strategy_interview(request: Request, body: StrategyInterviewBody) -> dict[str, Any]:
    """Ask for the next missing weekly-spec field, or return a draft. Writes nothing and authorizes no order."""
    turns = [turn.model_dump() for turn in body.messages if turn.role in ("user", "assistant")]
    if not any(turn["role"] == "user" for turn in turns):
        raise HTTPException(status_code=422, detail={"code": "INTERVIEW", "message": "a user message is required"})
    return await siv.interview(_data(request), turns, locale=body.locale)


class StrategySpecBody(BaseModel):
    name: str
    universe: str = Field(description="u100 or index20")
    symbols: list[str] | None = Field(default=None, description="optional subset of symbols within the selected universe")
    signal: dict[str, Any] | None = Field(default=None, description="{source: panel_factor, factor} or {source: "
                                                                    "model_experiment, record_id}; none for trend_sign")
    rule: dict[str, Any] = Field(description="{kind: quantile_long_short | count_long_short | trend_sign, ...}")
    start: str
    end: str
    hypothesis_id: str | None = None
    submitted_by: str = ""
    dry_run: bool = Field(default=False, description="check only: nothing is saved")


def _authoring_payload(body: BaseModel) -> dict[str, Any]:
    """Serialize a proposal without changing the existing field defaults.

    ``research_clock`` is included only when the client set it. Pydantic still emits
    the default ``None``, and ``check_spec`` treats a present key as an explicit clock.
    """
    payload = body.model_dump(exclude={"dry_run"})
    if "research_clock" not in body.model_fields_set:
        payload.pop("research_clock", None)
    return payload


async def _propose(request: Request, kind: str, body: BaseModel) -> dict[str, Any]:
    payload = _authoring_payload(body)
    try:
        if getattr(body, "dry_run", False):
            return {"dry_run": True, "report": await run_in_threadpool(ra.check, kind, _data(request), payload)}
        return {"dry_run": False, "record": await run_in_threadpool(ra.submit, kind, _data(request), payload)}
    except RecordError as exc:
        raise _refused(exc) from exc


async def _owner(request: Request, kind: str, record_id: str, body: DecisionBody, fn) -> dict[str, Any]:
    extra = {} if fn is ra.retry else {"note": body.note}
    try:
        return await run_in_threadpool(fn, kind, _data(request), record_id, confirm=body.confirm,
                                       approved_by=body.approved_by, **extra)
    except RecordError as exc:
        raise _refused(exc) from exc


async def _detail(request: Request, kind: str, record_id: str) -> dict[str, Any]:
    try:
        return await run_in_threadpool(ra.detail, kind, _data(request), record_id)
    except RecordError as exc:
        raise _refused(exc) from exc


async def _withdraw(request: Request, kind: str, record_id: str, body: WithdrawBody) -> dict[str, Any]:
    try:
        return await run_in_threadpool(ra.withdraw, kind, _data(request), record_id, by=body.by, note=body.note)
    except RecordError as exc:
        raise _refused(exc) from exc


@router.get("/research/strategy-specs")
async def bridge_strategy_specs(request: Request) -> dict[str, Any]:
    """Strategy specs (newest first) with their run state and summary, the form choices, the budget, the cost."""
    return await run_in_threadpool(ra.view, "strategy_spec", _data(request))


@router.get("/research/strategy-specs/{record_id}")
async def bridge_strategy_spec(request: Request, record_id: str) -> dict[str, Any]:
    """One strategy spec with its full result (weekly rows) and the tail of its run log."""
    return await _detail(request, "strategy_spec", record_id)


@router.post("/research/strategy-specs")
async def bridge_strategy_spec_propose(request: Request, body: StrategySpecBody) -> dict[str, Any]:
    """Check a strategy spec (``dry_run``) or check and propose it. The checks never read a return."""
    return await _propose(request, "strategy_spec", body)


@router.post("/research/strategy-specs/{record_id}/approve")
async def bridge_strategy_spec_approve(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner approval: the one exploration backtest of the spec starts in a child process."""
    return await _owner(request, "strategy_spec", record_id, body, ra.approve)


@router.post("/research/strategy-specs/{record_id}/decline")
async def bridge_strategy_spec_decline(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner refusal of a proposed spec (recorded; nothing runs)."""
    return await _owner(request, "strategy_spec", record_id, body, ra.decline)


@router.post("/research/strategy-specs/{record_id}/withdraw")
async def bridge_strategy_spec_withdraw(request: Request, record_id: str, body: WithdrawBody) -> dict[str, Any]:
    """The submitter takes a proposed spec back (recorded)."""
    return await _withdraw(request, "strategy_spec", record_id, body)


@router.post("/research/strategy-specs/{record_id}/retry")
async def bridge_strategy_spec_retry(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner starts a run again that failed without writing a result. A run with a result never runs twice."""
    return await _owner(request, "strategy_spec", record_id, body, ra.retry)


class IntradaySpecBody(BaseModel):
    name: str
    symbol: str = Field(description="symbol present in minute_klines.db or timeframe_klines.db, e.g. BTCUSDT")
    strategy_id: str = Field(
        description="generic_strategy | divergence_reversal | configurable_ta_rule | ma_crossover_intraday"
    )
    exec_timeframe_minutes: int = Field(default=5, description="execution bar minutes: 1, 5, 15, 60, 240")
    start: str = Field(description="YYYY-MM-DD")
    end: str = Field(description="YYYY-MM-DD")
    params: dict[str, Any] = Field(default_factory=dict)
    instrument: dict[str, Any] = Field(default_factory=dict)
    risk: dict[str, Any] = Field(default_factory=dict)
    hypothesis_id: str | None = None
    submitted_by: str = ""
    dry_run: bool = Field(default=False, description="check only: nothing is saved")
    strict_confirm: bool = Field(
        default=False,
        description="when True, enforces explicit parameter presence and human confirmation snapshot",
    )
    confirmation: dict[str, Any] | None = Field(
        default=None,
        description="explicit human confirmation snapshot for manual and recommended parameters",
    )
    research_clock: str | None = Field(
        default=None,
        description="omit this field to keep the legacy spec; the only admitted value is phase2_single_contract",
    )


class HydrateKlinesBody(BaseModel):
    symbol: str = Field(min_length=3, max_length=30, description="Binance USDT perpetual symbol, e.g. SOLUSDT")
    timeframe_minutes: int = Field(default=15, description="1 (minute_klines.db) or 15, 60, 240 (timeframe_klines.db)")
    lookback_days: int = Field(default=180, ge=14, le=1095)
    force_refresh: bool = Field(
        default=False,
        description="re-download existing periods to backfill columns such as taker_buy_volume",
    )


class ArchiveBody(BaseModel):
    archived: bool = Field(default=True)
    by: str = Field(default="")
    note: str = Field(default="")


@router.get("/research/intraday-specs/binance-symbols")
async def bridge_intraday_binance_symbols(
    request: Request,
    refresh: bool = Query(default=False, description="bypass 10-minute exchangeInfo cache"),
) -> dict[str, Any]:
    """List active Binance USDT-M perpetual contracts merged with local kline coverage status."""
    from sigforge.layer7_evolution.research.intraday_backtest_job import available_symbol_coverages
    from sigforge.layer7_evolution.research.intraday_param_catalog import fetch_binance_usdt_perp_symbols

    def _load() -> dict[str, Any]:
        contracts, source = fetch_binance_usdt_perp_symbols(force=refresh)
        coverages = available_symbol_coverages(_data(request))
        merged: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in contracts:
            sym = str(item["symbol"]).upper()
            seen.add(sym)
            cov = coverages.get(sym)
            caps = cov.get("capabilities") if isinstance(cov, dict) else None
            merged.append({
                **item,
                "hydrated": bool(cov),
                "has_taker_buy_volume": bool(caps.get("has_taker_buy_volume")) if isinstance(caps, dict) else False,
                "local_start": cov.get("start") if isinstance(cov, dict) else None,
                "local_end": cov.get("end") if isinstance(cov, dict) else None,
                "local_sources": list(cov.get("sources") or []) if isinstance(cov, dict) else [],
            })
        for sym, cov in sorted(coverages.items()):
            if sym in seen:
                continue
            prof = cov.get("instrument_profile") or {}
            caps = cov.get("capabilities") or {}
            merged.append({
                "symbol": sym,
                "base_asset": sym[:-4] if sym.endswith("USDT") else sym,
                "quote_asset": "USDT" if sym.endswith("USDT") else "",
                "tick_size": prof.get("tick_size"),
                "point_value": prof.get("point_value") or 1.0,
                "qty_step": prof.get("qty_step"),
                "min_qty": prof.get("min_qty"),
                "min_notional": 5.0,
                "onboard_date": None,
                "hydrated": True,
                "has_taker_buy_volume": bool(caps.get("has_taker_buy_volume")),
                "local_start": cov.get("start"),
                "local_end": cov.get("end"),
                "local_sources": list(cov.get("sources") or []),
            })
        # Put already-hydrated contracts first, then alphabetical
        merged.sort(key=lambda r: (0 if r["hydrated"] else 1, r["symbol"]))
        return {"source": source, "count": len(merged), "symbols": merged}

    return await run_in_threadpool(_load)


@router.post("/research/intraday-specs/hydrate-klines")
async def bridge_intraday_hydrate_klines(request: Request, body: HydrateKlinesBody) -> dict[str, Any]:
    """Download SHA-256 verified 1m or native >=15m OHLCV bars for any Binance USDT perpetual."""
    from sigforge.application.target_discovery.minute_hydration import hydrate_symbol_minute_klines
    from sigforge.layer1_data.sources.vision_timeframe_klines import TF_INTERVALS, hydrate_symbol_timeframe_klines

    sym = body.symbol.strip().upper()
    tf = int(body.timeframe_minutes)
    if tf == 1:
        res = await run_in_threadpool(
            hydrate_symbol_minute_klines,
            sym,
            data_dir=_data(request),
            lookback_days=body.lookback_days,
            force_refresh=body.force_refresh,
        )
        return {"ok": True, "bar_source": "1m", **res}
    if tf in TF_INTERVALS:
        res = await run_in_threadpool(
            hydrate_symbol_timeframe_klines,
            sym,
            tf,
            data_dir=_data(request),
            lookback_days=body.lookback_days,
            force_refresh=body.force_refresh,
        )
        return {"ok": True, "bar_source": TF_INTERVALS[tf], **res}
    raise HTTPException(
        status_code=422,
        detail={"code": "TIMEFRAME", "message": "timeframe_minutes must be 1, 15, 60, or 240"},
    )


@router.post("/research/intraday-specs/{record_id}/archive")
async def bridge_intraday_spec_archive(request: Request, record_id: str, body: ArchiveBody) -> dict[str, Any]:
    """Toggle UI archive visibility on an intraday spec without modifying exploration ledger records."""
    try:
        return await run_in_threadpool(
            ra.archive,
            "intraday_spec",
            _data(request),
            record_id,
            archived=body.archived,
            by=body.by,
            note=body.note,
        )
    except RecordError as exc:
        raise _refused(exc) from exc


@router.get("/research/intraday-specs")
async def bridge_intraday_specs(request: Request) -> dict[str, Any]:
    """Intraday strategy specs (newest first) with their run state, available symbols/strategies, and budget."""
    return await run_in_threadpool(ra.view, "intraday_spec", _data(request))


@router.get("/research/intraday-specs/{record_id}")
async def bridge_intraday_spec(request: Request, record_id: str) -> dict[str, Any]:
    """One intraday strategy spec with full summary, equity curve, trades preview, and run log tail."""
    return await _detail(request, "intraday_spec", record_id)


@router.post("/research/intraday-specs")
async def bridge_intraday_spec_propose(request: Request, body: IntradaySpecBody) -> dict[str, Any]:
    """Check an intraday strategy spec (``dry_run``) or check and propose it."""
    return await _propose(request, "intraday_spec", body)


@router.post("/research/intraday-specs/{record_id}/approve")
async def bridge_intraday_spec_approve(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner approval: starts the exploratory intraday backtest in a child process."""
    return await _owner(request, "intraday_spec", record_id, body, ra.approve)


@router.post("/research/intraday-specs/{record_id}/decline")
async def bridge_intraday_spec_decline(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner refusal of a proposed intraday spec (recorded; nothing runs)."""
    return await _owner(request, "intraday_spec", record_id, body, ra.decline)


@router.post("/research/intraday-specs/{record_id}/withdraw")
async def bridge_intraday_spec_withdraw(request: Request, record_id: str, body: WithdrawBody) -> dict[str, Any]:
    """Submitter withdraws a proposed intraday spec."""
    return await _withdraw(request, "intraday_spec", record_id, body)


@router.post("/research/intraday-specs/{record_id}/retry")
async def bridge_intraday_spec_retry(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner retries an intraday run that failed without writing a result."""
    return await _owner(request, "intraday_spec", record_id, body, ra.retry)


class ModelExperimentBody(BaseModel):
    name: str
    features: dict[str, list[str]] = Field(description="{panel: [...], funding: [...], from_closes: [...], "
                                                       "feature_sets: [...]}")
    model: dict[str, Any] = Field(description="{family: ridge, alpha} or {family: gbm, n_estimators, learning_rate, "
                                              "max_depth, min_child_samples}")
    seed: int = 0
    per_leg: int = 10
    oos_end: str | None = Field(default=None, description="defaults to the last Monday whose week is complete")
    hypothesis_id: str | None = None
    submitted_by: str = ""
    dry_run: bool = Field(default=False, description="check only: nothing is saved")


@router.get("/research/model-experiments")
async def bridge_model_experiment_runs(request: Request) -> dict[str, Any]:
    """Model experiments (newest first) with their run state and summary, the form choices, the budget, the cost."""
    return await run_in_threadpool(ra.view, "model_experiment", _data(request))


@router.get("/research/model-experiments/{record_id}")
async def bridge_model_experiment_run(request: Request, record_id: str) -> dict[str, Any]:
    """One model experiment with its full result and the tail of its run log."""
    return await _detail(request, "model_experiment", record_id)


@router.post("/research/model-experiments")
async def bridge_model_experiment_propose(request: Request, body: ModelExperimentBody) -> dict[str, Any]:
    """Check a model experiment (``dry_run``) or check and propose it. The checks never read a return."""
    return await _propose(request, "model_experiment", body)


@router.post("/research/model-experiments/{record_id}/approve")
async def bridge_model_experiment_approve(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner approval: the one walk-forward training of the experiment starts in a child process."""
    return await _owner(request, "model_experiment", record_id, body, ra.approve)


@router.post("/research/model-experiments/{record_id}/decline")
async def bridge_model_experiment_decline(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner refusal of a proposed model experiment (recorded; nothing runs)."""
    return await _owner(request, "model_experiment", record_id, body, ra.decline)


@router.post("/research/model-experiments/{record_id}/withdraw")
async def bridge_model_experiment_withdraw(request: Request, record_id: str, body: WithdrawBody) -> dict[str, Any]:
    """The submitter takes a proposed model experiment back (recorded)."""
    return await _withdraw(request, "model_experiment", record_id, body)


@router.post("/research/model-experiments/{record_id}/retry")
async def bridge_model_experiment_retry(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner starts a training again that failed without writing a result."""
    return await _owner(request, "model_experiment", record_id, body, ra.retry)


@router.post("/research/model-experiments/{record_id}/delete")
async def bridge_model_experiment_delete(
    request: Request, record_id: str, body: DeleteRecordBody | None = None
) -> dict[str, Any]:
    """Delete a non-running model experiment record."""
    try:
        return await run_in_threadpool(
            ra.delete_record, "model_experiment", _data(request), record_id, by=(body.by if body else "")
        )
    except RecordError as exc:
        raise _refused(exc) from exc


class MiningRunBody(BaseModel):
    name: str
    budget: int = Field(description="how many expressions are drawn and scored: 50, 100 or 200")
    seed: int = 0
    placebo_repeats: int = 20
    searcher: str = Field(default="random", description="random | genetic | llm_guided")
    generations: int | None = Field(default=None, description="GP evolution generations (2..8)")
    prompt: str = Field(default="", description="optional research theme for llm_guided mining")
    hypothesis_id: str | None = None
    submitted_by: str = ""
    dry_run: bool = Field(default=False, description="check only: nothing is saved")


@router.get("/research/mining-runs")
async def bridge_mining_runs(request: Request) -> dict[str, Any]:
    """Factor mining runs (newest first) with their run state and summary, the fixed protocol, the budget, the cost."""
    return await run_in_threadpool(ra.view, "mining_run", _data(request))


@router.get("/research/mining-runs/{record_id}")
async def bridge_mining_run(request: Request, record_id: str) -> dict[str, Any]:
    """One mining run with its evidence package and the tail of its run log."""
    return await _detail(request, "mining_run", record_id)


@router.post("/research/mining-runs")
async def bridge_mining_run_propose(request: Request, body: MiningRunBody) -> dict[str, Any]:
    """Check a mining protocol (``dry_run``) or check and propose it. The checks never read a return."""
    return await _propose(request, "mining_run", body)


@router.post("/research/mining-runs/{record_id}/approve")
async def bridge_mining_run_approve(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner approval: the one search of the protocol starts in a child process (at most one a data quarter)."""
    return await _owner(request, "mining_run", record_id, body, ra.approve)


@router.post("/research/mining-runs/{record_id}/decline")
async def bridge_mining_run_decline(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner refusal of a proposed mining run (recorded; nothing runs)."""
    return await _owner(request, "mining_run", record_id, body, ra.decline)


@router.post("/research/mining-runs/{record_id}/withdraw")
async def bridge_mining_run_withdraw(request: Request, record_id: str, body: WithdrawBody) -> dict[str, Any]:
    """The submitter takes a proposed mining run back (recorded)."""
    return await _withdraw(request, "mining_run", record_id, body)


@router.post("/research/mining-runs/{record_id}/retry")
async def bridge_mining_run_retry(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner starts a search again that failed without writing a result."""
    return await _owner(request, "mining_run", record_id, body, ra.retry)


class HoldoutTestBody(BaseModel):
    name: str
    target_kind: str = Field(description="intraday_spec | strategy_spec")
    target_record_id: str = Field(description="record id of the exploratory spec to verify on holdout")
    symbol: str | None = Field(default=None, description="optional unseen Crypto Top 20 symbol for intraday_spec holdout")
    start: str = Field(description="YYYY-MM-DD holdout window start")
    end: str = Field(description="YYYY-MM-DD holdout window end")
    isolation_mode: str = Field(default="forward_clean", description="forward_clean | strict_clean")
    min_trades: int = Field(default=5, ge=1, le=500)
    min_weeks: int = Field(default=4, ge=2, le=260)
    hypothesis_id: str | None = None
    submitted_by: str = ""
    dry_run: bool = Field(default=False, description="check non-contamination only: nothing is saved")


@router.get("/research/holdout-tests")
async def bridge_holdout_tests(request: Request) -> dict[str, Any]:
    """One-shot holdout verification runs (newest first), eligible targets, clean checks, and budget."""
    return await run_in_threadpool(ra.view, "holdout_test", _data(request))


@router.get("/research/holdout-tests/{record_id}")
async def bridge_holdout_test(request: Request, record_id: str) -> dict[str, Any]:
    """One holdout verification record with its full result and the tail of its log."""
    return await _detail(request, "holdout_test", record_id)


@router.post("/research/holdout-tests")
async def bridge_holdout_test_propose(request: Request, body: HoldoutTestBody) -> dict[str, Any]:
    """Check non-contamination (``dry_run``) or propose a one-shot holdout verification test."""
    return await _propose(request, "holdout_test", body)


@router.post("/research/holdout-tests/{record_id}/approve")
async def bridge_holdout_test_approve(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner approval: locks the spec and executes the one-shot holdout verification in a child process."""
    return await _owner(request, "holdout_test", record_id, body, ra.approve)


@router.post("/research/holdout-tests/{record_id}/decline")
async def bridge_holdout_test_decline(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner refusal of a proposed holdout test."""
    return await _owner(request, "holdout_test", record_id, body, ra.decline)


@router.post("/research/holdout-tests/{record_id}/withdraw")
async def bridge_holdout_test_withdraw(request: Request, record_id: str, body: WithdrawBody) -> dict[str, Any]:
    """Submitter withdraws a proposed holdout test."""
    return await _withdraw(request, "holdout_test", record_id, body)


@router.post("/research/holdout-tests/{record_id}/retry")
async def bridge_holdout_test_retry(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner retries a holdout verification run that failed without writing a result."""
    return await _owner(request, "holdout_test", record_id, body, ra.retry)


class DeepSequenceBody(BaseModel):
    name: str
    symbol: str = Field(description="symbol present in minute_klines.db or timeframe_klines.db")
    timeframe_minutes: int = Field(default=15, description="5, 15, 60, 240")
    start: str = Field(description="YYYY-MM-DD")
    end: str = Field(description="YYYY-MM-DD")
    architecture: str = Field(default="gru", description="gru | lstm | tcn")
    seq_len: int = Field(default=32)
    horizon_bars: int = Field(default=3)
    hidden_dim: int = Field(default=32)
    num_layers: int = Field(default=1)
    n_folds: int = Field(default=4)
    epochs: int = Field(default=15)
    dropout: float = Field(default=0.1)
    lr: float = Field(default=0.001)
    seed: int = Field(default=0)
    hypothesis_id: str | None = None
    submitted_by: str = ""
    dry_run: bool = Field(default=False, description="check only: nothing is saved")


@router.get("/research/deep-sequences")
async def bridge_deep_sequences(request: Request) -> dict[str, Any]:
    """Single-asset intraday PyTorch deep sequence experiments (newest first), form choices, budget, and cost."""
    return await run_in_threadpool(ra.view, "deep_sequence", _data(request))


@router.get("/research/deep-sequences/{record_id}")
async def bridge_deep_sequence(request: Request, record_id: str) -> dict[str, Any]:
    """One deep sequence model run with full OOS metrics, fold table, curves, and log tail."""
    return await _detail(request, "deep_sequence", record_id)


@router.post("/research/deep-sequences")
async def bridge_deep_sequence_propose(request: Request, body: DeepSequenceBody) -> dict[str, Any]:
    """Check a sequence experiment spec (``dry_run``) or check and propose it."""
    return await _propose(request, "deep_sequence", body)


@router.post("/research/deep-sequences/{record_id}/approve")
async def bridge_deep_sequence_approve(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner approval: starts PyTorch purged walk-forward training in an isolated child process."""
    return await _owner(request, "deep_sequence", record_id, body, ra.approve)


@router.post("/research/deep-sequences/{record_id}/decline")
async def bridge_deep_sequence_decline(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner refusal of a proposed deep sequence experiment."""
    return await _owner(request, "deep_sequence", record_id, body, ra.decline)


@router.post("/research/deep-sequences/{record_id}/withdraw")
async def bridge_deep_sequence_withdraw(request: Request, record_id: str, body: WithdrawBody) -> dict[str, Any]:
    """Submitter withdraws a proposed deep sequence experiment."""
    return await _withdraw(request, "deep_sequence", record_id, body)


@router.post("/research/deep-sequences/{record_id}/retry")
async def bridge_deep_sequence_retry(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner retries a failed deep sequence run without an existing result."""
    return await _owner(request, "deep_sequence", record_id, body, ra.retry)


class StatArbPortfolioBody(BaseModel):
    name: str
    mode: str = Field(default="rolling_walk_forward", description="rolling_walk_forward | static_warmup")
    start: str = Field(description="YYYY-MM-DD")
    end: str = Field(description="YYYY-MM-DD")
    symbols: list[str] | None = Field(default=None, description="optional explicit list of 2..25 perpetual symbols")
    universe_top_n: int = Field(default=15, ge=2, le=25)
    train_window: int = Field(default=180, ge=30, le=1000)
    test_window: int = Field(default=60, ge=5, le=365)
    max_pairs: int = Field(default=5, ge=1, le=15)
    max_half_life: float = Field(default=30.0, gt=0.0, le=365.0)
    zscore_window: int = Field(default=20, ge=5, le=200)
    entry_z: float = Field(default=2.0, gt=0.0, le=10.0)
    exit_z: float = Field(default=0.5, ge=0.0, le=5.0)
    stop_z: float = Field(default=3.5, gt=0.0, le=20.0)
    breakdown_adf_window: int = Field(default=60, ge=20, le=365)
    breakdown_check_every: int = Field(default=5, ge=0, le=60)
    breakdown_significance: str = Field(default="10%", description="5% | 10%")
    cooldown_bars: int = Field(default=10, ge=0, le=120)
    use_log_prices: bool = Field(default=True)
    allocation_method: str = Field(default="inverse_vol", description="inverse_vol | equal_weight")
    max_weight_per_pair: float = Field(default=0.5, gt=0.0, le=1.0)
    cost_bps_per_side: float = Field(default=8.5, ge=0.0, le=200.0)
    seed: int = Field(default=0)
    hypothesis_id: str | None = None
    submitted_by: str = ""
    dry_run: bool = Field(default=False, description="check only: nothing is saved")


@router.get("/research/stat-arb-portfolios")
async def bridge_stat_arb_portfolios(request: Request) -> dict[str, Any]:
    """StatArb portfolio specs (newest first) with run state, form choices, budget, and trial cost."""
    return await run_in_threadpool(ra.view, "stat_arb_portfolio", _data(request))


@router.get("/research/stat-arb-portfolios/{record_id}")
async def bridge_stat_arb_portfolio(request: Request, record_id: str) -> dict[str, Any]:
    """One StatArb portfolio spec with full result, rolling windows, data hygiene, and log tail."""
    return await _detail(request, "stat_arb_portfolio", record_id)


@router.post("/research/stat-arb-portfolios")
async def bridge_stat_arb_portfolio_propose(request: Request, body: StatArbPortfolioBody) -> dict[str, Any]:
    """Check a StatArb portfolio spec (``dry_run``) or propose it (never reads returns)."""
    return await _propose(request, "stat_arb_portfolio", body)


@router.post("/research/stat-arb-portfolios/{record_id}/approve")
async def bridge_stat_arb_portfolio_approve(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner approval: starts the one-shot offline StatArb portfolio run in a child process."""
    return await _owner(request, "stat_arb_portfolio", record_id, body, ra.approve)


@router.post("/research/stat-arb-portfolios/{record_id}/decline")
async def bridge_stat_arb_portfolio_decline(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner refusal of a proposed StatArb portfolio spec."""
    return await _owner(request, "stat_arb_portfolio", record_id, body, ra.decline)


@router.post("/research/stat-arb-portfolios/{record_id}/withdraw")
async def bridge_stat_arb_portfolio_withdraw(request: Request, record_id: str, body: WithdrawBody) -> dict[str, Any]:
    """Submitter withdraws a proposed StatArb portfolio spec."""
    return await _withdraw(request, "stat_arb_portfolio", record_id, body)


@router.post("/research/stat-arb-portfolios/{record_id}/retry")
async def bridge_stat_arb_portfolio_retry(request: Request, record_id: str, body: DecisionBody) -> dict[str, Any]:
    """Owner retries a failed StatArb portfolio run that wrote no result."""
    return await _owner(request, "stat_arb_portfolio", record_id, body, ra.retry)


# --- read-only research diagnostics & benchmarks ------------------------------------------------------------------


class CsMaptPairBody(BaseModel):
    name: str
    submitted_by: str
    hypothesis_id: str | None = None
    mode: str = "L3"
    dry_run: bool = False


class CsMaptL1Body(BaseModel):
    name: str
    submitted_by: str
    hypothesis_id: str | None = None
    mode: str = "L1"
    dry_run: bool = False


class CsMaptOwnerBody(DecisionBody):
    spec_sha256: str = Field(pattern="^[a-f0-9]{64}$")


@router.get("/research/cs-mapt/readiness")
def cs_mapt_readiness():
    """Read-only status of the 17 pair bindings and L1/L2/L3 mode readiness."""
    from sigforge.application.cs_mapt_preflight import inspect_cs_mapt_readiness

    try:
        return inspect_cs_mapt_readiness()
    except (OSError, ValueError):
        raise HTTPException(503, detail={"code": "CS_MAPT_READINESS_UNAVAILABLE"}) from None


@router.get("/research/cs-mapt/l1")
async def cs_mapt_l1_list(request: Request):
    return await run_in_threadpool(ra.view, "cs_mapt_l1", _data(request))


@router.get("/research/cs-mapt/l1/{record_id}")
async def cs_mapt_l1_detail(request: Request, record_id: str):
    return await _detail(request, "cs_mapt_l1", record_id)


@router.post("/research/cs-mapt/l1")
async def cs_mapt_l1_proposal(request: Request, body: CsMaptL1Body):
    return await _propose(request, "cs_mapt_l1", body)


@router.post("/research/cs-mapt/l1/{record_id}/approve")
async def cs_mapt_l1_approve(request: Request, record_id: str, body: CsMaptOwnerBody):
    try:
        return await run_in_threadpool(ra.approve, "cs_mapt_l1", _data(request), record_id,
                                       confirm=body.confirm, approved_by=body.approved_by,
                                       spec_confirmation=body.spec_sha256, note=body.note)
    except RecordError as exc:
        raise _refused(exc) from exc


@router.post("/research/cs-mapt/l1/{record_id}/decline")
async def cs_mapt_l1_decline(request: Request, record_id: str, body: DecisionBody):
    return await _owner(request, "cs_mapt_l1", record_id, body, ra.decline)


@router.post("/research/cs-mapt/l1/{record_id}/withdraw")
async def cs_mapt_l1_withdraw(request: Request, record_id: str, body: WithdrawBody):
    return await _withdraw(request, "cs_mapt_l1", record_id, body)


@router.get("/research/cs-mapt/pairs")
async def cs_mapt_pairs(request: Request):
    return await run_in_threadpool(ra.view, "cs_mapt_pair", _data(request))


@router.get("/research/cs-mapt/pairs/{record_id}")
async def cs_mapt_pair_detail(request: Request, record_id: str):
    return await _detail(request, "cs_mapt_pair", record_id)


@router.post("/research/cs-mapt/pairs")
async def cs_mapt_pair_proposal(request: Request, body: CsMaptPairBody):
    return await _propose(request, "cs_mapt_pair", body)


@router.post("/research/cs-mapt/pairs/{record_id}/approve")
async def cs_mapt_pair_approve(request: Request, record_id: str, body: CsMaptOwnerBody):
    try:
        return await run_in_threadpool(ra.approve, "cs_mapt_pair", _data(request), record_id,
                                       confirm=body.confirm, approved_by=body.approved_by,
                                       spec_confirmation=body.spec_sha256, note=body.note)
    except RecordError as exc:
        raise _refused(exc) from exc


@router.post("/research/cs-mapt/pairs/{record_id}/decline")
async def cs_mapt_pair_decline(request: Request, record_id: str, body: DecisionBody):
    return await _owner(request, "cs_mapt_pair", record_id, body, ra.decline)


@router.post("/research/cs-mapt/pairs/{record_id}/withdraw")
async def cs_mapt_pair_withdraw(request: Request, record_id: str, body: WithdrawBody):
    return await _withdraw(request, "cs_mapt_pair", record_id, body)


@router.get("/research/cs-mapt/first-pair")
def cs_mapt_first_pair():
    """Status and fingerprint of the registered draft, without a run action."""
    from sigforge.application.cs_mapt_preflight import check_registered_pair

    try:
        return check_registered_pair()
    except (OSError, ValueError):
        raise HTTPException(503, detail={"code": "PAIR_PROPOSAL_UNAVAILABLE"}) from None


@router.get("/research/diagnostics/overview")
async def bridge_research_diagnostics_overview(request: Request) -> dict[str, Any]:
    """Read-only overview of Funding Diagnostics, CSCV PBO, Non-Frozen AI Benchmark, and StatArb capabilities."""
    return await run_in_threadpool(rdv.diagnostics_overview_view, _data(request))


@router.get("/research/diagnostics/pbo")
async def bridge_research_diagnostics_pbo(
    request: Request,
    record_ids: str = Query(default="", description="comma-separated exploratory record ids"),
    n_blocks: int = Query(default=8, ge=2, le=32),
) -> dict[str, Any]:
    """Read-only multi-config CSCV PBO diagnostic over completed exploratory runs."""
    ids = [part.strip() for part in record_ids.split(",") if part.strip()]
    return await run_in_threadpool(rdv.pbo_diagnostics_view, _data(request), record_ids=ids, n_blocks=n_blocks)


@router.get("/research/diagnostics/stat-arb/screen")
async def bridge_research_stat_arb_screen(
    request: Request,
    max_pairs: int = Query(default=5, ge=1, le=10),
    min_obs: int = Query(default=80, ge=20, le=1000),
    max_half_life: float = Query(default=30.0, gt=0.0, le=365.0),
    max_symbols: int = Query(default=15, ge=2, le=25),
    prefer_persisted: bool = Query(default=True),
) -> dict[str, Any]:
    """Read-only cointegration pair screening over local perp_daily.db closes (exploratory only)."""
    return await run_in_threadpool(
        rdv.stat_arb_screen_view,
        _data(request),
        max_pairs=max_pairs,
        min_obs=min_obs,
        max_half_life=max_half_life,
        max_symbols=max_symbols,
        prefer_persisted=prefer_persisted,
    )


# --- Gianluca Wave Expectancy interactive exploratory config & read-only backtest ---------------------------------

@router.get("/research/gianluca-wave/config")
async def bridge_gianluca_wave_config_get(request: Request) -> dict[str, Any]:
    """Read active saved/default Gianluca Wave Expectancy parameters, hard safety bounds, and risk notice."""
    return await run_in_threadpool(gws.get_config_view, _data(request))


@router.put("/research/gianluca-wave/config")
async def bridge_gianluca_wave_config_put(
    request: Request,
    body: gws.GianlucaWaveConfigModel,
) -> dict[str, Any]:
    """Validate and atomically persist Gianluca Wave Expectancy exploratory parameters (never authorizes orders)."""
    return await run_in_threadpool(gws.save_config, _data(request), body)


@router.post("/research/gianluca-wave/config/reset")
async def bridge_gianluca_wave_config_reset(request: Request) -> dict[str, Any]:
    """Reset Gianluca Wave Expectancy parameters back to factory YAML defaults."""
    return await run_in_threadpool(gws.reset_config, _data(request))


@router.post("/research/gianluca-wave/backtest")
async def bridge_gianluca_wave_backtest(
    request: Request,
    body: gws.GianlucaWaveBacktestRequest | None = None,
) -> dict[str, Any]:
    """Run one controlled read-only offline Gianluca Wave backtest (single-flight 409 lock, EXPLORATORY only)."""
    try:
        return await run_in_threadpool(gws.run_interactive_backtest, _data(request), body)
    except gws.BacktestInProgressError as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": "BACKTEST_IN_PROGRESS", "message": str(exc)},
        ) from exc
    except gws.BacktestDataError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": "DATA_UNAVAILABLE", "message": str(exc)},
        ) from exc


@router.get("/research/gianluca-wave/runs")
async def bridge_gianluca_wave_runs(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    """Read-only summary list of recent Gianluca Wave exploratory backtest runs."""
    return await run_in_threadpool(gws.list_runs, _data(request), limit=limit)
