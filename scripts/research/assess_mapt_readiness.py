"""Read-only, version-specific data requirements. No run dispatch or qualification mutation."""
from __future__ import annotations

import json
from pathlib import Path

from scripts.research import recover_mapt_sources as src

AUDIT = src.REVIEW.with_name("2026-12-20-cs-mapt-data.json")
AUDIT_SHA = "c845d26c1414ee28889a9e939ecb5823f25fca7d6ae1b8bfe9c39e8f09397e84"
GAPS = AUDIT.with_name("2026-12-20-cs-mapt-funding-gaps.csv")


def summary(body: bytes) -> dict:
    raw = body.replace(b"\r\n", b"\n")
    if src.sha(raw) != AUDIT_SHA:
        raise ValueError("unrecognized recovery evidence")
    data = json.loads(raw)
    if (data["scope"] != src.REVIEW_SHA or data["symbols"] != list(src.symbols())
            or (data["start_ms"], data["end_exclusive_ms"]) != (src.START, src.END)
            or src.sha(GAPS.read_bytes().replace(b"\r\n", b"\n")) != data["gap_csv_lf_sha256"]):
        raise ValueError("recovery scope mismatch")
    return data


def checked(root: Path, name: str, digest: str) -> bytes:
    location = root / name
    if (Path(name).anchor or ".." in Path(name).parts or root.absolute() != root.resolve()
            or location.resolve() != location.absolute() or not location.is_file()):
        raise ValueError("invalid snapshot path")
    body = location.read_bytes()
    if src.sha(body) != digest:
        raise ValueError(f"modified evidence: {name}")
    return body


def verify_local(root: Path, audit: dict) -> None:
    """Recheck every partition and source receipt, one at a time, without network access."""
    for name, record in (audit["inputs"] | audit["artifacts"]).items():
        doc = json.loads(checked(root, name, record["sha256"]))
        if doc["scope"] != src.REVIEW_SHA:
            raise ValueError("unverified source")
        if name in audit["inputs"]:
            folder = record["folder"]
            receipts = doc["files"]
        elif name == "mark_api.json":
            folder = "mark_api_review"
            receipts = [row["receipt"] for row in doc["rows"]]
        else:
            for part in doc.get("parts", ()):
                checked(root, str(Path(name).parent / part["file"]), part["sha256"])
            continue
        for receipt in receipts:
            key = str(Path(folder) / receipt["file"])
            checked(root, key, receipt["sha256"])
            checked(root, key + ".receipt.json", src.sha(src.json_bytes(receipt)))


# These describe only the immutably pinned version. They say nothing about a different vintage.
OBSERVED = frozenset({
    "trade_ohlcv", "closed_buckets", "quote_volume", "taker_base", "trade_count", "taker_quote",
    "mark_ohlc", "index_ohlc", "settlement_keys", "settlement_marks", "price_warmup",
})
PRICE = {"trade_ohlcv", "closed_buckets"}
PIT = {"membership", "tradability", "bar_vintage", "quote_volume"}
COST = {"mark_ohlc", "index_ohlc", "settlement_keys", "settlement_marks", "calendar",
        "funding_order", "historical_fees", "execution_costs", "historical_rules",
        "margin", "fill_policy", "risk_inputs"}
GROSS = {"gross_labels", "fold_purge"}
STRATEGY = {"registered_spec", "governed_adapter", "matched_stress", "joint_evidence"}
CERT = {"independent_confirmation", "certification", "operational_readiness", "owner_scope"}
EIGHT = {"price_warmup", "daily_seals", "sectors", "taker_base"}
MODELS = {
    "A00": set(), "A01": set(), "A02": set(), "A03": set(),
    "A04": {"price_warmup", "daily_seals"}, "A06": EIGHT,
    "A08": {"profile_source", "structure_vintage"}, "A09": {"structure_vintage"},
    "A11": {"predictor_vintage"}, "R03": set(), "A13": {"daily_seals", "structure_vintage"},
}
USES = ("factor_statistics", "gross_prediction", "economic_replay", "risk_validation",
        "strategy_research", "production_certification")


def _needs(model: str, use: str) -> set[str] | None:
    if use not in USES or model not in MODELS:
        raise ValueError("unknown assessment")
    features = PRICE | MODELS[model]
    if use == "factor_statistics":
        return None if model in ("A13", "R03") else features
    if use == "gross_prediction":
        return None if model in ("A13", "R03") else features | PIT | GROSS
    if model == "R03" and use == "risk_validation":
        # Distributional calibration on one instrument, without a portfolio or a trading rule.
        return features | {"tradability", "bar_vintage", "tail_power", "tail_calibration", "fold_purge"}
    required = features | PIT | COST
    if model == "A11":
        required |= {"net_labels", "probability_calibration", "fold_purge"}
    if model in ("R03", "A13"):
        required |= {"tail_power", "tail_calibration", "portfolio_tail_budget"}
    if model == "A13":
        required |= {"paired_sleeves", "attribution", "accepted_components"}
    if use in ("risk_validation", "strategy_research", "production_certification"):
        required |= {"historical_stress", "matched_risk"}
    if use in ("strategy_research", "production_certification"):
        required |= STRATEGY | {"fold_purge"}
    if use == "production_certification":
        required |= CERT
    return required


def _cell(model: str, use: str) -> dict:
    required = _needs(model, use)
    missing = (required or set()) - OBSERVED
    if required is None:
        status = permission = "NOT_APPLICABLE"
    else:
        status = "BLOCKED" if missing else "CONDITIONAL_INPUTS_ONLY"
        permission = "NO_PRODUCTION_AUTHORITY" if use == "production_certification" else "NOT_APPROVED"
    return dict(data=status, authorization=permission, research="NOT_RUN",
                requires=sorted(required or ()), missing=sorted(missing))


def assess(directory: Path | None = None) -> dict:
    """Report archived coverage or verify the matching local package. Never issue a pass token."""
    audit = summary(AUDIT.read_bytes())
    if directory is not None:
        verify_local(directory, audit)
    return dict(schema="cs_mapt_use_requirements/1", input_sha256=AUDIT_SHA,
                verification="LOCAL_FILES_CHECKED" if directory is not None else "ARCHIVED_SUMMARY_ONLY",
                scope="FIXED_COHORT_DESCRIPTIVE_INPUTS_ONLY", approved_trials=0,
                returns_computed=False, execution_authorized=False, authorizes_orders=False,
                verified_inputs=sorted(OBSERVED),
                models={name: {use: _cell(name, use) for use in USES} for name in MODELS})
