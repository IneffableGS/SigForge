"""R2 certification window — single source of truth.

Human-approved redefinition (2026-08-22, see
``docs/audits/2026-08-22-r2-certification-window-redefinition.md``):
the certification window moves from the unreachable
``2025-01-01..2026-08-21`` to the Binance official Futures bookTicker
archive window ``2023-06-01..2024-03-29`` (clean, complete UTC days for
all 19 panel symbols). Route A->C: Binance official historical BBO +
forward self-collection. No paid historical data is used.
"""

from __future__ import annotations

from datetime import datetime, timezone


R2_WINDOW_START = datetime(2023, 6, 1, tzinfo=timezone.utc)
# Inclusive end: last millisecond of 2024-03-29 UTC.
R2_WINDOW_END = datetime(2024, 3, 29, 23, 59, 59, 999000, tzinfo=timezone.utc)
R2_WINDOW_START_MS = int(R2_WINDOW_START.timestamp() * 1000)
R2_WINDOW_END_MS = int(R2_WINDOW_END.timestamp() * 1000)
R2_WINDOW_LABEL = "2023-06-01..2024-03-29"
# Out-of-sample split for the certification probe protocol (last ~25% of the
# window); the candidate evaluation must force >=1 probe into OOS.
R2_OOS_START = datetime(2024, 1, 1, tzinfo=timezone.utc)
R2_OOS_START_MS = int(R2_OOS_START.timestamp() * 1000)


def r2_window_days() -> int:
    """Inclusive number of UTC days in the certification window."""
    start = datetime.fromtimestamp(R2_WINDOW_START_MS / 1000, tz=timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    end = datetime.fromtimestamp(R2_WINDOW_END_MS / 1000, tz=timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return (end - start).days + 1
