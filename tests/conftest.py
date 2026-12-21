"""Shared pytest hooks."""

from __future__ import annotations

from decimal import Decimal
import os
from contextlib import contextmanager
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def requires_local_data(*rel_paths: str):
    """Skip when git-ignored local research data is absent (CI, fresh clones).

    These tests verify artifacts that exist only on the research machine
    (``data/``, ``data_runs/``); without them they would fail on a missing file
    instead of saying what they need.
    """
    missing = [p for p in rel_paths if not (REPO_ROOT / p).exists()]
    return pytest.mark.skipif(
        bool(missing), reason=f"git-ignored local data absent: {', '.join(missing)}"
    )


@pytest.fixture(scope="session", autouse=True)
def _cache_bootstrap_ml_artifacts(tmp_path_factory):
    """Train the offline bootstrap ml-direction artifacts once per session.

    Building an app on a fresh data dir trains six synthetic-data models
    (``ensure_ml_artifacts``: ~12 s of a ~15 s build under emulation). The
    synthetic bars and the trainer are deterministic (random_state=42), so for
    the same inputs the files are identical; later builds copy them instead of
    retraining. Tests that import ``ensure_ml_artifacts`` directly keep the real
    function. Set SIGFORGE_TEST_NO_BOOTSTRAP_CACHE=1 to disable.
    """
    if os.environ.get("SIGFORGE_TEST_NO_BOOTSTRAP_CACHE"):
        yield
        return
    import shutil

    from sigforge.layer2_forecast.training import bootstrap
    from sigforge.layer2_forecast.training.manifest import config_fingerprint

    real = bootstrap.ensure_ml_artifacts
    cache: dict[tuple, tuple[Path, list[str]]] = {}

    def cached(settings, *, symbols=None):
        pred = settings.forecast.prediction
        artifact_dir = Path(pred.artifact_dir)
        if (
            not pred.enabled
            or not pred.bootstrap_if_missing
            or bootstrap.ml_artifacts_present(artifact_dir)
            or (artifact_dir.exists() and any(artifact_dir.iterdir()))
        ):
            return real(settings, symbols=symbols)
        syms = tuple(symbols or list(settings.symbols) or ["BTC/USDT"])
        horizons = tuple(settings.forecast.multi_horizon.horizons or [settings.forecast.default_horizon])
        key = (config_fingerprint(settings), syms, horizons, pred.min_train_samples)
        if key in cache:
            source, created_names = cache[key]
            artifact_dir.mkdir(parents=True, exist_ok=True)
            for item in source.iterdir():
                shutil.copy2(item, artifact_dir / item.name)
            return [str(artifact_dir / name) for name in created_names]
        created = real(settings, symbols=symbols)
        source = tmp_path_factory.mktemp("bootstrap_ml_cache")
        for item in artifact_dir.iterdir():
            if item.is_file():
                shutil.copy2(item, source / item.name)
        cache[key] = (source, [Path(c).name for c in created])
        return created

    patcher = pytest.MonkeyPatch()
    patcher.setattr(bootstrap, "ensure_ml_artifacts", cached)
    yield
    patcher.undo()


@pytest.fixture(scope="session", autouse=True)
def _isolate_analysis_traces(tmp_path_factory):
    """Analysis traces default to the CWD-relative ``data/`` root, so every test that runs
    an analyze wrote into the repo's real data/traces (and raced the small-live isolation
    check). Point the trace store at a session tmp dir instead."""
    from sigforge.core.observability.analysis_trace.store import TRACE_ROOT_ENV

    previous = os.environ.get(TRACE_ROOT_ENV)
    os.environ[TRACE_ROOT_ENV] = str(tmp_path_factory.mktemp("analysis_traces"))
    yield
    if previous is None:
        os.environ.pop(TRACE_ROOT_ENV, None)
    else:
        os.environ[TRACE_ROOT_ENV] = previous


@pytest.fixture(scope="session", autouse=True)
def _isolate_default_cwd_data_stores(tmp_path_factory):
    """Prevent tests calling default CWD-relative data/ stores from polluting the repo worktree.

    Redirects unset/default ``data_dir=None`` in ``register_mainnet_analysis_sources`` and
    default ``persist_dir='data/sigforge_chroma'`` in ``ChromaMemoryStore`` into a session
    temp directory without altering Frozen Zone or Evidence Freeze source modules.
    """
    from sigforge.layer1_data.sources import registry as reg_mod

    iso_root = tmp_path_factory.mktemp("isolated_cwd_data")
    patcher = pytest.MonkeyPatch()

    orig_reg_mainnet = reg_mod.register_mainnet_analysis_sources
    orig_reg_futures = reg_mod.register_binance_futures_sources
    orig_reg_spot = reg_mod.register_binance_spot_sources

    def _isolated_reg_mainnet(hub, settings, *, data_dir=None):
        effective = data_dir if data_dir is not None else str(iso_root)
        return orig_reg_mainnet(hub, settings, data_dir=effective)

    def _isolated_reg_futures(hub, settings, *args, data_dir=None, **kwargs):
        effective = data_dir if data_dir is not None else str(iso_root)
        return orig_reg_futures(hub, settings, *args, data_dir=effective, **kwargs)

    def _isolated_reg_spot(hub, settings, *args, data_dir=None, **kwargs):
        effective = data_dir if data_dir is not None else str(iso_root)
        return orig_reg_spot(hub, settings, *args, data_dir=effective, **kwargs)

    patcher.setattr(reg_mod, "register_mainnet_analysis_sources", _isolated_reg_mainnet)
    patcher.setattr(reg_mod, "register_binance_futures_sources", _isolated_reg_futures)
    patcher.setattr(reg_mod, "register_binance_spot_sources", _isolated_reg_spot)

    try:
        from sigforge.layer6_memory.chroma_store import ChromaMemoryStore

        orig_chroma_init = ChromaMemoryStore.__init__

        def _isolated_chroma_init(self, persist_dir=None, *args, **kwargs):
            if persist_dir is not None:
                p = Path(persist_dir)
                if not p.is_absolute() and p.parts and p.parts[0] == "data":
                    persist_dir = str(iso_root / p)
            return orig_chroma_init(self, persist_dir, *args, **kwargs)

        patcher.setattr(ChromaMemoryStore, "__init__", _isolated_chroma_init)
    except Exception:
        pass

    yield
    patcher.undo()


def pytest_collection_modifyitems(config, items):
    # GitHub-hosted runners get HTTP 451 from api.binance.com; network tests run
    # wherever Binance is reachable (the research machine) and skip in CI.
    if not os.environ.get("CI"):
        return
    skip = pytest.mark.skip(reason="network test: api.binance.com is unreachable from CI runners")
    for item in items:
        if "network" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def _shutdown_default_executor():
    """Deterministically shut down each test loop's default executor.

    ``asyncio.to_thread`` lazily creates the loop's default ThreadPoolExecutor
    with non-daemon threads that persist after the loop closes (pytest-asyncio
    1.3.0 does not shut it down). Paper-app analyze paths use to_thread
    (ohlcv/funding/open-interest), so hundreds of leaked executor threads
    accumulate across a full suite, later delaying to_thread submissions past
    source timeouts (observed ccxt/pilot_enablement full-suite failures).
    Shutting the executor down at loop teardown makes thread lifecycle
    deterministic instead of masking symptoms.
    """
    yield
    import asyncio

    try:
        loop = asyncio.get_event_loop()
    except Exception:
        return
    if loop is None or loop.is_closed():
        return
    try:
        loop.run_until_complete(loop.shutdown_default_executor())
    except (RuntimeError, ValueError):
        pass


@pytest.fixture(autouse=True)
def _guard_timesfm_weight_load(request, monkeypatch):
    """Prevent loading 200M TimesFM weights during routine unit tests (OOM on Windows)."""
    if request.node.get_closest_marker("timesfm_integration"):
        return
    from sigforge.layer2_forecast.training import timesfm_inference as tfm

    monkeypatch.setattr(tfm, "_LOAD_ATTEMPTED", False)
    monkeypatch.setattr(tfm, "_RUNTIME", None)
    monkeypatch.setattr(tfm, "_LOAD_ERROR", None)

    def _skip_load(**_kwargs):
        tfm._LOAD_ERROR = "skipped in unit tests (use @pytest.mark.timesfm_integration)"
        return None

    monkeypatch.setattr(tfm, "_load_timesfm_runtime", _skip_load)


@pytest.fixture(autouse=True)
def _guard_local_embedding_download(request, monkeypatch):
    """Stop app-building tests from fetching the local embedding model from HF Hub.

    ``resolve_embedding_client`` with the default ``embedding_backend="auto"`` calls
    ``LocalEmbeddingClient._ensure_model()`` at startup, which downloads a
    sentence-transformers checkpoint (network, slow, hangs offline). Routine unit
    tests do not need semantic embeddings, so force the probe to fail fast -> the
    resolver degrades to ``disabled`` (or ``openai`` when a key is present).

    Tests that genuinely exercise the local embedding backend must opt out with
    ``@pytest.mark.embedding_integration``.
    """
    if request.node.get_closest_marker("embedding_integration"):
        return
    from sigforge.layer6_memory import embedding as emb

    def _skip_ensure(self) -> bool:  # noqa: ANN001
        self._load_error = (
            "skipped in unit tests (use @pytest.mark.embedding_integration)"
        )
        return False

    monkeypatch.setattr(emb.LocalEmbeddingClient, "_ensure_model", _skip_ensure)


def seed_execution_truth_ok(repo) -> None:
    """Persist an Execution Truth snapshot marked verified (Safety Gate allow)."""
    repo.save_execution_truth_state(
        type(
            "R",
            (),
            {
                "truth_verified": True,
                "opens_blocked": False,
                "recovery_state": "synced",
                "reconciliation": type("C", (), {"passed": True, "sev1_count": 0})(),
                "recover_count": 0,
                "symbols_synced": (),
                "error": None,
            },
        )()
    )


def seed_safety_normal(repo):
    """Persist Safety NORMAL so the Trading Safety Gate does not fail-closed."""
    from sigforge.layer5_execution.safety import SafetyStateMachine

    return SafetyStateMachine(repo)


@pytest.fixture(autouse=True)
def _set_test_api_key(monkeypatch):
    """Provide a test API key so existing API tests keep working under default-deny."""
    monkeypatch.setenv("SIGFORGE_API_KEY", "test-secret-key")


# Secrets a developer .env provides. Code paths such as the CLI main() load .env
# into os.environ; without this, real LLM / exchange keys would leak into every
# later test in the same worker (real LLM calls, real credentials).
_DOTENV_SECRETS = (
    "LLM_API_KEY",
    "LLM_MODEL",
    "OPENAI_API_KEY",
    "OPENAI_BASE_URL",
    "ANTHROPIC_API_KEY",
    "BINANCE_API_KEY",
    "BINANCE_API_SECRET",
    "BINANCE_DEMO_API_KEY",
    "BINANCE_DEMO_API_SECRET",
    "BINANCE_MAINNET_API_KEY",
    "BINANCE_MAINNET_API_SECRET",
    "COINALYZE_API_KEY",
    "CRYPTOQUANT_API_KEY",
    "ETHERSCAN_API_KEY",
    "FRED_API_KEY",
    "SANTIMENT_API_KEY",
)
# HF_TOKEN / HUGGINGFACE_HUB_TOKEN stay: they only authenticate public model
# downloads (Kronos), and removing them makes those downloads slow.


@contextmanager
def scrubbed_dotenv_secrets():
    """Remove developer secrets, then drop any set inside the block and restore the originals.

    monkeypatch.delenv cannot do this: it records nothing for an absent name, so a
    value loaded mid-test would survive into the next test.
    """
    saved = {name: os.environ.pop(name) for name in _DOTENV_SECRETS if name in os.environ}
    try:
        yield
    finally:
        for name in _DOTENV_SECRETS:
            os.environ.pop(name, None)
        os.environ.update(saved)


@pytest.fixture(autouse=True)
def _scrub_dotenv_secrets(request):
    """Start each test without developer secrets and remove any loaded during it."""
    if request.node.get_closest_marker("embedding_integration"):
        yield
        return
    with scrubbed_dotenv_secrets():
        yield


def make_paper_trading_context(**overrides):
    """Build a paper-mode TradingContext (gate treats paper as non-hard)."""
    from sigforge.contracts.trading_context import (
        CapitalLimit,
        ExecutionBackend,
        TradingContext,
        TradingMode,
    )
    from sigforge.contracts.trading_state import TradingState

    base = dict(
        mode=TradingMode.PAPER,
        venue="paper",
        execution_backend=ExecutionBackend.NATIVE,
        risk_profile="paper_default",
        approval_policy="auto",
        capital_limit=CapitalLimit(
            min_usdt=Decimal("0"), max_usdt=Decimal("1000000")
        ),
        allow_real_order=False,
        kill_switch=False,
        trading_state=TradingState.NORMAL,
    )
    base.update(overrides)
    return TradingContext(**base)


# Deterministic CI-safe fake credentials (presence-validation only).
# Explicitly non-secret test values; injected into the test process env only
# (never into .env / GitHub Secrets), and only when the real env is absent.
_FAKE_DEMO_API_KEY = "ci-fake-demo-key-not-a-real-secret"
_FAKE_DEMO_API_SECRET = "ci-fake-demo-secret-not-a-real-secret"
_FAKE_MAINNET_API_KEY = "ci-fake-mainnet-key-not-a-real-secret"
_FAKE_MAINNET_API_SECRET = "ci-fake-mainnet-secret-not-a-real-secret"


@pytest.fixture
def binance_fake_demo_credentials(monkeypatch):
    """Provide BINANCE_DEMO_* presence for app-construction tests (no venue
    calls). Never overrides real process env vars."""
    if not os.environ.get("BINANCE_DEMO_API_KEY"):
        monkeypatch.setenv("BINANCE_DEMO_API_KEY", _FAKE_DEMO_API_KEY)
    if not os.environ.get("BINANCE_DEMO_API_SECRET"):
        monkeypatch.setenv("BINANCE_DEMO_API_SECRET", _FAKE_DEMO_API_SECRET)


@pytest.fixture
def binance_fake_mainnet_credentials(monkeypatch):
    """Provide BINANCE_MAINNET_* presence for preflight-gate tests (probe
    disabled, no venue calls). Never overrides real process env vars."""
    if not os.environ.get("BINANCE_MAINNET_API_KEY"):
        monkeypatch.setenv("BINANCE_MAINNET_API_KEY", _FAKE_MAINNET_API_KEY)
    if not os.environ.get("BINANCE_MAINNET_API_SECRET"):
        monkeypatch.setenv("BINANCE_MAINNET_API_SECRET", _FAKE_MAINNET_API_SECRET)


@pytest.fixture(autouse=True)
def _no_real_kronos_weights(request, monkeypatch):
    """Tests run the Kronos fallback, as CI does without the weights (CHG-2026-11-051).

    21 analyze-path tests loaded the real weights of this frozen, unqualified model in a background thread; under
    xdist on Windows that crashed workers (access violation in torch / safetensors) or exhausted memory in two of
    three full runs on 2026-11-06, each time blaming whatever test the worker ran next. A test that needs the
    real loader says so with ``@pytest.mark.kronos_real``; ``tests/test_tsfm_kronos_inference.py`` keeps it too.
    """
    if request.node.get_closest_marker("kronos_real") or request.node.path.name == "test_tsfm_kronos_inference.py":
        yield
        return
    from sigforge.layer2_forecast.models import kronos

    real = kronos.KronosForecastModel._ensure_predictor

    def _fallback_only(self):
        if self._predictor is None and self._load_error is None:
            self._load_error = "real Kronos weights are not loaded in tests"
            return False
        return real(self)

    monkeypatch.setattr(kronos.KronosForecastModel, "_ensure_predictor", _fallback_only)
    yield
