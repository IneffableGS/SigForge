from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer2_factor.ic import compute_ic_from_store
from sigforge.layer2_factor.mining.gp import MinedFactorResult, _eval_expression
from sigforge.layer2_factor.store import FactorPanelStore


def ingest_mined_factors(
    store: FactorPanelStore,
    results: list[MinedFactorResult],
    *,
    exchange: str,
    base_factor_ids: list[str],
    horizon: str,
    catalog_path: str | Path = "data/factor_mined_catalog.json",
) -> list[str]:
    """Materialize passed GP factors into factor_values and update catalog."""
    ingested: list[str] = []
    passed = [r for r in results if r.passed_gate and r.expression and r.factor_id]
    if not passed:
        return ingested

    timestamps = store.list_timestamps(exchange=exchange, limit=500)
    for result in passed:
        expr = result.expression
        factor_id = result.factor_id
        if not factor_id.startswith("gp_"):
            digest = hashlib.sha256(expr.encode("utf-8")).hexdigest()[:8]
            factor_id = f"gp_{digest}"

        for ts in timestamps:
            panel = store.load_panel(ts=ts, exchange=exchange)
            values: dict[str, float] = {}
            for sym, fac in panel.items():
                features = {fid: fac[fid] for fid in base_factor_ids if fid in fac}
                if not features:
                    continue
                val = _eval_expression(expr, features)
                if val is not None:
                    values[sym] = val
            if values:
                for sym, value in values.items():
                    store.upsert_factors(
                        ts=ts,
                        exchange=exchange,
                        symbol=sym,
                        factors={factor_id: value},
                    )
        ingested.append(factor_id)

    catalog_file = Path(catalog_path)
    catalog_file.parent.mkdir(parents=True, exist_ok=True)
    existing: list[dict] = []
    if catalog_file.exists():
        existing = json.loads(catalog_file.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc).isoformat()
    for result in passed:
        factor_id = result.factor_id
        if not factor_id.startswith("gp_"):
            digest = hashlib.sha256(result.expression.encode("utf-8")).hexdigest()[:8]
            factor_id = f"gp_{digest}"
        existing.append(
            {
                "factor_id": factor_id,
                "expression": result.expression,
                "ic_mean": result.ic_mean,
                "sample_n": result.sample_n,
                "horizon": horizon,
                "ingested_at": now,
            }
        )
    catalog_file.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    return ingested


def ingest_and_compute_ic(
    store: FactorPanelStore,
    results: list[MinedFactorResult],
    *,
    exchange: str,
    base_factor_ids: list[str],
    horizon: str,
    window_days: int,
    catalog_path: str | Path,
) -> list[dict]:
    factor_ids = ingest_mined_factors(
        store,
        results,
        exchange=exchange,
        base_factor_ids=base_factor_ids,
        horizon=horizon,
        catalog_path=catalog_path,
    )
    out: list[dict] = []
    for factor_id in factor_ids:
        ic = compute_ic_from_store(
            store,
            exchange=exchange,
            factor_id=factor_id,
            horizon=horizon,
            window_days=window_days,
        )
        out.append(
            {
                "factor_id": factor_id,
                "ic_mean": ic.ic_mean,
                "ic_ir": ic.ic_ir,
                "sample_n": ic.sample_n,
            }
        )
    return out
