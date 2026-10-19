# Final Mainline Closure (DRAFT — NOT APPROVED)

Status: I6 VERIFIED ON ISOLATED LINE; MAINLINE INTEGRATION DEFERRED WITH EVIDENCE (superset WIP present).

Target line: work/i6 @41b89ff (parent 293a5fc = live remote master, verified). No rebase needed; remote unmoved.

Key finding: main-workspace WIP ohlcv.py already carries a semantic SUPERSET of the I6 2-line change: typed self.market_type with or-spot fallback + futures->future factory normalization + fetch_server_time_ms. Merging I6 market hunk into main would DOWNGRADE the WIP. Seam + 2 test files have no main counterpart (absent, no overlap).

Decision: keep 41b89ff as the verified slice; do NOT merge into main workspace (would regress WIP and violate WIP protection). Formal mainline adoption waits for WIP-R1 charter / S1-S4 ruling, which will subsume both.

Tests: 22 passed exit 0 post-commit (6 I6 + 16 registry, executed). decision-5 pre-existing NOT re-run; vs02b NOT RUN.

Limits retained: market_type = config intent; seam idempotency = producer; owners pending.

Protection: main ecb6884 + S1-S4 (4 staged) intact; R1 760ea30 intact; Frozen ZERO-DIFF; H03/RG/WP untouched; NO PUSH.

Next: single — WIP-R1 charter decision; I6 needs no re-audit. I6 integration is NOT system completion nor trading authorization.

