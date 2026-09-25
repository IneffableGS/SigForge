# H07 OOS Accumulation Campaign — Implementation Checkpoint

> **Type:** Implementation evidence checkpoint（4 项最小 scope；未触发 validation；未计算 IC；未写 evaluation/alpha_validation；未提交 Claim；未采集数据；未改配置/凭据/Frozen Zone；未 commit/push）
> **Date:** 2026-08-11
> **HEAD:** `cd98e47`（本 checkpoint 不产生新 commit）

---

## 1. 交付项（4 项）

### Item 1 — H07 cutoff/状态追踪参数化

- 新增 `src/sigforge/layer7_evolution/alpha/campaign_readiness.py`：
  - `campaign_readiness(distinct_ts, approval_timestamp, window_days=210, independent_windows=3)`：严格 `ts > cutoff`，输出 total/post_approval_ts_count/required_total/independent_windows_available/readiness（NOT_READY→CYCLE_1/2/3_READY）/C1-C3 remaining。
  - `load_distinct_panel_ts(panel_db, exchange)`：只读（URI mode=ro + query_only + SQLite 魔数嗅探，避免打开非 DB 文件），零写入。
- 新增 CLI `alpha campaign-status --hypothesis H07 --cutoff <ISO> --data-dir data --json`（只读；仅当 `alpha_lifecycle.db` 存在才读 registry）。
- **实测冒烟（真实数据）**：`post_approval_ts_count=0`、readiness=NOT_READY、C1_remaining=210、H07 合同从 registry 返回。零写入。

### Item 2 — factor validation data_cutoff 过滤 + fail-closed

- `measure.py`：`factor_ic_series_with_returns(..., since_iso=None)` 与 `measure_ic_series(..., since_iso=None)` 新增可选 cutoff 过滤（`ts > cutoff`）；默认 None 路径字节级不变。
- `validation_runner.py`：`_measure` 因子分支透传 `since_iso`；`run_validation(..., min_oos_samples=200)` 新增 OOS guard——仅当 `since_iso` 且 factor 且非 injected 且 `len(ics) < min_oos_samples` 时返回 `skipped=insufficient_oos_samples`，**零写入**（无 alpha_validation、无 lifecycle 迁移）。
- CLI `alpha validate --since <ISO>` 透传。

### Item 3 — 逐窗口 cycle advance ADVANCED provenance

- `cycle.py advance_cycle(..., boundary_override=None)`：ADVANCED 时若提供 override 则作为事件 boundary（默认 None = 原终态推导，语义不变）；CLI `alpha cycle advance --boundary <ISO>`。
- 新测试证明：3 个 ADVANCED 事件（boundary 分别为窗口末 ts）可被 `resolve_cycle_boundaries` 消费（counted=3，ok=True）。

### Item 4 — TDD/回归测试

- 新增 4 个测试文件（15 项）：`test_campaign_readiness.py`、`test_measure_cutoff_filter.py`、`test_validation_oos_guard.py`、`test_cycle_advance_boundary.py`。

---

## 2. 测试结果（targeted only）

```text
新增 4 文件      : 15 passed
受影响回归 13 文件 : 142 passed（cycle_advance / cycle_boundary / cli_alpha_validate /
                   validation_runner / round_validation_hook / regime_sliced_validation /
                   factor_ic_series_with_returns / generic_ic_measurement /
                   experiment_replay / experiment_validate_parity / experimenter_round /
                   phase10_r1 / phase10_readiness）
合计（本 scope）  : 157 passed
```

未运行全量 pytest + coverage（按指令）。

## 3. git diff / Frozen Zone 检查

```text
git diff --check                  : clean
Frozen Zone diff（layer5_execution / binance_env / secrets / live_preflight /
                   small_live / soak_demo）: 空（零接触）
源码改动（M）                      : cli/alpha.py, cycle.py, measure.py, validation_runner.py
新增（??）                         : campaign_readiness.py + 4 个测试文件
数据/配置/凭据                     : 未变
commit/push                        : 未执行
```

## 4. 明确未做的事（纪律核对）

- 未触发 `alpha validate`（真实数据）；未计算任何 IC；未写 evaluation/alpha_validation；未提交 Claim。
- 未修改 H07 合同或 H01–H06；未注册其他 hypothesis；无 sign-flip。
- 未采集新数据；未进入 P0-A edge implementation / P0-B/C/D/E。
- 未修改配置、凭据、Frozen Zone；未 commit/push。

## 5. 剩余阻塞项（H07 campaign 推进）

1. H07 首个 OOS 合格 bar 尚未出现（首个 = 2026-08-11T04:00Z，收盘 08:00Z）；post_cutoff=0。
2. 首次合法 validation：≥200 post-cutoff 样本（约 09-13）后，方可按 Item 2 的 `--since` 触发（届时窗口完整才产生 verdict）。
3. Claim 级（3 独立窗口/cycle）：630 ts ≈ 2026-11-24，且需逐窗口 `alpha cycle advance --boundary` 写入 ADVANCED 事件。
4. 任何真实 validation 运行前需你批准；首次运行只允许在 H07 注册时间戳之后的数据上计 OOS。
