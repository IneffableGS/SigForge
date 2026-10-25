# ARM64 research environment

> Decision: owner adopted the recommendation on 2026-10-25 (OI-24, follow-up to HG-OPEN-1025 experiment A). Measurements: `data/research/arm64_experiment_20261025/results.json` (local).

The main environment is x64 Python 3.11, which runs under emulation on this ARM64 machine. A second, ARM64-native environment (`.venv-arm64`, Python 3.12) is kept for speed:

| | x64 (main) | ARM64 (research) |
| --- | --- | --- |
| Compute (LightGBM, numpy, pandas, pure Python) | 1× | 1.3–2.7× |
| App start-up | 7.9 s | 2.6 s |
| `sf analyze BTC/USDT` | 29–32 s | 18–22 s |
| Full test suite (`-n 4`) | 10:26 | 5:18 |

## Use it for

- the development loop (`pytest`), backtests, exploratory research, heavy computation.

## Never use it for

- the order path, `sf serve-trading`, the trading runtime or the stream collectors: `ccxt` is pinned to 4.5.64 (2026-07-03) because newer releases need `cryptography` 50.x, which has no Windows ARM64 wheel, so recent exchange-API changes are missing;
- **governed evidence**: model artifacts for admission/promotion, validation evidence, qualification or certification material. Produce those in the main environment so their identity stays reproducible.
- anything needing `chromadb` (L6 memory falls back to an in-memory store) or `pyarrow` (research orderbook BBO parquet): neither installs on Windows ARM64.

Scheduled tasks and launchers resolve `python` from `PATH` (the x64 interpreter); `.venv-arm64` is not on `PATH`.

## Rebuild

Requires Visual Studio Build Tools with the MSVC ARM64 component.

```powershell
powershell -ExecutionPolicy Bypass -File scripts/dev/arm64/setup_arm64_env.ps1
.venv-arm64\Scripts\python.exe -m pytest -q -n 4 -m "not windows_only and not embedding_integration" --ignore=tests/test_tsfm_kronos_inference.py
```

Expected: everything passes except the chromadb- and pyarrow-dependent tests. `scripts/dev/arm64/constraints.txt` pins the main environment's versions of the numeric stack; it differs only where ARM64 has no wheel.

## Review monthly

Switch the main environment only when `cryptography` (via `ccxt`), `grpcio` and `pyarrow` ship Windows ARM64 wheels and the full suite and latency benchmark pass; that switch is its own decision.
