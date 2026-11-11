"""Check a proposed expression factor (HG-FACTOR-PROPOSAL-1111, CHG-2026-11-069; research only).

Runs ``layer7_evolution.research.factor_proposal_validation.validate`` and prints its report as JSON: the
expression's static facts, coverage, degenerate weeks, similarity to the library's factors and the truncation
check. It reads factor values only, never a forward return, so it is not a trial and writes nothing. The
backend calls it as a subprocess (``application.factor_proposals.run_validation``) so that no numeric work
runs in a request thread; it can also be run by hand.

Exit code 0: a report was printed (it may list problems). 2: the checks could not run (research data missing);
the JSON then is ``{"unavailable": "<reason>"}``.

Usage:
    python scripts/research/factor_proposal.py validate --expression "log(oi_value / delay(oi_value, 28))"
    echo {"expression": "...", "expression_set": "v1"} | python scripts/research/factor_proposal.py validate --stdin
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sigforge.layer7_evolution.research.factor_proposal_validation import ValidationUnavailable, validate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("validate",))
    parser.add_argument("--expression")
    parser.add_argument("--set", dest="set_version", default="v1")
    parser.add_argument("--stdin", action="store_true", help="read {expression, expression_set} as JSON from stdin")
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args(argv)
    expression, set_version = args.expression, args.set_version
    if args.stdin:
        body = json.loads(sys.stdin.read())
        expression, set_version = body.get("expression"), body.get("expression_set") or set_version
    if not isinstance(expression, str):
        parser.error("give --expression or --stdin")
    try:
        report = validate(Path(args.data_dir), expression, set_version=set_version)
    except ValidationUnavailable as exc:
        print(json.dumps({"unavailable": str(exc)}))
        return 2
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
