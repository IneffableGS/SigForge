#!/usr/bin/env bash
# P0: daily alpha-report + JSON snapshot + Feishu
set -euo pipefail
cd "$(dirname "$0")/.."
stamp="$(date +%Y-%m-%d)"
mkdir -p data/ops

echo "[daily] alpha-report"
sig-forge admin alpha-report

echo "[daily] alpha-report json snapshot"
sig-forge admin alpha-report --json > "data/ops/alpha-report-${stamp}.json"

echo "[daily] feishu sample progress"
sig-forge admin alpha-report --push-feishu

echo "done."
