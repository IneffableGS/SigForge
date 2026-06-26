# Factor pipeline automation

> **P0 优先：** testnet soak 阶段请先按 [p0-live-alpha-runbook.md](p0-live-alpha-runbook.md) 跑通 fill-ingest + alpha-report；全量 factor 流水线可在 P0 过关后再开（或仅保留 pipeline 第 5–6 步）。

Run the daily pipeline from repo root:

```powershell
powershell -File scripts/daily_factor_pipeline.ps1
```

Linux cron example (every 4 hours):

```cron
0 */4 * * * cd /opt/SigForge && bash scripts/daily_factor_pipeline.sh >> /var/log/sigforge-pipeline.log 2>&1
```

Windows Task Scheduler: trigger every 4h, action `powershell -File D:\SigForge\scripts\daily_factor_pipeline.ps1`.

## Pipeline steps

1. `universe refresh` — refresh symbol cache
2. `factor compute --with-daily` — update factor_panel.db
3. `factor leaderboard --save` — write factor_leaderboard.json
4. `scan --sync-whitelist` — update FT whitelist from Top-K
5. `admin fill-ingest` — ingest FT fills into ledger (requires freqtrade backend)
6. `admin alpha-report --push-feishu` — sample progress notification

## Prerequisites

- `execution.backend: freqtrade` for fill-ingest
- Feishu credentials in `.env` for `--push-feishu`
- Sufficient disk under `data/` for factor_panel history
