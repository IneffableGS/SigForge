from __future__ import annotations

import json
from datetime import datetime, timezone


def build_notebook_payload(
    *,
    trace_id: str,
    symbol: str,
    regime: str,
    report_markdown: str,
    forecast: dict | None = None,
    scenario: dict | None = None,
) -> dict:
    """Jupyter-friendly analyze export (nbformat-compatible structure)."""
    cells = [
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [f"# SigForge Analyze — {symbol}\n", f"trace: `{trace_id}` · regime: `{regime}`\n"],
        },
        {"cell_type": "markdown", "metadata": {}, "source": [report_markdown]},
    ]
    if forecast:
        cells.append(
            {
                "cell_type": "code",
                "metadata": {},
                "source": [f"forecast = {json.dumps(forecast, ensure_ascii=False, indent=2)}"],
                "outputs": [],
            }
        )
    if scenario:
        cells.append(
            {
                "cell_type": "code",
                "metadata": {},
                "source": [f"scenario = {json.dumps(scenario, ensure_ascii=False, indent=2)}"],
                "outputs": [],
            }
        )
    return {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "sigforge": {
                "trace_id": trace_id,
                "exported_at": datetime.now(timezone.utc).isoformat(),
            },
        },
        "cells": cells,
    }
