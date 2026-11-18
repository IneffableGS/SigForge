"""Read model of the incubation strategies: spec, evidence, decision and where each stands (read-only).

A strategy is declared before it runs: a spec in ``config/research/incubation/`` (signal, book, costs, the rule
that decides), hashed into the evidence the one-shot script writes to ``data/research/incubation/``. This
module reads both and joins them with the signed scope by the ids the files declare:

- evidence -> spec: the evidence's ``spec`` path and ``spec_sha256`` (``spec_matches`` says whether the spec
  file still has that hash);
- strategy -> scope: a sleeve whose ``rule`` is the strategy id. Only the sleeve id and its environments are
  returned; tiers, equity and stops stay with ``GET /api/experimental/{env}/strategies`` (API key);
- strategy -> factors: the spec's ``rule.factor_id`` or its ``features`` lists, nothing inferred from names.

Evidence files differ by kind (a weekly series, trials, exit-rule variants, events); a field a file does not
have is ``None``. Nothing is recomputed, and a decision here is the one the script recorded.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from sigforge.application.experimental_live import SCOPE_PATH

REPO_ROOT = Path(__file__).resolve().parents[3]
SPEC_RELDIR = Path("config") / "research" / "incubation"
EVIDENCE_RELDIR = Path("research") / "incubation"
CONFIRMATORY_RELPATH = Path("docs") / "registries" / "confirmatory_tests.json"
STAT_KIND = "EXPLORATORY"
KIND_WEEKLY_BOOK, KIND_EVENT, KIND_MODEL, KIND_EXIT_RULE = "weekly_book", "event", "model", "exit_rule"

_SPEC_FIELDS = ("rule", "book", "book_spec", "universe", "features", "target", "walk_forward", "holdout", "statistics",
                "costs", "window", "prices", "rows", "events", "trade", "exit", "comparators", "stage", "evidence_kind",
                "evidence_status", "decision_rule", "expectation_rule", "one_shot", "status", "origin",
                "supersedes_trial_of")


def _read(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _sha256(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    except OSError:
        return None


def _specs(root: Path) -> list[tuple[str, dict[str, Any]]]:
    """(relative path, spec) of every declared strategy, in declaration order."""
    found = []
    for path in sorted((root / SPEC_RELDIR).glob("*.json")):
        spec = _read(path)
        if isinstance(spec, dict) and spec.get("strategy_id"):
            found.append((path.relative_to(root).as_posix(), spec))
    return sorted(found, key=lambda item: (str(item[1].get("declared_at") or ""), item[0]))


def _evidence(data_dir: Path) -> dict[str, tuple[str, dict[str, Any]]]:
    """Strategy id -> (file name, evidence)."""
    found: dict[str, tuple[str, dict[str, Any]]] = {}
    for path in sorted((data_dir / EVIDENCE_RELDIR).glob("*.json")):
        body = _read(path)
        if isinstance(body, dict) and body.get("strategy_id"):
            found[str(body["strategy_id"])] = (path.name, body)
    return found


def _kind(spec: Mapping[str, Any]) -> str:
    if spec.get("events"):
        return KIND_EVENT
    if spec.get("exit") or spec.get("variants"):
        return KIND_EXIT_RULE
    return KIND_MODEL if spec.get("features") else KIND_WEEKLY_BOOK


def _nature(spec: Mapping[str, Any]) -> str | None:
    if "holdout" in str(spec.get("stage") or "").lower():
        return "holdout"
    for key in ("evidence_kind", "evidence_status"):
        if str(spec.get(key) or "").lower().startswith("exploratory"):
            return "exploratory"
    return None


def _rule(spec: Mapping[str, Any]) -> Mapping[str, Any]:
    rule = spec.get("rule")
    return rule if isinstance(rule, Mapping) else {}


def _factor_ids(spec: Mapping[str, Any]) -> list[str]:
    ids: list[str] = []
    declared = _rule(spec).get("factor_id")
    if isinstance(declared, str):
        ids.append(declared)
    features = spec.get("features")
    if isinstance(features, Mapping):
        for key in ("panel", "funding"):
            ids += [f for f in features.get(key) or [] if isinstance(f, str)]
    return list(dict.fromkeys(ids))


def _signal(spec: Mapping[str, Any]) -> str | None:
    signal = _rule(spec).get("signal")
    if isinstance(signal, str):
        return signal
    events = spec.get("events")
    if isinstance(events, Mapping) and events.get("kinds"):
        return "exchange announcements: " + "; ".join(str(k) for k in events["kinds"])
    return None


def _results(evidence: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    """The per-trial (or per-variant) results of an evidence file."""
    for key in ("trials", "variants"):
        found = evidence.get(key)
        if isinstance(found, Mapping):
            return {str(k): v for k, v in found.items() if isinstance(v, Mapping)}
    return {}


def _headline(summary: Any, trial: str | None) -> dict[str, Any] | None:
    if not isinstance(summary, Mapping):
        return None
    if "mean_weekly" in summary:
        mean, stressed = summary.get("mean_weekly"), summary.get("mean_weekly_2x_cost")
    elif "mean_net" in summary:
        mean, stressed = summary.get("mean_net"), summary.get("mean_net_2x_cost")
    else:
        return None
    return {"trial": trial, "mean": mean, "mean_2x_cost": stressed,
            "sharpe_annualized": summary.get("sharpe_annualized"),
            "p_positive_2x_cost": summary.get("p_positive_2x_cost"), "mean_turnover": summary.get("mean_turnover")}


def _sample(summary: Any, evidence: Mapping[str, Any]) -> dict[str, Any] | None:
    if isinstance(summary, Mapping):
        if isinstance(summary.get("events"), int):
            return {"unit": "event", "n": summary["events"]}
        if isinstance(summary.get("weeks"), int):
            return {"unit": "week", "n": summary["weeks"]}
    return {"unit": "week", "n": evidence["weeks"]} if isinstance(evidence.get("weeks"), int) else None


def _lead_trial(evidence: Mapping[str, Any]) -> str | None:
    """The trial a row speaks for: the chosen one, else the first declared (the tradable form)."""
    results = evidence.get("trials")
    if not isinstance(results, Mapping) or not results:
        return None
    chosen = evidence.get("chosen_trial")
    return str(chosen) if chosen in results else str(next(iter(results)))


def _evidence_row(spec_path: str, file: str, evidence: Mapping[str, Any], spec: Mapping[str, Any],
                  root: Path) -> dict[str, Any]:
    recorded = evidence.get("spec_sha256")
    current = _sha256(root / spec_path)
    trial = _lead_trial(evidence)
    summary = evidence.get("summary") if isinstance(evidence.get("summary"), Mapping) else (
        _results(evidence).get(trial, {}).get("summary") if trial else None)
    decision = evidence.get("decision")
    return {
        "file": file, "evaluated_at": evidence.get("evaluated_at") or evidence.get("generated_at"),
        "nature": _nature(spec),
        "spec_matches": (recorded == current) if recorded and current else None,
        "sample": _sample(summary, evidence), "headline": _headline(summary, trial),
        "decision": decision if isinstance(decision, str) else None,
        "decision_rule": evidence.get("decision_rule") or spec.get("decision_rule"),
        "adopted": evidence.get("adopted"), "chosen_trial": evidence.get("chosen_trial"),
    }


def _scope_sleeves(root: Path) -> list[dict[str, Any]]:
    scope = _read(root / SCOPE_PATH)
    sleeves = scope.get("sleeves") if isinstance(scope, dict) else None
    return [{"sleeve_id": s.get("id"), "rule": s.get("rule"), "environments": list(s.get("environments") or [])}
            for s in sleeves or [] if isinstance(s, dict) and s.get("id") and s.get("rule")]


def _row(spec_path: str, spec: Mapping[str, Any], evidence: tuple[str, dict[str, Any]] | None,
         sleeves: Sequence[Mapping[str, Any]], root: Path) -> dict[str, Any]:
    strategy_id = str(spec["strategy_id"])
    sleeve = next((s for s in sleeves if s["rule"] == strategy_id), None)
    literature = spec.get("literature")
    return {
        "strategy_id": strategy_id, "name": spec.get("name"), "kind": _kind(spec),
        "declared_at": spec.get("declared_at"), "spec": spec_path, "spec_sha256": _sha256(root / spec_path),
        "literature": [str(p) for p in literature] if isinstance(literature, list) else [],
        "signal": _signal(spec), "factor_ids": _factor_ids(spec),
        "evidence": _evidence_row(spec_path, evidence[0], evidence[1], spec, root) if evidence else None,
        "scope": {"sleeve_id": sleeve["sleeve_id"], "environments": sleeve["environments"]} if sleeve else None,
        "unit_id": None,
    }


def scope_sleeves(root: Path = REPO_ROOT) -> list[dict[str, Any]]:
    """The sleeves of the signed scope as ``{sleeve_id, rule, environments}`` (no tier, equity or stops)."""
    return _scope_sleeves(Path(root))


def strategy_table(data_dir: Path, *, root: Path = REPO_ROOT) -> dict[str, Any]:
    """Every declared strategy with its evidence row, plus the scope rules that have no incubation spec."""
    data_dir, root = Path(data_dir), Path(root)
    evidence = _evidence(data_dir)
    sleeves = _scope_sleeves(root)
    rows = [_row(path, spec, evidence.get(str(spec["strategy_id"])), sleeves, root) for path, spec in _specs(root)]
    known = {r["strategy_id"] for r in rows}
    for sleeve in sleeves:  # a rule that is a preregistered unit, not an incubation spec
        if sleeve["rule"] not in known:
            rows.append({"strategy_id": sleeve["rule"], "name": None, "kind": KIND_WEEKLY_BOOK, "declared_at": None,
                         "spec": None, "spec_sha256": None, "literature": [], "signal": None, "factor_ids": [],
                         "evidence": None,
                         "scope": {"sleeve_id": sleeve["sleeve_id"], "environments": sleeve["environments"]},
                         "unit_id": sleeve["rule"]})
    return {"strategies": rows, "scope_path": SCOPE_PATH.as_posix(), "stat_kind": STAT_KIND,
            "source": "incubation specs / incubation evidence / signed scope (read-only)"}


def _points(weeks: Any) -> list[dict[str, Any]]:
    if not isinstance(weeks, list):
        return []
    return [{"day": w.get("day"), "net": w.get("net"), "net_2x_cost": w.get("net_2x_cost")}
            for w in weeks if isinstance(w, Mapping)]


def _value_unit(summary: Any) -> str:
    return "usdt" if isinstance(summary, Mapping) and "mean_weekly_usdt" in summary else "return"


def _series(evidence: Mapping[str, Any]) -> dict[str, Any] | None:
    """The weekly series a strategy page draws: the file's own, else the lead trial's, else the first variant's."""
    if isinstance(evidence.get("weeks"), list):
        return {"unit": "week", "value_unit": _value_unit(evidence.get("summary")), "trial": None,
                "points": _points(evidence["weeks"])}
    results = _results(evidence)
    trial = _lead_trial(evidence) or (next(iter(results)) if results else None)
    found = results.get(trial) if trial else None
    if found is None or not isinstance(found.get("weeks"), list):
        return None
    return {"unit": "week", "value_unit": _value_unit(found.get("summary")), "trial": trial,
            "points": _points(found["weeks"])}


def _confirmatory(root: Path, strategy_id: str) -> dict[str, Any] | None:
    registry = _read(root / CONFIRMATORY_RELPATH)
    for entry in (registry.get("entries") if isinstance(registry, dict) else None) or []:
        if isinstance(entry, dict) and entry.get("unit_id") == strategy_id:
            return {"verdict": entry.get("verdict"), "evaluated": entry.get("evaluated")}
    return None


def strategy_detail(data_dir: Path, strategy_id: str, *, root: Path = REPO_ROOT) -> dict[str, Any] | None:
    """One strategy: the table row, the spec's own fields, the weekly series and the trial / variant results."""
    data_dir, root = Path(data_dir), Path(root)
    found = next(((p, s) for p, s in _specs(root) if s["strategy_id"] == strategy_id), None)
    if found is None:
        return None
    spec_path, spec = found
    evidence = _evidence(data_dir).get(strategy_id)
    body = evidence[1] if evidence else {}
    declared = {str(t.get("trial")): t for t in spec.get("trials") or [] if isinstance(t, Mapping)}
    results = _results(body)
    is_variants = isinstance(body.get("variants"), Mapping)
    trials = [] if is_variants else [
        {"trial": k, "model": declared.get(k, {}).get("model") or v.get("model"), "role": declared.get(k, {}).get("role"),
         "summary": v.get("summary"), "rank_ic_mean": v.get("rank_ic_mean"), "rank_ic_weeks": v.get("rank_ic_weeks"),
         "per_year_net": v.get("per_year_net") or v.get("per_year")}
        for k, v in results.items()]
    variants = [{"variant": k, "model": declared.get(k, {}).get("model"), "summary": v.get("summary"),
                 "mean_turnover_usdt": v.get("mean_turnover_usdt")} for k, v in results.items()] if is_variants else []
    summary = body.get("summary") if isinstance(body.get("summary"), Mapping) else {}
    return {
        **_row(spec_path, spec, evidence, _scope_sleeves(root), root),
        "spec_fields": {k: spec[k] for k in _SPEC_FIELDS if k in spec},
        "series": _series(body), "trials": trials, "variants": variants,
        "events": {"by_kind": summary.get("by_kind"), "by_year": summary.get("by_year"),
                   "funding_coverage": summary.get("funding_coverage"), "hit_rate_2x_cost": summary.get("hit_rate_2x_cost")}
        if _kind(spec) == KIND_EVENT and summary else None,
        "expectation": body.get("expectation"), "ledger": body.get("ledger"),
        "confirmatory": _confirmatory(root, strategy_id),
        "stat_kind": STAT_KIND,
    }


def _volatility(data_dir: Path) -> dict[str, Any] | None:
    files = sorted((data_dir / "research").glob("vol_model_eval_*.json"))
    if not files:
        return None
    body = _read(files[-1])
    if not isinstance(body, dict):
        return None
    return {"file": files[-1].name, "generated_at": body.get("generated_at"), "kind": body.get("kind"),
            "summary": body.get("summary") if isinstance(body.get("summary"), dict) else None}


def volatility_evaluation(data_dir: Path) -> dict[str, Any] | None:
    """The latest volatility model evaluation (``research/vol_model_eval_*.json``), header and summary only."""
    return _volatility(Path(data_dir))


def model_experiments(data_dir: Path, *, root: Path = REPO_ROOT) -> dict[str, Any]:
    """The specs whose trials are model configurations, each with its dataset, trials and decision."""
    data_dir, root = Path(data_dir), Path(root)
    evidence = _evidence(data_dir)
    experiments = []
    for spec_path, spec in _specs(root):
        declared = [t for t in spec.get("trials") or [] if isinstance(t, Mapping) and t.get("model")]
        if not declared:
            continue
        strategy_id = str(spec["strategy_id"])
        file, body = evidence.get(strategy_id) or (None, {})
        results = _results(body)
        trials = []
        for t in declared:
            r = results.get(str(t.get("trial")), {})
            last_model = r.get("last_model") if isinstance(r.get("last_model"), Mapping) else {}
            trials.append({
                "trial": t.get("trial"), "model": t.get("model"), "role": t.get("role"), "summary": r.get("summary"),
                "rank_ic_mean": r.get("rank_ic_mean"), "rank_ic_weeks": r.get("rank_ic_weeks"),
                "per_year_net": r.get("per_year_net"), "correlation": r.get("correlation"),
                "importance_gain": last_model.get("importance_gain"), "retrainings": r.get("retrainings"),
                "value_unit": _value_unit(r.get("summary")), "series": _points(r.get("weeks")),
            })
        decision = body.get("decision")
        experiments.append({
            "strategy_id": strategy_id, "name": spec.get("name"), "kind": _kind(spec), "spec": spec_path,
            "spec_sha256": _sha256(root / spec_path), "declared_at": spec.get("declared_at"),
            "literature": [str(p) for p in spec.get("literature") or []] if isinstance(spec.get("literature"), list) else [],
            "evidence_file": file, "evaluated_at": body.get("evaluated_at") or body.get("generated_at"),
            "nature": _nature(spec),
            "spec_matches": (body.get("spec_sha256") == _sha256(root / spec_path)) if body.get("spec_sha256") else None,
            "decision": decision if isinstance(decision, str) else None,
            "decision_rule": body.get("decision_rule") or spec.get("decision_rule"),
            "chosen_trial": body.get("chosen_trial"),
            "dataset": {k: spec.get(k) for k in ("universe", "features", "target", "walk_forward", "rows", "book_spec")
                        if k in spec},
            "feature_factor_ids": _factor_ids(spec),
            "samples": {"weeks_with_rows": body.get("weeks_with_rows"), "mean_symbols": body.get("mean_symbols"),
                        "oos_weeks": body.get("oos_weeks"), "rows": body.get("rows") if isinstance(body.get("rows"), int) else None},
            "trials": trials,
        })
    return {"experiments": experiments, "volatility": _volatility(data_dir), "stat_kind": STAT_KIND,
            "source": "incubation specs / incubation evidence / volatility model evaluation (read-only)"}


def factor_uses(rows: Sequence[Mapping[str, Any]], *, data_dir: Path | str | None = None) -> dict[str, dict[str, list[str]]]:
    """Panel factor -> the model experiments and the strategies (both incubation and authored) that declare it."""
    uses: dict[str, dict[str, list[str]]] = {}

    def add(factor: str, bucket: str, ident: str) -> None:
        entry = uses.setdefault(factor, {"models": [], "strategies": []})
        if ident not in entry[bucket]:
            entry[bucket].append(ident)

    for row in rows:
        target = "models" if row.get("kind") == KIND_MODEL else "strategies"
        for factor in row.get("factor_ids") or []:
            add(str(factor), target, str(row["strategy_id"]))

    if data_dir is not None:
        from sigforge.application.research_records import MODEL_EXPERIMENTS, STRATEGY_SPECS

        for r in STRATEGY_SPECS.records(data_dir) or []:
            if r.get("status") in ("DECLINED", "WITHDRAWN"):
                continue
            sig = (r.get("spec") or {}).get("signal") or {}
            if isinstance(sig, Mapping) and sig.get("source") == "panel_factor" and sig.get("factor"):
                add(str(sig["factor"]), "strategies", str(r["record_id"]))
        for r in MODEL_EXPERIMENTS.records(data_dir) or []:
            if r.get("status") in ("DECLINED", "WITHDRAWN"):
                continue
            feats = (r.get("spec") or {}).get("features") or {}
            if isinstance(feats, Mapping):
                for group in ("panel", "funding", "from_closes"):
                    for f in feats.get(group) or []:
                        if isinstance(f, str) and f:
                            add(f, "models", str(r["record_id"]))
    return uses
