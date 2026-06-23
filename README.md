# SigForge

**Crypto Analysis OS** — 左脑时序预测、右脑叙事研究、多 Agent 合议决策，可选门控执行。

**Data policy (Option A):** `analyze` / `brief` / `forecast-walkforward` 始终使用 **mainnet** 行情；`trade --testnet` 仅影响下单执行。

> **Risk notice:** For research and education only. Live trading carries risk of loss.

## 三个主命令

```powershell
sig-forge analyze BTC/USDT              # 决策仪表盘（L1→L4，不执行）
sig-forge forecast-walkforward BTC/USDT # L2 预测历史滚动评估
sig-forge trade BTC/USDT --confirm      # 分析 + L5 门控执行
```

运维工具：`sig-forge admin doctor` · `admin forecast-eval` · `admin backtest` · …

## Install

```powershell
cd SigForge
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev,api]"

copy .env.example .env
```

## 更多 CLI

```powershell
sig-forge brief BTC/USDT ETH/USDT
sig-forge admin outcomes
sig-forge admin leaderboard
sig-forge admin freqtrade-export BTC/USDT --out data/freqtrade_signal.json
sig-forge admin finrl-experiment --json
```

顶层 `backtest` / `doctor` 等仍可用（legacy 别名）。

## HTTP API

```powershell
uvicorn sigforge.api.app:app --reload
```

## Configuration

| File | Purpose |
|------|---------|
| `config/sigforge.yaml` | Exchange, forecast models, data providers |
| `config/sigforge_risk.yaml` | Hard risk limits |
| `config/sigforge_regime_weights.yaml` | Per-regime agent weights |

## Architecture

```
L1 Data → L2 Forecast (左脑, Regime Router) → L3 Research → L4 Council → L5 Execution
              ↑ L3.5 Scenario (MiroFish-lite)
```

详见 `docs/superpowers/specs/2026-06-22-sigforge-strategy-v2.md`。

## Tests

```powershell
pytest -q
```

## License

MIT
