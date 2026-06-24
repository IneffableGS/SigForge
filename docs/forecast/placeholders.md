# Forecast model placeholders

`layer2_forecast/models/placeholders.py` retains Chronos/TimesFM adapter IDs.

| ID | Class | Status | Notes |
|----|-------|--------|-------|
| `chronos` | `ChronosForecastModel` | timesfm/heuristic fallback | Amazon Chronos slot |
| `timesfm` | `TimesFMForecastModel` | live or fallback | Google TimesFM when installed |
| `timegpt` | `TimeGPTForecastModel` | **live with API key** | Nixtla TimeGPT via `NIXTLA_API_KEY`; heuristic fallback |

Enable TimeGPT in `config/sigforge.yaml`:

```yaml
forecast:
  models:
    - timegpt
  timegpt:
    enabled: true
    freq: H
```

Install: `pip install sigforge[timegpt]`

Joint multi-horizon training:

```bash
sig-forge forecast-train BTC/USDT --joint --all-horizons
```

Produces `{symbol}_joint.joblib` with `horizon_norm` feature.

FinRL / GPU position sizing:

```bash
pip install sigforge[finrl]
sig-forge admin finrl-experiment --json
```

Uses Stable-Baselines3 PPO on CUDA when available.
