"""Owner-only CLI tool to cryptographically sign the unified CS-MAPT L2 workbench grant.

Usage (executed directly by the owner IneffableGS using a Windows ACL-protected key file):
    .venv\\Scripts\\python.exe -B scripts/governance/sign_cs_mapt_workbench_grant.py `
      --owner IneffableGS --days 30 --key-file C:\\ProgramData\\SigForge\\secrets\\owner_signing.key

Writes ``docs/governance/cs_mapt_workbench_l2_owner.json`` with:
  - Live ``code_sha256`` fingerprints of all 5 workbench auth/schema/runner modules,
  - Verified ``data_fingerprints`` of the recovered 20-symbol manifests,
  - Out-of-band HMAC-SHA256 ``owner_attestation`` bound to canonical ``payload_sha256``.

Never executed automatically by AI agents; never echoes, prints, or commits the signing secret.
"""
from __future__ import annotations

import argparse
import getpass
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from sigforge.application import cs_mapt_workbench_auth as wb_auth  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sign unified CS-MAPT L2 workbench grant (owner only)")
    parser.add_argument("--owner", required=True, help="Real owner identity (e.g. IneffableGS)")
    parser.add_argument("--days", type=int, default=30, help="Validity window in days (default: 30; ignored if --expires-at is set)")
    parser.add_argument(
        "--expires-at",
        default=None,
        help="Fixed UTC ISO expiration timestamp (required for amendment contracts so expiry is never extended)",
    )
    parser.add_argument("--max-trials", type=int, default=30, help="Total L2 trial budget for this grant (default: 30)")
    parser.add_argument(
        "--template",
        default=str(ROOT / wb_auth.TEMPLATE_RELPATH),
        help="Unsigned template JSON path (default: config/research/cs_mapt_workbench_l2_grant_template.json)",
    )
    parser.add_argument(
        "--key-file",
        default=None,
        help="Path to Windows ACL-protected owner key file outside the repository (preferred over env var)",
    )
    parser.add_argument(
        "--output",
        default=str(ROOT / wb_auth.GRANT_RELPATH),
        help="Destination path (default: docs/governance/cs_mapt_workbench_l2_owner.json)",
    )
    parser.add_argument(
        "--supersede-active",
        action="store_true",
        help="Allow replacing an active grant ONLY when grant_id or code_sha256 has changed (never overwrites an identical active amendment)",
    )
    parser.add_argument(
        "--force-overwrite",
        action="store_true",
        help="Explicitly overwrite an already active matching grant (disabled by default)",
    )
    args = parser.parse_args(argv)

    signing_key: str | None = None
    if args.key_file:
        kf = Path(args.key_file)
        if not kf.is_file():
            print(f"ERROR: key file not found: {kf}", file=sys.stderr)
            return 2
        signing_key = kf.read_text(encoding="utf-8-sig").strip()
    if not signing_key:
        signing_key = wb_auth.resolve_owner_signing_key()
    if not signing_key:
        signing_key = getpass.getpass("Enter SIGFORGE_OWNER_SIGNING_KEY (not echoed): ").strip()
    if not signing_key:
        print("ERROR: empty signing key; aborted.", file=sys.stderr)
        return 2

    template = json.loads(Path(args.template).read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    live_code_sha = wb_auth.compute_code_fingerprints(ROOT)
    out_path = Path(args.output)

    prior_used = max(0, int(template.get("prior_trials_consumed") or 0))
    if args.max_trials < 1 or prior_used + int(args.max_trials) > wb_auth.CAMPAIGN_TRIAL_CAP:
        print(
            f"ERROR: prior_trials_consumed ({prior_used}) + max_trials ({args.max_trials}) exceeds immutable campaign cap ({wb_auth.CAMPAIGN_TRIAL_CAP}).",
            file=sys.stderr,
        )
        return 2

    if out_path.is_file() and not args.force_overwrite:
        try:
            existing = json.loads(out_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            existing = {}
        if isinstance(existing, dict) and existing.get("signature_status") == "OWNER_SIGNED":
            att_ok, _ = wb_auth.verify_owner_attestation(existing, signing_key=signing_key)
            same_id = existing.get("grant_id") == template.get("grant_id")
            same_code = existing.get("code_sha256") == live_code_sha
            if att_ok and same_id and same_code:
                print(
                    f"REFUSED_OVERWRITE: active matching grant already exists at {out_path} "
                    f"(grant_id={existing.get('grant_id')}); pass --force-overwrite only if intentionally rotating.",
                    file=sys.stderr,
                )
                return 3
            if att_ok and not args.supersede_active:
                print(
                    f"REFUSED_OVERWRITE: active signed grant exists at {out_path} "
                    f"(grant_id={existing.get('grant_id')}); pass --supersede-active to legally supersede with a new amendment.",
                    file=sys.stderr,
                )
                return 3

    template["status"] = "ACTIVE_OWNER_SIGNED"
    template["signature_status"] = "OWNER_SIGNED"
    template["owner"] = args.owner.strip()
    template["signed_by"] = args.owner.strip()
    template["signed_at_utc"] = now.isoformat()
    template["not_before"] = now.isoformat()
    if args.expires_at:
        exp_dt = datetime.fromisoformat(args.expires_at.strip())
        if exp_dt.tzinfo is None:
            exp_dt = exp_dt.replace(tzinfo=timezone.utc)
        if exp_dt <= now:
            print(f"ERROR: --expires-at ({exp_dt.isoformat()}) must be in the future.", file=sys.stderr)
            return 2
        template["expires"] = exp_dt.isoformat()
    else:
        template["expires"] = (now + timedelta(days=args.days)).isoformat()
    template["budget"]["max_trials"] = int(args.max_trials)
    template["total_campaign_cap"] = wb_auth.CAMPAIGN_TRIAL_CAP
    template["allowed_modes"] = ["L2"]
    template["code_sha256"] = live_code_sha

    payload_sha = wb_auth.compute_grant_payload_sha256(template)
    hmac_hex = wb_auth.compute_owner_hmac(payload_sha, signing_key)
    template["owner_attestation"] = {
        "scheme": wb_auth.ATTESTATION_SCHEME,
        "payload_sha256": payload_sha,
        "hmac_sha256": hmac_hex,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(template, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Signed L2 grant written to {out_path}")
    print(f"  grant_id       : {template.get('grant_id')}")
    print(f"  owner          : {template['owner']}")
    print(f"  valid          : {template['not_before']} -> {template['expires']}")
    print(f"  max_trials     : {template['budget']['max_trials']} (prior={prior_used}, campaign_cap={wb_auth.CAMPAIGN_TRIAL_CAP})")
    print(f"  code_files     : {len(live_code_sha)}")
    print(f"  payload_sha256 : {payload_sha}")
    print(f"  note           : ensure {wb_auth.OWNER_KEY_ENV} (or {wb_auth.OWNER_KEY_FILE_ENV}) is set in the SigForge backend environment.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
