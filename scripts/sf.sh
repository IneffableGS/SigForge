#!/usr/bin/env bash
# SigForge ops wrapper (Unix) — sf status|ingest|daily or passthrough via `sf` CLI
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

run_sf() {
  if command -v sf >/dev/null 2>&1; then
    sf "$@"
  elif command -v sig-forge >/dev/null 2>&1; then
    sig-forge "$@"
  else
    python -m sigforge.cli.main "$@"
  fi
}

ACTION="${1:-help}"
shift || true

case "$ACTION" in
  help|-h|--help)
    cat <<'EOF'
sf ops (Unix)

  status    fill-ingest + alpha-report summary
  ingest    fill-ingest once
  daily     daily-alpha
  *         passthrough to the sf CLI (sf analyze BTC/USDT, etc.)

Windows-only: serve, start, stop, cron-on, cron-off — use sf.ps1 or sf on Windows.
EOF
    ;;
  status)
    echo "=== fill-ingest ==="
    run_sf admin fill-ingest
    echo ""
    echo "=== alpha-report ==="
    run_sf admin alpha-report
    ;;
  ingest)
    run_sf admin fill-ingest "$@"
    ;;
  daily)
    run_sf admin daily-alpha "$@"
    ;;
  *)
    run_sf "$ACTION" "$@"
    ;;
esac
