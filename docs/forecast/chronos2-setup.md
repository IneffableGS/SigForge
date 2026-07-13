# Amazon Chronos-2

SigForge registers `chronos-2` via the official `chronos-forecasting` package (Amazon Chronos-2).

## Install

```bash
pip install -e ".[chronos]"
# or
pip install chronos-forecasting
```

First inference downloads `amazon/chronos-2` from HuggingFace (~120M params). Prefer GPU (`device: cuda`) when available; CPU works but is slower.

## Config

```yaml
forecast:
  models:
    - chronos-2
  chronos2:
    enabled: true
    repo_id: amazon/chronos-2
    device: cpu
    max_context: 512
```

Do **not** use model id `chronos` — that legacy id was a fake TimesFM alias and is rejected by the registry.

## Behavior

- Success: `details.engine` = `chronos-2`
- Missing package / load failure: `heuristic_fallback` + `chronos_error`

## Verify

```bash
sf admin doctor --model-health-runtime
sf analyze BTC/USDT --profile watch_fast
```
