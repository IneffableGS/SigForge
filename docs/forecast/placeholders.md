# Forecast model IDs

| ID | Class | Status | Notes |
|----|-------|--------|-------|
| `kronos-small` | `KronosForecastModel` | **default (Plan A)** | NeoQuasar Kronos via `[forecast]` + repo clone |
| `macro-timesfm` | `MacroTimesFmModel` | optional | Google TimesFM 2.5; `timesfm.enabled: true` |
| `chronos-2` | `Chronos2ForecastModel` | optional | Amazon Chronos-2; `chronos2.enabled: true` |
| `timegpt` | `TimeGPTForecastModel` | optional | Nixtla TimeGPT + API key |
| `chronos` | — | **invalid** | Legacy fake alias; registry skips with a warning |

## Default (CPU / 16GB — Plan A)

```yaml
forecast:
  models:
    - heuristic
    - structural
    - ml-direction
    - kronos-small
  kronos:
    enabled: true
  timesfm:
    enabled: false
  chronos2:
    enabled: false
```

## Optional: TimesFM 2.5

```yaml
forecast:
  models:
    - macro-timesfm
  timesfm:
    enabled: true
```

```bash
pip install -e ".[timesfm]"
```

## Optional: Chronos-2

```yaml
forecast:
  models:
    - chronos-2
  chronos2:
    enabled: true
```

```bash
pip install -e ".[chronos]"
```

See [kronos-setup.md](kronos-setup.md), [timesfm-setup.md](timesfm-setup.md), [chronos2-setup.md](chronos2-setup.md).
