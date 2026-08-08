# Freqtrade + SigForge 集成

SigForge 在 `execution.backend=freqtrade` 时将交易意图写入 SignalBridge SQLite；Freqtrade 独立进程运行 `SigForgeSignalStrategy` 消费信号并回写 `fill_events`。

## 前置条件

- Python 3.11+
- SigForge 已配置 `config/sigforge.yaml` 中 `execution.freqtrade` 块
- Binance API Key（testnet 或 live）

## 安装 Freqtrade

在项目根目录：

```powershell
pip install freqtrade
```

或安装 SigForge 可选依赖（仅文档说明，CI 不强制）：

```powershell
pip install -e ".[freqtrade]"
```

## 目录布局

```
freqtrade/
  user_data/
    strategies/
      SigForgeSignalStrategy.py
    config/
      sigforge_testnet.json
      sigforge_live.json
data/
  sigforge_signals.db    # SignalBridge（SigForge 写入，FT 消费）
```

## 配置 API Key

编辑对应 JSON 配置，填入 exchange key/secret：

- Testnet：`freqtrade/user_data/config/sigforge_testnet.json`（`sandbox: true`）
- Live：`freqtrade/user_data/config/sigforge_live.json`

环境变量 `SIGFORGE_SIGNAL_BRIDGE` 可覆盖 bridge 路径（默认 `data/sigforge_signals.db`）。

## 启动交易

### 方式 1：SigForge CLI（打印命令）

```powershell
# testnet
sig-forge admin freqtrade-start --testnet   # DEPRECATED：classic testnet 已退役（freqtrade 非主执行路径）

# live
sig-forge admin freqtrade-start --live
```

复制输出命令，在**项目根目录**执行。

### 方式 2：直接运行 Freqtrade

```powershell
freqtrade trade `
  --config freqtrade/user_data/config/sigforge_testnet.json `
  --strategy SigForgeSignalStrategy `
  --strategy-path freqtrade/user_data/strategies
```

## 健康检查

```powershell
sig-forge admin freqtrade-health
```

输出 bridge 路径、pending 队列深度；若 `execution.freqtrade.process=external` 会提示需自行管理 FT 进程。

## 回测

```powershell
sig-forge admin freqtrade-backtest
```

若 `freqtrade` 不在 PATH，CLI 会打印手动命令。有 Freqtrade 时会执行：

```powershell
freqtrade backtesting `
  --config freqtrade/user_data/config/sigforge_testnet.json `
  --strategy SigForgeSignalStrategy `
  --strategy-path freqtrade/user_data/strategies
```

## Docker Compose（Testnet 一键栈）

SigForge + Freqtrade 共享 `./data` 卷（SignalBridge 路径一致）：

```powershell
docker compose --profile freqtrade up --build
```

- SigForge API：`http://localhost:8000/ui/`
- Freqtrade 使用 `freqtrade/user_data/config/sigforge_testnet.docker.json`
- Bridge 路径：`/freqtrade/data/sigforge_signals.db`（容器内）↔ 宿主机 `./data/sigforge_signals.db`

仅启动 SigForge：

```powershell
docker compose up sigforge --build
```

## 信号流

1. SigForge L5 Pipeline → `SignalBridge.insert_intent`（`engine_target=freqtrade`）
2. FT Strategy 每轮读取 pending → 映射 `enter_long` / `enter_short` / `exit`
3. 消费 intent（`status=consumed`）并写入 `fill_events`
4. （Task 7）FillIngestService 回灌 SigForge Evolution

## 注意事项

- Strategy `timeframe` 默认 `1h`，与 SigForge `default_timeframe` 对齐
- `minimal_roi` 设为 `{ "0": 100 }` 等效禁用 ROI 退出；止损来自 intent `stop_loss_pct` / metadata
- Live 前务必在 testnet soak ≥7 天，确认 fill 回写率 > 95%

## Config API server credentials (E0/P1)

`freqtrade/user_data/config/*.json` reads `api_server.password` and
`jwt_secret_key` from environment variables (no credentials are committed):

- `FREQTRADE_API_PASSWORD`
- `FREQTRADE_JWT_SECRET_KEY`

`api_server` stays disabled (`enabled: false`) until both variables are set.
