"""Turn a natural-language idea into one weekly strategy spec, one question at a time.

The interview never writes a record, never reads a return, and never approves a run.
A ready draft is only a proposal the owner can submit; the existing spec check and
the one-shot exploratory backtest stay on the strategy-spec routes.
"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from sigforge.layer7_evolution.research.weekly_backtest import (
    DIRECTIONS,
    LOOKBACKS_DAYS,
    MAX_LOOKBACKS,
    PER_LEG,
    QUANTILES,
    RULE_KINDS,
)

_DATE = re.compile(r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})")
_NAME = re.compile(r"(?:名叫|名称|命名为|name)\s*[:：]?\s*([A-Za-z0-9_\-\u4e00-\u9fff]{2,40})", re.IGNORECASE)
_RULES = (
    ("count_long_short", re.compile(r"每边|计数多空|count_long", re.IGNORECASE)),
    ("quantile_long_short", re.compile(r"横截面|分位|因子多空|quantile", re.IGNORECASE)),
    ("trend_sign", re.compile(r"价格趋势|趋势|动量|tsmom|trend", re.IGNORECASE)),
)
_AUTO = object()


@dataclass(frozen=True)
class Catalog:
    factors: tuple[str, ...] = ()
    experiments: tuple[str, ...] = ()
    last_monday: str | None = None


def _user_text(messages: Sequence[Mapping[str, Any]]) -> str:
    parts = []
    for message in messages:
        if str(message.get("role") or "") != "user":
            continue
        text = str(message.get("content") or "").strip()
        if text:
            parts.append(text)
    return "\n".join(parts)


def _dates(text: str) -> list[str]:
    found: list[str] = []
    for year, month, day in _DATE.findall(text):
        try:
            iso = date(int(year), int(month), int(day)).isoformat()
        except ValueError:
            continue
        if iso not in found:
            found.append(iso)
    return found


def _lookbacks(text: str) -> list[int]:
    bare = _DATE.sub(" ", text)
    found = [lb for lb in LOOKBACKS_DAYS if re.search(rf"(?<!\d){lb}(?!\d)", bare)]
    return found[:MAX_LOOKBACKS]


def _rule(text: str, catalog: Catalog) -> str | None:
    hits = [(match.start(), kind) for kind, pattern in _RULES if (match := pattern.search(text))]
    if hits:
        return max(hits)[1]
    low = text.lower()
    if any(factor.lower() in low for factor in catalog.factors if factor):
        return "quantile_long_short"
    return None


def _mentioned(text: str, names: Sequence[str]) -> str:
    low = text.lower()
    hits = [name for name in names if name and name.lower() in low]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        hits.sort(key=len, reverse=True)
        top = hits[0]
        if all(other.lower() in top.lower() for other in hits[1:]):
            return top
    return ""


def _blank() -> dict[str, Any]:
    return {
        "name": "",
        "universe": "u100",
        "symbols": [],
        "rule": "",
        "direction": "long",
        "quantile": 0.2,
        "per_leg": 10,
        "lookbacks_days": [],
        "signal_source": "panel_factor",
        "factor": "",
        "experiment": "",
        "start": "",
        "end": "",
    }


def _parse(text: str, catalog: Catalog) -> tuple[dict[str, Any], list[str]]:
    draft = _blank()
    assumptions: list[str] = []
    rule = _rule(text, catalog)
    draft["rule"] = rule or ""
    named = _NAME.search(text)
    if named:
        draft["name"] = named.group(1)
    if re.search(r"index\s*20|指数\s*20", text, re.IGNORECASE):
        draft["universe"] = "index20"
    elif re.search(r"\bu100\b|一百", text, re.IGNORECASE):
        draft["universe"] = "u100"
    else:
        assumptions.append("universe")
    symbols = []
    for token in re.findall(r"\b([A-Z]{2,12}USDT)\b", text.upper()):
        if token not in symbols:
            symbols.append(token)
    draft["symbols"] = symbols[:12]
    if re.search(r"做空|short", text, re.IGNORECASE):
        draft["direction"] = "short"
    elif not re.search(r"做多|\blong\b", text, re.IGNORECASE):
        assumptions.append("direction")
    for quantile in QUANTILES:
        if re.search(rf"(?<!\d){quantile}(?!\d)", text):
            draft["quantile"] = float(quantile)
            break
    else:
        assumptions.append("quantile")
    per = re.search(r"每边\s*(\d+)", text)
    if per and int(per.group(1)) in PER_LEG:
        draft["per_leg"] = int(per.group(1))
    else:
        assumptions.append("per_leg")
    draft["lookbacks_days"] = _lookbacks(text)
    draft["factor"] = _mentioned(text, catalog.factors)
    draft["experiment"] = _mentioned(text, catalog.experiments)
    if draft["experiment"] and not draft["factor"]:
        draft["signal_source"] = "model_experiment"
    dates = _dates(text)
    if len(dates) >= 2:
        draft["start"], draft["end"] = dates[0], dates[-1]
        if draft["start"] >= draft["end"]:
            draft["end"] = ""
        if catalog.last_monday and draft["end"] and draft["end"] > catalog.last_monday:
            draft["end"] = ""
    return draft, assumptions


def _missing(draft: Mapping[str, Any]) -> list[str]:
    missing: list[str] = []
    rule = draft.get("rule")
    if rule not in RULE_KINDS:
        missing.append("rule")
        return missing
    if rule == "trend_sign":
        if not draft.get("lookbacks_days"):
            missing.append("lookbacks")
    elif not draft.get("factor") and not draft.get("experiment"):
        missing.append("signal")
    if not draft.get("start") or not draft.get("end"):
        missing.append("window")
    return missing


def _question(missing: str, catalog: Catalog, locale: str) -> str:
    zh = not locale.lower().startswith("en")
    if missing == "rule":
        return (
            "这条要做成哪一种周度规格：价格趋势（每份合约按自身动量持有），还是横截面因子多空（按因子高低分两边）？"
            if zh else
            "Which weekly spec is this: a price trend (each contract follows its own momentum), or a cross-sectional long/short on a factor?"
        )
    if missing == "lookbacks":
        choices = ", ".join(str(n) for n in LOOKBACKS_DAYS)
        return (
            f"趋势用哪几个回看天数？可选 {choices}，最多 {MAX_LOOKBACKS} 个。例如 28 和 84。"
            if zh else
            f"Which lookbacks in days? Choose up to {MAX_LOOKBACKS} of {choices}. For example 28 and 84."
        )
    if missing == "signal":
        names = ", ".join(catalog.factors[:8]) or ("（因子库是空的，请改说价格趋势）" if zh else "(the factor library is empty; say price trend instead)")
        return (
            f"横截面规则要指定因子库里的一个因子。现在能用的有：{names}。直接回复因子编号。"
            if zh else
            f"A cross-sectional rule needs one library factor. Available now: {names}. Reply with the factor id."
        )
    bound = ""
    if catalog.last_monday:
        bound = (
            f"结束日不要晚于最近一个完整周一 {catalog.last_monday}。"
            if zh else
            f"The end date must be on or before the last complete Monday {catalog.last_monday}."
        )
    return (
        f"回测从哪一天到哪一天？用 YYYY-MM-DD，例如 2024-01-01 到 2025-06-02。{bound}"
        if zh else
        f"What is the backtest window? Use YYYY-MM-DD, for example 2024-01-01 to 2025-06-02. {bound}"
    )


def _name_for(draft: dict[str, Any]) -> str:
    if draft["name"]:
        return str(draft["name"])[:40]
    if draft["rule"] == "trend_sign":
        lbs = "-".join(str(n) for n in draft["lookbacks_days"]) or "trend"
        return f"trend-{lbs}"[:40]
    signal = draft["factor"] or draft["experiment"] or "signal"
    return f"{draft['rule']}-{signal}"[:40]


def _summary(draft: Mapping[str, Any], locale: str) -> str:
    zh = not locale.lower().startswith("en")
    signal = draft["factor"] or draft["experiment"] or ("收盘动量" if zh else "close momentum")
    if zh:
        return (
            f"周度规格「{draft['name']}」：{draft['rule']}，宇宙 {draft['universe']}，信号 {signal}，"
            f"窗口 {draft['start']} → {draft['end']}。确认后提交并运行一次探索回测，不会下单。"
        )
    return (
        f"Weekly spec \"{draft['name']}\": {draft['rule']}, universe {draft['universe']}, signal {signal}, "
        f"window {draft['start']} → {draft['end']}. Confirming submits one exploratory backtest and places no order."
    )


def _apply_model(draft: dict[str, Any], raw: Mapping[str, Any], catalog: Catalog) -> None:
    rule = str(raw.get("rule") or "")
    if rule in RULE_KINDS:
        draft["rule"] = rule
    name = str(raw.get("name") or "").strip()
    if name:
        draft["name"] = name[:40]
    universe = str(raw.get("universe") or "")
    if universe in ("u100", "index20"):
        draft["universe"] = universe
    direction = str(raw.get("direction") or "")
    if direction in DIRECTIONS:
        draft["direction"] = direction
    try:
        quantile = float(raw.get("quantile"))
    except (TypeError, ValueError):
        quantile = None
    if quantile in QUANTILES:
        draft["quantile"] = quantile
    try:
        per_leg = int(raw.get("per_leg"))
    except (TypeError, ValueError):
        per_leg = None
    if per_leg in PER_LEG:
        draft["per_leg"] = per_leg
    lookbacks = raw.get("lookbacks_days")
    if isinstance(lookbacks, list):
        clean = []
        for item in lookbacks:
            try:
                value = int(item)
            except (TypeError, ValueError):
                continue
            if value in LOOKBACKS_DAYS and value not in clean:
                clean.append(value)
        if clean:
            draft["lookbacks_days"] = clean[:MAX_LOOKBACKS]
    factor = str(raw.get("factor") or "")
    if factor in catalog.factors:
        draft["factor"] = factor
        draft["signal_source"] = "panel_factor"
    experiment = str(raw.get("experiment") or "")
    if experiment in catalog.experiments:
        draft["experiment"] = experiment
        if not draft["factor"]:
            draft["signal_source"] = "model_experiment"
    parsed_start = _dates(str(raw.get("start") or ""))
    parsed_end = _dates(str(raw.get("end") or ""))
    if parsed_start and parsed_end and parsed_start[0] < parsed_end[0] and not (
        catalog.last_monday and parsed_end[0] > catalog.last_monday
    ):
        draft["start"], draft["end"] = parsed_start[0], parsed_end[0]
    symbols = raw.get("symbols")
    if isinstance(symbols, list):
        draft["symbols"] = [str(s).upper() for s in symbols if re.fullmatch(r"[A-Z0-9]{2,12}USDT", str(s).upper())][:12]


def review(
    messages: Sequence[Mapping[str, Any]],
    catalog: Catalog | None = None,
    *,
    locale: str = "zh",
    model: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Decide the next question, or a complete weekly draft. `model` is an already-parsed LLM object."""
    catalog = catalog or Catalog()
    text = _user_text(messages)
    draft, assumptions = _parse(text, catalog)
    if isinstance(model, Mapping):
        raw_draft = model.get("draft") if isinstance(model.get("draft"), Mapping) else model
        if isinstance(raw_draft, Mapping):
            _apply_model(draft, raw_draft, catalog)
    missing = _missing(draft)
    if not missing:
        draft["name"] = _name_for(draft)
        kept = [item for item in assumptions if _assumption_applies(item, draft)]
        return {
            "status": "ready",
            "question": None,
            "missing": [],
            "summary": _summary(draft, locale),
            "assumptions": kept,
            "draft": draft,
        }
    question = ""
    if isinstance(model, Mapping):
        question = str(model.get("question") or "").strip()
    if not question or len(question) > 400:
        question = _question(missing[0], catalog, locale)
    return {
        "status": "ask",
        "question": question,
        "missing": missing,
        "summary": None,
        "assumptions": [],
        "draft": draft,
    }


def _assumption_applies(item: str, draft: Mapping[str, Any]) -> bool:
    rule = draft.get("rule")
    if item == "universe":
        return True
    if rule == "quantile_long_short":
        return item in {"direction", "quantile"}
    if rule == "count_long_short":
        return item in {"direction", "per_leg"}
    return False


def _strip_json(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return text


def _prompt(catalog: Catalog, baseline: Mapping[str, Any], locale: str) -> str:
    lang = "简体中文" if not locale.lower().startswith("en") else "English"
    return (
        "You are SigForge's weekly-strategy interviewer. Ask at most one question when a required field is missing. "
        "Never invent a factor id, a lookback, or a date that the user did not supply and that is not in the catalog. "
        f"Reply in {lang}. Output ONLY JSON with keys status ('ask'|'ready'), question (string or null), "
        "and draft {name, universe, symbols, rule, direction, quantile, per_leg, lookbacks_days, factor, experiment, start, end}. "
        f"Allowed rules: {list(RULE_KINDS)}. Universes: u100, index20. "
        f"Lookbacks: {list(LOOKBACKS_DAYS)}, at most {MAX_LOOKBACKS}. Quantiles: {list(QUANTILES)}. Per leg: {list(PER_LEG)}. "
        f"Factors: {list(catalog.factors[:40])}. Experiments: {list(catalog.experiments[:20])}. "
        f"Last complete Monday: {catalog.last_monday}. Current draft: {json.dumps(baseline.get('draft'), ensure_ascii=False)}. "
        f"Still missing: {baseline.get('missing')}."
    )


async def interview(
    data_dir,
    messages: Sequence[Mapping[str, Any]],
    *,
    locale: str = "zh",
    root=None,
    chat_client: Any = _AUTO,
) -> dict[str, Any]:
    """Review the transcript. Uses the configured chat client when one exists; otherwise the local question list."""
    from pathlib import Path

    from sigforge.application import research_authoring as ra

    data_path = Path(data_dir)
    form = ra._strategy_form(data_path, Path(root) if root else data_path, date.today())
    catalog = Catalog(
        factors=tuple(str(row["factor"]) for row in form.get("panel_factors") or []),
        experiments=tuple(str(row["record_id"]) for row in form.get("model_experiments") or []),
        last_monday=str((form.get("window") or {}).get("last_complete_monday") or "") or None,
    )
    baseline = review(messages, catalog, locale=locale)
    client = chat_client
    owns = False
    if client is _AUTO:
        from sigforge.intelligence import llm_client

        try:
            client = llm_client.create_chat_client(temperature=0.1)
            owns = client is not None
        except Exception as exc:
            baseline.update(mode="rule_fallback", llm_configured=False, model=None, provider=None, llm_error=str(exc))
            return baseline
    if client is None:
        baseline.update(mode="rule_fallback", llm_configured=False, model=None, provider=None, llm_error=None)
        return baseline
    try:
        raw = await client.chat(system=_prompt(catalog, baseline, locale), user=_user_text(messages), max_tokens=1800, temperature=0.1)
        parsed = json.loads(_strip_json(raw or ""))
        if not isinstance(parsed, Mapping):
            raise ValueError("LLM output root must be a JSON object")
        decided = review(messages, catalog, locale=locale, model=parsed)
        decided.update(
            mode="llm",
            llm_configured=True,
            model=getattr(client, "model", None),
            provider=getattr(client, "provider", None),
            llm_error=None,
        )
        return decided
    except Exception as exc:
        baseline.update(
            mode="rule_fallback",
            llm_configured=True,
            model=getattr(client, "model", None),
            provider=getattr(client, "provider", None),
            llm_error=str(exc),
        )
        return baseline
    finally:
        if owns and hasattr(client, "aclose"):
            try:
                await client.aclose()
            except Exception:
                pass
