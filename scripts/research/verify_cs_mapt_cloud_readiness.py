#!/usr/bin/env python3
"""Zero-return data preflight & isolated synthetic engineering verification for CS-MAPT cloud readiness (D5).

Strictly research-safe:
  - Consumes 0 real research trials and NEVER writes to the formal ``--data-dir`` ledger/claims.
  - Verifies SHA256 of all 5 authoritative manifests and every parquet partition in ``minutes_v1`` & ``funding_v1``.
  - Verifies per-symbol low-memory loading (``_load_recovered_mapt_dataset``) over both the 334-day
    first-round window ``[2025-10-27, 2026-09-26)`` and the full 370-day window ``[2025-10-27, 2026-11-01)``
    WITHOUT reading or printing any strategy return/PnL metrics.
  - Verifies ``OBSERVED_OR_BLOCK`` vs ``L2_CONTRACT_PROXY`` gap semantics, all 3 runners (CS/INTRA/EVT),
    ``DualAlphaCoordinator`` conservation, and Linux L2 grant template verification using an isolated
    temporary workspace and synthetic fixture panel.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.application import cs_mapt_preflight as preflight
from sigforge.application import cs_mapt_workbench_auth as wb_auth
from sigforge.application import cs_mapt_workbench_service as wb_svc
from sigforge.indicators.series import OHLCVSeries
from sigforge.layer7_evolution.research.cs_mapt_cs_runner import run_cs_spec
from sigforge.layer7_evolution.research.cs_mapt_evt_runner import run_evt_spec
from sigforge.layer7_evolution.research.cs_mapt_intra_runner import run_intra_spec
from sigforge.layer7_evolution.research.cs_mapt_workbench_schema import (
    FIXED_20_UNIVERSE,
    default_params_for,
    validate_strategy_params,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _peak_rss_mb() -> float | None:
    try:
        import resource

        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(rss / 1024.0, 2) if sys.platform.startswith("linux") else round(rss / (1024.0 * 1024.0), 2)
    except Exception:  # noqa: BLE001
        return None


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _verify_manifests_and_partitions(recovery_dir: Path, evidence_dir: Path, template_path: Path) -> dict[str, Any]:
    tpl = json.loads(template_path.read_text(encoding="utf-8"))
    manifest_checks: dict[str, Any] = {}
    for rel, expected_sha in (tpl.get("data_fingerprints") or {}).items():
        fp = Path(rel) if Path(rel).is_absolute() else (recovery_dir / rel)
        if not fp.is_file() and rel.endswith("minute_cvd_manifest.json"):
            fp = evidence_dir / "minute_cvd_manifest.json"
        actual = _sha256_file(fp) if fp.is_file() else None
        manifest_checks[rel] = {
            "exists": fp.is_file(),
            "match": actual == expected_sha,
            "sha256": actual,
        }

    # Verify every minutes_v1 and funding_v1 partition SHA256
    part_stats: dict[str, Any] = {}
    for key, rel_m in (("minutes_v1", "minutes_v1/minutes.json"), ("funding_v1", "funding_v1/funding.json")):
        mp = recovery_dir / rel_m
        doc = json.loads(mp.read_bytes())
        parts = doc.get("parts") or []
        ok_cnt = 0
        bad: list[str] = []
        for p in parts:
            fpath = mp.parent / str(p["file"])
            if fpath.is_file() and _sha256_file(fpath) == str(p.get("sha256") or ""):
                ok_cnt += 1
            else:
                bad.append(str(p.get("file")))
        part_stats[key] = {"total": len(parts), "matched": ok_cnt, "mismatched": bad[:10]}

    return {
        "manifests": manifest_checks,
        "all_manifests_match": all(v["match"] for v in manifest_checks.values()),
        "partitions": part_stats,
        "all_partitions_match": all(v["matched"] == v["total"] and v["total"] > 0 for v in part_stats.values()),
    }


def _zero_return_loader_preflight(recovery_dir: Path) -> dict[str, Any]:
    """Load real 20-symbol recovered dataset through the canonical loader; inspect shapes/coverage ONLY (no returns)."""
    windows = {
        "first_round_334d": ("2025-10-27", "2026-09-26"),
        "full_recovered_370d": ("2025-10-27", "2026-11-01"),
    }
    out: dict[str, Any] = {}
    for label, (w0, w1) in windows.items():
        t0 = time.monotonic()
        s_ms = wb_svc._iso_day_to_ms(w0)
        e_ms = wb_svc._iso_day_to_ms(w1)
        hourly, bars_15m, funding, gap_slots, prov = wb_svc._load_recovered_mapt_dataset(
            recovery_dir,
            FIXED_20_UNIVERSE,
            s_ms,
            e_ms,
            need_hourly=True,
            need_15m=True,
        )
        elapsed = round(time.monotonic() - t0, 2)
        min_1h = min((len(s.ts) for s in hourly.values()), default=0)
        max_1h = max((len(s.ts) for s in hourly.values()), default=0)
        min_15m = min((len(s.ts) for s in bars_15m.values()), default=0)
        taker_buy_ok = all(
            (s.taker_buy_volume is not None and len(s.taker_buy_volume) == len(s.ts))
            for s in hourly.values()
        )
        total_funding_events = sum(len(v) for v in (funding or {}).values())
        gap_list = [
            f"{sym}@{datetime.fromtimestamp(g['missing_ts_ms']/1000.0, tz=timezone.utc).isoformat()}({g['interval_hours']}h)"
            for sym, gl in sorted(gap_slots.items())
            for g in gl
        ]
        out[label] = {
            "window_utc": [w0, w1],
            "load_seconds": elapsed,
            "hourly_symbols": len(hourly),
            "bars_15m_symbols": len(bars_15m),
            "hourly_bars_range": [min_1h, max_1h],
            "bars_15m_min": min_15m,
            "warmup_60d_1440h_ok": min_1h >= 1440,
            "warmup_30d_745h_ok": min_1h >= 745,
            "warmup_evt_3000h_ok": min_1h >= 3000,
            "taker_buy_cvd_proxy_ok": taker_buy_ok,
            "funding_symbols": len(funding or {}),
            "funding_events_in_window": total_funding_events,
            "unexplained_cadence_gaps": gap_list,
            "data_origin": prov.get("data_origin"),
            "minutes_manifest_sha256": prov.get("minutes_manifest_sha256"),
            "funding_manifest_sha256": prov.get("funding_manifest_sha256"),
            "peak_rss_mb_after_load": _peak_rss_mb(),
        }
        del hourly, bars_15m, funding
    return out


def _isolated_synthetic_engineering_verify(template_path: Path, recovery_dir: Path) -> dict[str, Any]:
    """Run all 3 strategies on isolated synthetic bars in temp dir (0 real trials, never touches formal data_dir)."""
    rng = np.random.default_rng(20261225)
    # Mirror the exact 3 real unexplained_cadence symbols (ENAUSDT, PUMPUSDT, TAOUSDT) in the 12-symbol fixture
    syms = list(dict.fromkeys(["ENAUSDT", "PUMPUSDT", "TAOUSDT", *FIXED_20_UNIVERSE]))[:12]
    n_15m = 2400  # 25 days of 15m bars (600h, compact engineering fixture)
    start_ms = wb_svc._iso_day_to_ms("2025-10-27")
    ts_15m = start_ms + np.arange(n_15m, dtype=np.int64) * 900_000
    n_1h = n_15m // 4
    ts_1h = start_ms + np.arange(n_1h, dtype=np.int64) * 3_600_000

    hourly: dict[str, OHLCVSeries] = {}
    bars_15m: dict[str, OHLCVSeries] = {}
    funding: dict[str, dict[int, float]] = {}

    for idx, sym in enumerate(syms):
        drift = 0.00015 * (idx - 5.5) / 6.0
        rets = drift + rng.normal(0.0, 0.004, size=n_15m)
        px = 100.0 * np.exp(np.cumsum(rets))
        op = np.roll(px, 1)
        op[0] = 100.0
        hi = np.maximum(op, px) * (1.0 + np.abs(rng.normal(0.0, 0.001, size=n_15m)))
        lo = np.minimum(op, px) * (1.0 - np.abs(rng.normal(0.0, 0.001, size=n_15m)))
        vol = rng.uniform(500.0, 2000.0, size=n_15m)
        qv = vol * px
        tbv = vol * rng.uniform(0.35, 0.65, size=n_15m)
        bars_15m[sym] = OHLCVSeries(ts=ts_15m, open=op, high=hi, low=lo, close=px, volume=vol, timeframe_minutes=15, quote_volume=qv, taker_buy_volume=tbv)
        # Resample 15m -> 1h
        hourly[sym] = OHLCVSeries(
            ts=ts_1h,
            open=op.reshape(n_1h, 4)[:, 0],
            high=hi.reshape(n_1h, 4).max(axis=1),
            low=lo.reshape(n_1h, 4).min(axis=1),
            close=px.reshape(n_1h, 4)[:, -1],
            volume=vol.reshape(n_1h, 4).sum(axis=1),
            timeframe_minutes=60,
            quote_volume=qv.reshape(n_1h, 4).sum(axis=1),
            taker_buy_volume=tbv.reshape(n_1h, 4).sum(axis=1),
        )
        funding[sym] = {int(t): 0.0001 for t in range(start_ms + 8 * 3_600_000, int(ts_1h[-1]) + 1, 8 * 3_600_000)}

    # Inject exactly 3 synthetic 4h gap slots mirroring the 3 real unexplained_cadence slots (ENA/PUMP/TAO)
    gap_ts = int(ts_1h[n_1h // 2])
    gap_syms = ("ENAUSDT", "PUMPUSDT", "TAOUSDT")
    gap_slots = {
        sym: [{"symbol": sym, "missing_ts_ms": gap_ts, "interval_hours": 4, "after_ms": gap_ts - 4 * 3_600_000, "next_ms": gap_ts + 4 * 3_600_000}]
        for sym in gap_syms
    }

    cs_params_block = {
        **default_params_for("CS-MAPT-CS", "cs_f1_f6_l2_baseline"),
        "cs.factors.enabled": ["F3", "F6"],
        "cs.factors.weights": {"F1": 0.0, "F2": 0.0, "F3": 0.65, "F5": 0.0, "F6": 0.35, "F7": 0.0, "F8": 0.0},
        "cs.factors.f3_window_days": 7,
        "cs.factors.f6_rvol_window_days": 10,
        "cs.rebalance_hours": 24,
        "window.start_utc": "2025-10-27",
        "window.end_utc": "2025-11-21",
        "cost.funding_mode": "OBSERVED_OR_BLOCK",
    }
    cs_spec_block = validate_strategy_params("CS-MAPT-CS", "L2", cs_params_block)["canonical_spec"]
    res_cs_blocked = run_cs_spec(hourly, cs_spec_block, funding_by_symbol=funding, funding_gap_slots=gap_slots)

    cs_params_proxy = {**cs_params_block, "cost.funding_mode": "L2_CONTRACT_PROXY"}
    cs_spec_proxy = validate_strategy_params("CS-MAPT-CS", "L2", cs_params_proxy)["canonical_spec"]
    res_cs_proxy = run_cs_spec(hourly, cs_spec_proxy, funding_by_symbol=funding, funding_gap_slots=gap_slots, approved_funding_proxy_rate=0.0001)

    intra_params = {**default_params_for("CS-MAPT-INTRA", "intra_structure_2r"), "window.start_utc": "2025-10-27", "window.end_utc": "2025-11-20", "cost.funding_mode": "L2_CONTRACT_PROXY"}
    intra_spec = validate_strategy_params("CS-MAPT-INTRA", "L2", intra_params)["canonical_spec"]
    res_intra = run_intra_spec(bars_15m, intra_spec, funding_by_symbol=funding, funding_gap_slots=gap_slots, approved_funding_proxy_rate=0.0001)

    evt_params = {**default_params_for("CS-MAPT-EVT", "evt_dual_alpha_reconciliation"), "window.start_utc": "2025-10-27", "window.end_utc": "2025-11-20", "cost.funding_mode": "L2_CONTRACT_PROXY"}
    evt_spec = validate_strategy_params("CS-MAPT-EVT", "L2", evt_params)["canonical_spec"]
    res_evt = run_evt_spec(hourly, bars_15m, evt_spec, funding_by_symbol=funding, funding_gap_slots=gap_slots, approved_funding_proxy_rate=0.0001)

    # Verify Linux grant template rejects unsigned state & passes full sign+verify roundtrip with ephemeral key
    grant_test: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="sigforge-d5-auth-") as td:
        tmp_dir = Path(td)
        tpl = json.loads(template_path.read_text(encoding="utf-8"))
        # 1) Unsigned template check (must fail closed with WORKBENCH_UNSIGNED_TEMPLATE)
        att_unsigned_ok, att_unsigned_reason = wb_auth.verify_owner_attestation(tpl, signing_key="ephemeral-test-key")
        grant_test["unsigned_template_rejected"] = (not att_unsigned_ok)
        grant_test["unsigned_reason"] = att_unsigned_reason
        # 2) Full sign + verify roundtrip in isolated temp dir (zero effect on repo)
        signed_doc = dict(tpl)
        signed_doc["status"] = "ACTIVE_OWNER_SIGNED"
        signed_doc["signature_status"] = "OWNER_SIGNED"
        signed_doc["signed_by"] = tpl["owner"]
        signed_doc["signed_at_utc"] = datetime.now(timezone.utc).isoformat()
        signed_doc["code_sha256"] = wb_auth.compute_code_fingerprints(REPO_ROOT)
        p_sha = wb_auth.compute_grant_payload_sha256(signed_doc)
        signed_doc["owner_attestation"] = {
            "scheme": wb_auth.ATTESTATION_SCHEME,
            "payload_sha256": p_sha,
            "hmac_sha256": wb_auth.compute_owner_hmac(p_sha, "ephemeral-test-key"),
        }
        rt_ok, rt_reason = wb_auth.verify_owner_attestation(signed_doc, signing_key="ephemeral-test-key")
        # 3) Tampered signed grant check (must return WORKBENCH_ATTESTATION_PAYLOAD_DRIFT)
        tampered = dict(signed_doc)
        tampered["validity_days"] = 999
        tamp_ok, tamp_reason = wb_auth.verify_owner_attestation(tampered, signing_key="ephemeral-test-key")
        grant_test["ephemeral_sign_roundtrip_ok"] = rt_ok
        grant_test["ephemeral_sign_roundtrip_reason"] = rt_reason
        grant_test["tampered_grant_detected_as_drift"] = (not tamp_ok and tamp_reason == "WORKBENCH_ATTESTATION_PAYLOAD_DRIFT")
        grant_test["template_code_sha256_matches_live_repo"] = (tpl.get("code_sha256") == signed_doc["code_sha256"])
        grant_test["live_code_fingerprints"] = signed_doc["code_sha256"]
        del tmp_dir

    # Compute exact canonical 334-day L2 specs & trial accounting for owner approval
    canonical_334d_specs: list[dict[str, Any]] = []
    for sid, preset in (
        ("CS-MAPT-CS", "cs_f1_f6_l2_baseline"),
        ("CS-MAPT-INTRA", "intra_structure_2r"),
        ("CS-MAPT-EVT", "evt_dual_alpha_reconciliation"),
    ):
        sp = {
            **default_params_for(sid, preset),
            "window.start_utc": "2025-10-27",
            "window.end_utc": "2026-09-26",
            "cost.funding_mode": "L2_CONTRACT_PROXY",
        }
        val = validate_strategy_params(sid, "L2", sp)
        canonical_334d_specs.append({
            "strategy_id": sid,
            "preset_id": preset,
            "mode": "L2",
            "window_utc": ["2025-10-27", "2026-09-26"],
            "valid": val["valid"],
            "executable_given_grant": val["executable"],
            "estimated_trials": val["estimated_trials"],
            "spec_sha256": val["spec_sha256"],
        })

    # Check 23 pair lock files + 3 EVT lock files via preflight
    readiness = preflight.inspect_cs_mapt_readiness(REPO_ROOT)
    pair_locks_ok = all(v == "MATCH" for v in (readiness["pair_proposal"]["repo_files"] or {}).values())

    return {
        "synthetic_injected_gap_slots": len(gap_syms),
        "cs_observed_or_block_status": res_cs_blocked.get("status"),
        "cs_l2_proxy_status": res_cs_proxy.get("status"),
        "cs_funding_audit": res_cs_proxy.get("funding_audit"),
        "intra_l2_proxy_status": res_intra.get("status"),
        "intra_vp_source_mode": res_intra.get("vp_source_mode"),
        "evt_l2_fusion_status": res_evt.get("status"),
        "evt_dual_ledger_reconciled": bool(((res_evt.get("dual_ledger") or {}).get("reconciliation") or {}).get("reconciled")),
        "pair_23_locks_all_match": pair_locks_ok,
        "grant_template_check": grant_test,
        "canonical_334d_l2_specs": canonical_334d_specs,
        "total_planned_trials_334d": sum(int(x["estimated_trials"]) for x in canonical_334d_specs),
        "real_trials_consumed": 0,
        "peak_rss_mb_final": _peak_rss_mb(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--recovery-dir", default="/data/sigforge/research/cs_mapt_recovery")
    parser.add_argument("--evidence-dir", default="/data/sigforge/research/cs_mapt_evidence")
    parser.add_argument("--template", default=str(REPO_ROOT / "config/research/cs_mapt_workbench_l2_grant_template_linux.json"))
    parser.add_argument("--out", default=None, help="Optional JSON receipt output path")
    args = parser.parse_args(argv)

    recovery_dir = Path(args.recovery_dir)
    evidence_dir = Path(args.evidence_dir)
    template_path = Path(args.template)

    report = {
        "schema_version": "cs_mapt_cloud_readiness_preflight/1",
        "verified_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "real_trials_consumed": 0,
        "returns_read": False,
        "recovery_dir": str(recovery_dir),
        "evidence_dir": str(evidence_dir),
        "template_path": str(template_path),
        "manifest_and_partition_audit": _verify_manifests_and_partitions(recovery_dir, evidence_dir, template_path),
        "zero_return_loader_preflight": _zero_return_loader_preflight(recovery_dir),
        "isolated_synthetic_engineering": _isolated_synthetic_engineering_verify(template_path, recovery_dir),
    }

    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(text, encoding="utf-8")
    print(text)

    ok = (
        report["manifest_and_partition_audit"]["all_manifests_match"]
        and report["manifest_and_partition_audit"]["all_partitions_match"]
        and report["zero_return_loader_preflight"]["first_round_334d"]["hourly_symbols"] == 20
        and report["zero_return_loader_preflight"]["full_recovered_370d"]["hourly_symbols"] == 20
        and report["isolated_synthetic_engineering"]["cs_observed_or_block_status"] == "BLOCKED_MISSING_FUNDING_OBSERVATIONS"
        and report["isolated_synthetic_engineering"]["cs_l2_proxy_status"] == "DONE"
        and report["isolated_synthetic_engineering"]["intra_l2_proxy_status"] == "DONE"
        and report["isolated_synthetic_engineering"]["evt_l2_fusion_status"] == "DONE"
        and report["isolated_synthetic_engineering"]["evt_dual_ledger_reconciled"] is True
        and report["isolated_synthetic_engineering"]["pair_23_locks_all_match"] is True
        and report["isolated_synthetic_engineering"]["grant_template_check"]["ephemeral_sign_roundtrip_ok"] is True
        and report["isolated_synthetic_engineering"]["grant_template_check"]["template_code_sha256_matches_live_repo"] is True
        and report["isolated_synthetic_engineering"]["grant_template_check"]["unsigned_reason"] == "WORKBENCH_UNSIGNED_TEMPLATE"
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
