#!/usr/bin/env bash
# P0: ingest Freqtrade fills (cron every 5-15 min)
set -euo pipefail
cd "$(dirname "$0")/.."
sig-forge admin fill-ingest
