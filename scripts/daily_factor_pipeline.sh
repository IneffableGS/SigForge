#!/usr/bin/env bash
# SigForge daily factor + alpha pipeline (cron / systemd timer)
# Usage: bash scripts/daily_factor_pipeline.sh
set -euo pipefail
cd "$(dirname "$0")/.."

echo "[1/6] universe refresh"
sf universe refresh

echo "[2/6] factor compute"
sf factor compute --profile factor_research --limit 80 --with-daily

echo "[3/6] factor leaderboard"
sf factor leaderboard --profile factor_research --save

echo "[4/6] scan + whitelist"
sf scan --profile live_alpha --dry-run --sync-whitelist --top 5

echo "[5/6] fill ingest"
sf admin fill-ingest

echo "[6/6] alpha report"
sf admin alpha-report
sf admin alpha-report --push-feishu

echo "done."
