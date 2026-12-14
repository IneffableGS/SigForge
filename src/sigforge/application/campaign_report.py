"""Read completed, hash-bound campaign artifacts without rerunning research."""
import json
import math
from pathlib import Path

from sigforge.application.research_campaign import DEFAULT_LEDGER_RELPATH, digest


def observation(root: Path) -> dict:
    def read(path):
        return json.loads(path.read_bytes())

    plan = read(root / "protocol.json")
    data = root / "data"
    runs = data / "research/runs"
    phases = [read(root / name / "complete.json") for name in ("momentum", "models")]
    final = phases[-1]
    if (digest(data / DEFAULT_LEDGER_RELPATH) != final["ledger_sha256"]
            or any(p["snapshot"] != plan["snapshot"] or p["authorizes_orders"] is not False
                   or p["grant_sha256"] != final["grant_sha256"]
                   or p["protocol_sha256"] != digest(root / "protocol.json") for p in phases)):
        raise ValueError("CAMPAIGN_LINEAGE")
    rows = []
    for path in sorted(runs.glob("*/claim.json")):
        claim = read(path)
        if claim.get("campaign_id") != final["campaign_id"]:
            continue
        status = read(path.parent / "status.json")
        if (path.parent.name != claim["record_id"] or claim["grant_sha256"] != final["grant_sha256"]
                or claim["authorizes_orders"] is not False or status["trials"] != 1):
            raise ValueError("CLAIM_MISMATCH")
        row = dict(id=claim["record_id"], operation=claim["operation"], state=status["state"])
        rows.append(row)
        if status["state"] == "FAILED":
            continue
        output = path.parent / "result.json"
        if status["state"] != "DONE" or digest(output) != status["result_sha256"]:
            raise ValueError("RESULT_MISMATCH")
        d = read(output)
        if d["campaign"] != claim or d["authorizes_orders"] is not False:
            raise ValueError("UNBOUND_RESULT")
        spec = d.get("spec", {})
        if row["operation"] == "momentum":
            days = d["daily_pnl"]
            start = plan["first_oos_utc"]
            opening = d["summary"]["initial_equity"] + math.fsum(x["net_pnl"] for x in days if x["date"] < start)
            realized = math.fsum(x["net_pnl"] for x in days if x["date"] >= start)
            if opening <= 0 or not any(x["date"] == start for x in days):
                raise ValueError("INVALID_OPENING")
            row.update(symbol=spec["symbol"], minutes=spec["exec_timeframe_minutes"],
                       fast=spec["params"]["fast_length"], slow=spec["params"]["slow_length"],
                       realized_return=realized/opening, trades=d["trades_count"])
        elif row["operation"] == "har":
            m = d["holdout_metrics"]
            row.update(symbol=spec["symbol"], n=m["n"], qlike=m["qlike_har"], naive=m["qlike_naive"],
                       skill=d["holdout_probability"]["brier_skill_vs_naive"])
        elif row["operation"] == "screen":
            row.update(symbol=d["symbol_y"]+"/"+d["symbol_x"], p_value=d["p_value"])
        elif row["operation"] == "pair_controls":
            row.update(symbol=spec["symbol_y"]+"/"+spec["symbol_x"], **d["holdout_metrics"])
        else:
            raise ValueError("UNKNOWN_OPERATION")
    if (len(rows) != sum(p["trials"] for p in phases)
            or sum(r["state"] == "FAILED" for r in rows) != sum(p["failed"] for p in phases)):
        raise ValueError("INCOMPLETE_RESULTS")
    return dict(campaign=final["campaign_id"], finished=final["finished_at"], snapshot=final["snapshot"],
                start=plan["first_oos_utc"], funding=plan["funding"], authorizes_orders=False,
                stat_kind="EXPLORATORY", rows=rows)
