# SigForge

Gated multi-agent crypto trading pipeline: market data → forecast → research → decision → execution, with hard risk controls and full event trace replay.

**Data policy (Option A):** `analyze` / `brief` always use **mainnet** real market data. `trade --testnet` only affects order execution.

> **Risk notice:** For research and education only. Live trading carries risk of loss.

## Install

```powershell
cd SigForge
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev,api]"

copy .env.example .env
# Edit .env — BINANCE_API_KEY / BINANCE_API_SECRET for testnet
```

## CLI

```powershell
sig-forge doctor BTC/USDT
sig-forge analyze BTC/USDT              # Markdown 决策仪表盘（默认）
sig-forge analyze BTC/USDT --brief      # 一行结论
sig-forge analyze BTC/USDT --push       # 推送到飞书 Webhook
sig-forge brief BTC/USDT ETH/USDT       # 市场简报
sig-forge trade BTC/USDT --confirm      # L1→L5 门控执行
sig-forge backtest BTC/USDT             # 趋势规则回测
sig-forge outcomes                      # 评估历史信号准确率
sig-forge leaderboard                   # Agent 胜率榜
```

## HTTP API

```powershell
uvicorn sigforge.api.app:app --reload
# GET  /health  /metrics  /leaderboard
# POST /analyze  /trade  /brief  /backtest  /outcomes/evaluate
```

## Configuration

| File | Purpose |
|------|---------|
| `config/sigforge.yaml` | Exchange profile, symbols, cache TTL |
| `config/sigforge_risk.yaml` | Hard risk limits |
| `config/sigforge_regime_weights.yaml` | Per-regime agent weights (L7 tuner) |

Runtime data: `data/sigforge.db`, `data/sigforge_events.db`, `data/audit/`.

## Architecture

Seven layers (L1 data → L7 evolution) connected by an in-process EventBus with `trace_id` replay.

```
L1 MarketDataHub → L2 Forecast → L3 Research → L4 Decision → L5 Execution
                                                      ↓
                                              L6 Memory ← L7 Evolution
```

## Tests

```powershell
pytest -v
```

## License

MIT
