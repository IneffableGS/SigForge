#!/usr/bin/env bash
# P0: weekly execution-gap + ft health + walkforward
set -euo pipefail
cd "$(dirname "$0")/.."
stamp="$(date +%Y-%m-%d)"
mkdir -p data/ops

echo "[weekly] execution-gap"
sig-forge admin execution-gap | tee "data/ops/execution-gap-${stamp}.txt"

echo "[weekly] freqtrade-health"
sig-forge admin freqtrade-health | tee "data/ops/freqtrade-health-${stamp}.txt"

echo "[weekly] forecast-walkforward BTC/USDT"
sig-forge forecast-walkforward BTC/USDT | tee "data/ops/walkforward-btc-${stamp}.txt"

echo "done."
