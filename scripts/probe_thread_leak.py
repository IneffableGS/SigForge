"""Diagnostic: do repeated paper-app builds/analyzes leak threads into the
default asyncio executor (suspected ccxt-test contamination mechanism)?"""

from __future__ import annotations

import asyncio
import threading
from pathlib import Path

from sigforge.application.factory import AnalyzeService, build_paper_app
from sigforge.core.config.settings import (
    AlphaDecisionSettings,
    AlphaSettings,
    EventSettings,
    SigForgeSettings,
)


def _settings() -> SigForgeSettings:
    return SigForgeSettings(
        alpha=AlphaSettings(
            decision=AlphaDecisionSettings(integration_mode="enhance")
        ),
        event=EventSettings(
            ledger_projector_v1=True,
            production_event_wiring_v1=True,
        ),
    )


async def _main() -> None:
    before = threading.active_count()
    print(f"threads before: {before}")
    for i in range(4):
        data_dir = Path(f"data/thread_probe_{i}")
        app = build_paper_app(
            data_dir=data_dir,
            with_execution=True,
            static_data=True,
            settings=_settings(),
        )
        await AnalyzeService(app).analyze("BTC/USDT")
    after = threading.active_count()
    print(f"threads after 4 builds+analyzes: {after} (delta {after - before})")
    for t in threading.enumerate():
        if t is not threading.main_thread():
            print(f"  thread: {t.name} daemon={t.daemon}")


asyncio.run(_main())
