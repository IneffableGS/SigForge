# Binance USDS-M Futures bookTicker 7-Day Spike — Runbook

- Date: 2026-08-21
- Baseline HEAD: `a7ec991`
- Status: **spike NOT STARTED — 等待人工批准后执行**
- Classification: **engineering evidence only** — 本 spike 不改变认证窗口、不进入 certification/promotion/live-trading 路径、不创建 certification-grade L1 snapshot。

## 1. 目标与非目标

**目标：** 用 Binance 官方 keyless WS `bookTicker` 连续采集 19 个 USDS-M perpetual 符号 7 个完整 UTC 日，验证：连接/重连/watchdog、WORM 写入、每日 SHA-256 manifest、coverage audit、probe alignment，并复用现有 `book_ticker_acquisition` / `snapshot` 链路生成工程快照。

**非目标：** 不修改 `2025-01-01 → 2026-08-21` 认证窗口；不购买 Tardis；不配置任何 API secret；不把 spike 数据用于 certification；`L1_STATUS=DATA_INSUFFICIENT`、`VENUE_COST_VERIFIED=FALSE`、`CERTIFIED_CANDIDATE=NONE` 全程保持。

## 2. 前置检查（Phase 0）

正式采集 root：**`S:/sigforge/l1_spike`**（不使用 D:；root 必须为空——WORM 冲突由 preflight 与 collector 双重把关）。

1. **自动 preflight**（一次性检查磁盘、root 安全、19 symbols、websockets、keyless、19 symbol WS 实时覆盖）：

```powershell
python -m sigforge.layer1_data.sources.bookticker preflight --root S:/sigforge/l1_spike --ws-seconds 15
```

退出码 0=PASS，1=FAIL。任何 FAIL 都禁止启动正式采集。
2. 依赖：`websockets>=12`（环境实测 15.0.1）；无新增第三方依赖。
3. 60 秒 smoke test（见 §7，在排练 root 如 `data/l1_rehearsal` 执行，**不得在正式 root 上执行**）通过后才可启动正式采集。

## 3. 数据布局与 WORM 语义

```
{root}/raw/{YYYY-MM-DD}/{SYMBOL}.jsonl.gz                         # 权威原始事件（全 payload，含 per-symbol update id `u`）
{root}/binance-futures/book_ticker/{SYMBOL}/{SYMBOL}-{YYYY-MM-DD}.csv.gz   # normalized 7 列 CSV（Tardis 兼容，真 gzip；ms 分辨率视图：每 symbol 每毫秒最后事件一行）
{root}/manifests/{YYYY-MM-DD}.json                                # 每日 SHA-256 manifest（seal 后不可变）
{root}/spike.db                                                    # audit 生成的 L1 store（派生）
{root}/snapshot/                                                   # engineering-only snapshot（create_snapshot, include_research_datasets=False）
{root}/spike-report.json                                           # audit 报告
```

- `DayWriter` 对已存在的 (symbol, day) 文件拒绝打开（`FileExistsError`）——**崩溃日不续采、不静默合并**，runbook 判该日 FAIL。
- 已 seal 的 day 拒绝再次 seal（`FileExistsError`）。
- CSV header 与 `book_ticker_acquisition` 的 `csv.DictReader` 完全兼容；`timestamp`/`local_timestamp` 为微秒。
- **raw 与 CSV 关系**：raw JSONL.gz 为权威全量事件流（含同 ms 全部事件）；normalized CSV 为派生 ms 视图（同 ms 仅保留最后事件，与 `MicrostructureStore` 的 `(symbol, ts_ms)` 主键语义一致）。manifest 对两者分别 SHA-256。
- 注：`l1_acquisition.scan/iter/ingest` 现支持真 gzip 与纯文本两种输入（gzip 魔数自动识别，additive）。

## 4. 启动命令

```powershell
python -m sigforge.layer1_data.sources.bookticker run `
  --root data/l1_spike `
  --symbols BTCUSDT ETHUSDT SOLUSDT XRPUSDT DOGEUSDT ADAUSDT SUIUSDT BCHUSDT LINKUSDT LTCUSDT NEARUSDT UNIUSDT AVAXUSDT BNBUSDT ATOMUSDT DOTUSDT OPUSDT ARBUSDT APTUSDT
```

进程行为：
- 连接 `wss://fstream.binance.com/public/stream?streams=<19>@bookTicker`（2026-04-23 后唯一有效路由）。
- 全量事件捕获，不降采样；每事件写 raw JSONL + normalized CSV。
- watchdog：`recv` 静默超过 `min(recv_timeout=10s, WATCHDOG_EMPTY_S=60s)` → fail-closed 抛错。
- 连接级错误：指数退避重连（1s→60s 封顶 + jitter），连续 5 次失败 → 抛错退出。
- UTC 日界：新一天首个事件到达时，close 并 seal **前一天**（完整日）；seal 失败（缺文件）→ 记录 `day_seal_failures`，不中断新一天。
- 优雅退出：close 当日 writer，**不 seal 当日**（部分日不参与审计）。

## 5. 停止时机（关键）

**必须让进程越过第 7 天 UTC 午夜后再停止**，使第 7 天在 rollover 时自动 seal：

```powershell
# 第 7 天 23:59 前 Ctrl+C 会导致第 7 天成为未 seal 部分日（不参与审计）。
# 正确做法：第 8 天 00:00 UTC 后 Ctrl+C；或事后手动补 seal：
python -m sigforge.layer1_data.sources.bookticker seal `
  --root data/l1_spike --day <D7> --symbols <19 exchange symbols>
```

## 6. 审计命令

```powershell
python -m sigforge.layer1_data.sources.bookticker audit `
  --root data/l1_spike `
  --start 2026-08-21 --end 2026-08-27 `
  --out data/l1_spike/spike-report.json
```

`audit` 只审计已 seal 的完整日；任一缺失/未 seal 日 → 整体 FAIL。退出码 0=PASS，1=FAIL。

## 7. Smoke Test（60 秒）

```powershell
python -m sigforge.layer1_data.sources.bookticker run `
  --root data/l1_spike `
  --symbols <19 exchange symbols> `
  --max-seconds 60
```

验证清单：
- `data/l1_spike/raw/2026-08-21/{SYMBOL}.jsonl.gz` 存在且可 gzip 读取；
- `data/l1_spike/binance-futures/book_ticker/{SYMBOL}/{SYMBOL}-2026-08-21.csv.gz` 存在且可被 `scan_book_ticker_file` 读取；
- 覆盖 ≥1 个 symbol（smoke 预期 19 个全部有事件）；`timestamp`/`local_timestamp` 为微秒；
- 输出 summary 含 `messages_seen`、`malformed`、`duplicates`、`gaps`、`partial_day`；
- 无 `manifests/2026-08-21.json`（部分日不得 seal）；
- 未创建 `data/l1_spike/snapshot/`；未触碰 certification state；无 secret 写入。

## 8. 验收矩阵（7 天结束）

| # | 检查 | 通过条件 |
|---|---|---|
| 1 | 每日 manifest | 7 个完整日全部 seal，`load_day_manifest` 复验通过，无 tamper |
| 2 | coverage audit | `overall=PASS`：missing_days=0、monotonic_violations=0、duplicate_ts=0、crossed=0、malformed=0、max_gap_ms ≤ 60_000 |
| 3 | venue verification | `venue_verified=True`（每个 probe 命中真实 quote） |
| 4 | probe alignment | `aligned == total`（staleness ≤ 60s） |
| 5 | day_seal_failures | 空 |
| 6 | u 语义 | `u` 前跳为**正常**（bookTicker 只发 top-of-book 变化，`u` 统计全部盘口更新）；`duplicates`（`u<=prev`）仅作秩序异常统计，不单独判 FAIL；事件时间 gap 由 coverage `max_gap_ms ≤ 60_000` 把关 |
| 7 | snapshot | `label=spike-7d-engineering-only`，`include_research_datasets=False`，`l1_book_ticker` 存在、研究数据集不存在 |

任一项不满足 → spike 整体 **FAIL**（fail-closed，不部分通过）。

## 9. 故障处理

- **进程崩溃/断网**：当日文件已存在 → `run` 拒绝启动（WORM fail-closed）；该日标记 FAIL，重新开始该日采集需换新 root 目录或人工删除该日文件（人工决策）。
- **watchdog 抛错**：说明流静默 >10s（异常）；重启进程前先确认 Binance WS 可用性（`GET /fapi/v1/time` + 短连接测试）。
- **日界 seal 失败**：检查该日所有 19 symbols 是否都有 raw+csv；缺 symbol 说明当日数据缺失 → 该日 FAIL。
- **磁盘不足**：立即停止进程；已写文件不删除；扩容后重新开始。

## 10. 明确边界

- 本 spike 产物仅作工程验证；不产生 certification-grade L1 snapshot；不改变任何 Gate/contract/risk/safety/HITL。
- 自采只能认证**未来**窗口，无法回填 2025-01-01 → 2026-08-21。
- 7-day collection **NOT STARTED；等待人工批准**。
