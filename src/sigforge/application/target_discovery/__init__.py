"""Research Target Council package: multi-source market discovery and blind multi-seat selection."""
from sigforge.application.target_discovery.collectors import (
    LiveDiscoveryFetcher,
    make_live_fetcher,
    run_stage1_and_stage2,
)
from sigforge.application.target_discovery.council_seats import evaluate_finalists
from sigforge.application.target_discovery.minute_hydration import (
    hydrate_symbol_minute_klines,
    symbol_minute_coverage,
)
from sigforge.application.target_discovery.models import (
    SCORER_VERSION,
    SEAT_IDS,
    SEAT_META,
    SELECTION_BIAS_WARNING,
)
from sigforge.application.target_discovery.service import (
    build_backtest_handoff,
    council_overview,
    discover_targets,
    form_defaults,
    get_target_selection,
    prepare_backtest_handoff,
)
from sigforge.application.target_discovery.store import (
    TARGET_SELECTION_STORE,
    get_run,
    list_runs,
)

__all__ = [
    "LiveDiscoveryFetcher",
    "SCORER_VERSION",
    "SEAT_IDS",
    "SEAT_META",
    "SELECTION_BIAS_WARNING",
    "TARGET_SELECTION_STORE",
    "build_backtest_handoff",
    "council_overview",
    "discover_targets",
    "evaluate_finalists",
    "form_defaults",
    "get_run",
    "get_target_selection",
    "hydrate_symbol_minute_klines",
    "list_runs",
    "make_live_fetcher",
    "prepare_backtest_handoff",
    "run_stage1_and_stage2",
    "symbol_minute_coverage",
]
