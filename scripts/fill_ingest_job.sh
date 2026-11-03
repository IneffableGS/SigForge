#!/usr/bin/env bash
# Ingest Freqtrade fills (cron every 5-15 min)
set -euo pipefail
cd "$(dirname "$0")/.."
sf admin fill-ingest
