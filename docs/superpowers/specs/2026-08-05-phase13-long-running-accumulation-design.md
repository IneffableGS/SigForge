# Phase 13 Long-Running Accumulation — Design Spec

**日期:** 2026-08-05
**状态:** 待用户审阅（只读审计已完成，未实现）
**工作流:** using-superpowers → brainstorming → design spec（本轮）→ writing-plans → TDD 实施（待批准）
**输入:**
- `scripts/phase13_accumulate.py`（现有 accumulation 核心）
- `scripts/phase13_register_cron.ps1`（现有 Windows 调度注册）
- `scripts/ops/register_windows_tasks.ps1` / `run_daily*.ps1`（现有加固模式）
- `tests/test_phase13_accumulate.py`（现有 13 个测试）
- 多轮 Phase 13 monitor 运行记录（status/NDJSON、exit=2 实例）

---

## 1. 当前代码审计结果

### 1.1 已存在（复用，不重建）

| 机制 | 位置 | 现状 |
|---|---|---|
| 积累核心 | `scripts/phase13_accumulate.py` | backfill（BAR-1 已收盘、幂等 upsert、滑动窗口）→ panel 重建 → readiness → integrity → canonical guard → status/NDJSON；exit 0/2/3；失败不覆盖 status |
| Windows 调度 | `scripts/phase13_register_cron.ps1` | 注册 `SigForge-Phase13-Accumulate`：6×/天（00:15/04:15/08:15/12:15/16:15/20:15，Asia/Shanghai），pythonw、固定 WorkingDirectory、StartWhenAvailable、MultipleInstances IgnoreNew、Hidden、Interactive/Limited；幂等重注册 |
| 任务实测状态 | Task Scheduler | **已注册且 Ready**；LastRunTime 2026-08-05 20:15（=12:15 UTC）；LastTaskResult=2（pythonw 退出码可传播）；NextRunTime 2026-08-06 00:15；Action 仅指向 phase13_accumulate.py（构造上不可能跑 alpha 命令） |
| pythonw 解析 | `scripts/_ensure_pythonw_path.ps1` + `scripts/.pythonw_path`（gitignored） | 可用 |
| 加固模式参考 | `scripts/ops/register_windows_tasks.ps1` | WakeToRun + RestartCount 3x/5min + ExecutionTimeLimit（phase13 任务当前缺这三项） |
| 守护模式参考 | `scripts/ops/run_daily.ps1` + `run_daily_watchdog.ps1` | miss-report watchdog 模式可借鉴 |
| 测试 | `tests/test_phase13_accumulate.py`（13 个测试） | 覆盖 closed-bar、幂等、exit2 网络失败、恢复、exit3 integrity、重复键、readiness 分级、approval 边界、phase10 hash 变化、canonical mtime/cycle guard、status 字段、ndjson 追加 |
| 完整性 | phase13 脚本内 | duplicate_keys、bar_gap、factor_duplicate_ts、ts_not_monotonic、latest_after_closed_cutoff、phase10 hash、canonical mtime、cycle_db 创建守卫 |

### 1.2 缺口（本设计要补的）

1. **Heartbeat schema 不完整**：status 缺 `run_id`、`C1/C2/C3_remaining`、`backfill_result/panel_result`、`duplicate_keys`、`monotonicity_status`、`pit_violation_count`、`universe_fingerprint`、`coverage`；失败 NDJSON 记录缺 `run_id`/`stage`。
2. **无 watchdog/health**：没有脚本检测 heartbeat 过期、连续 exit=2、bar 不推进、status stale、canonical mtime 异常、任务消失；没有告警产物。
3. **无 unregister 脚本**（register 已存在）。
4. **调度设置未完全加固**：phase13 任务缺 WakeToRun / RestartCount / ExecutionTimeLimit（soak 任务已有）。
5. **无写路径自检**：脚本没有启动时 ALLOWED/DENIED 写路径 allowlist 断言（现有 canonical guard 是事后校验，缺事前自检）。
6. **无 Linux systemd 产物**（当前环境为 Windows，仅提供可选 artifacts）。
7. **无运维命令集**：缺 start/stop/status/health/uninstall 的显式入口。

## 2. 方案选项与推荐

- **Option A — 纯 wrapper，零改脚本**：新增 wrapper/health 脚本包住现有 accumulate，不动 phase13_accumulate.py。优点：脚本零风险；缺点：heartbeat 字段无法进入 status 单源、写路径自检无法内生、测试要绕 wrapper，长期维护两份逻辑。
- **Option B — 加固现有机制 + 最小增量（推荐）**：对 phase13_accumulate.py 做**纯增量**修改（status/NDJSON 增加字段、启动写路径自检、保留全部 exit 语义）；升级 register 脚本设置；新增 unregister + health/watchdog；可选 systemd 产物；扩展现有测试。优点：单源真相、改动面小、语义不变、完全复用既有机制；符合"不要重复造已有机制"。
- **Option C — 新建常驻调度/监控框架**：引入新 scheduler/守护进程。否决（违反最小原则，且用户明确禁止 APScheduler/Redis/Docker/K8s/Celery 等）。

**推荐 Option B。**

## 3. 推荐架构

```text
Windows Task Scheduler（已存在，升级设置）
   ├─ SigForge-Phase13-Accumulate（6x/天，bar 收盘后 15 分钟）
   │     └─ pythonw scripts/phase13_accumulate.py
   │           ├─ 启动写路径自检（ALLOWED/DENIED）→ 异常 exit=3
   │           ├─ Binance closed-bar backfill（幂等/滑动窗口）→ 网络失败 exit=2
   │           ├─ factor panel 重建（幂等）→ 失败 exit=3
   │           ├─ readiness 计算（NOT_READY / C1/C2/C3_READY）
   │           ├─ integrity 只读审计 → 失败 exit=3
   │           ├─ canonical guard（phase10 hash / mtime / cycle_db）→ 失败 exit=3
   │           └─ heartbeat status.json（成功覆盖）+ NDJSON（每次追加）
   └─ SigForge-Phase13-Watchdog（新增，每日 2 次，只读）
         └─ pythonw scripts/phase13_health.py
               ├─ 检测 10 类异常（见 §6）
               ├─ 只写 data/phase13_watchdog/ 报告（非 canonical）
               ├─ 可选复用 Feishu 通知
               └─ 不修复任何数据；exit 0/2/3

Linux（可选 artifacts，不在本机激活）：
   systemd service + timer（见 §4）
```

## 4. Windows Task Scheduler 方案

- **复用现有任务** `SigForge-Phase13-Accumulate`（Action/Trigger/Principal 不变：pythonw + 固定脚本 + 固定工作目录 + 6 个 trigger）。
- **升级 Settings**（对齐 soak 加固模式）：
  - `StartWhenAvailable`、`MultipleInstances IgnoreNew`、`Hidden`（已有）
  - 新增 `WakeToRun`、`RestartCount 3`、`RestartInterval 5min`、`ExecutionTimeLimit 1h`
- **register 脚本**：现有 `scripts/phase13_register_cron.ps1` 保持幂等（重跑即替换），补上述设置；新增 `scripts/phase13_unregister_cron.ps1`（仅删本任务，不动其他任务）。
- 触发时刻依赖本机时区为 Asia/Shanghai（4h 网格与 UTC 对齐，+8h 为循环平移，文档注明）。

## 5. Linux systemd 方案（可选 artifacts，仅提供文件不激活）

- `deploy/systemd/sigforge-phase13-accumulate.service`：`ExecStart=<venv>/bin/python /path/scripts/phase13_accumulate.py`，`WorkingDirectory=/path`，`User=dedicated`，`Restart=on-failure`，`RestartSec=60`。
- `deploy/systemd/sigforge-phase13-accumulate.timer`：`OnCalendar=*-*-* 00:15,04:15,08:15,12:15,16:15,20:15`，`Persistent=true`（补跑漏 tick）。
- 当前 Windows 环境不安装；文档记录启用命令（`systemctl enable --now ...timer`）。

## 6. Heartbeat Schema

### 成功 status（`data/phase13_accumulation_status.json`，扩展后）

```json
{
  "schema_version": 1,
  "run_id": "<uuid4>",
  "run_timestamp": "2026-08-05T12:54:38.739546+00:00",
  "exit_code": 0,
  "stage": "complete",
  "approval_timestamp": "2026-08-05T08:06:00.328129+00:00",
  "latest_closed_bar": "2026-08-05T08:00:00+00:00",
  "total_distinct_ts": 699,
  "post_approval_ts_count": 0,
  "required_window_bars": 210,
  "required_independent_windows": 3,
  "required_total_post_approval_ts": 630,
  "C1_remaining": 210,
  "C2_remaining": 420,
  "C3_remaining": 630,
  "readiness": "NOT_READY",
  "backfill_result": {"ok": true, "rows_fetched": 13319, "rows_written": 13300, "skipped_incomplete": 19},
  "panel_result": {"ok": true, "symbols_with_data": 19, "symbols_total": 20, "total_factor_ts": 13281},
  "duplicate_keys": 0,
  "monotonicity_status": "OK",
  "pit_violation_count": 19,
  "universe_fingerprint": "973815b94920",
  "coverage": "19/20",
  "phase10_hash_status": "MATCH",
  "canonical_touched": false,
  "cycle_db_exists_before": false,
  "cycle_db_exists_after": false,
  "files_touched": ["<ohlcv_db>", "<panel_db>", "<status_out>", "<log_out>"]
}
```

### 失败 NDJSON 记录（扩展后，_fail 增加字段）

```json
{
  "schema_version": 1,
  "run_id": "<uuid4>",
  "run_timestamp": "...",
  "exit_code": 2,
  "stage": "backfill",
  "approval_timestamp": "...",
  "error": "backfill failed: ..."
}
```

`stage ∈ {backfill, panel, integrity, canonical, startup_guard}`。

### 状态区分（heartbeat 必须能区分）

| 场景 | 证据 |
|---|---|
| scheduler 没运行 | 无新 ndjson 记录 + Task 状态缺失/Disabled + 超过 2x 周期无 heartbeat |
| Python 启动但失败 | Task LastTaskResult 非 0 且无新 status；或 ndjson 有异常记录 |
| 网络失败 | ndjson exit=2（status 保留上一有效值） |
| integrity 失败 | ndjson exit=3（status 保留上一有效值） |
| 成功 | status 更新 + ndjson exit=0 |

## 7. Watchdog 方案（只读，`scripts/phase13_health.py`）

- **只读**：不修复数据、不写 canonical、不触发积累；只写 `data/phase13_watchdog/health-<ts>.json`（watchdog 自身报告，非 canonical）。
- **10 类检测**（阈值可配置，默认如下）：
  1. heartbeat 过期：距最近 status/ndjson `run_timestamp` > 12h（约错过 2 个周期）
  2. 连续 exit=2：ndjson 尾部连续 ≥3 条 exit=2 → warning；≥6 → alert
  3. latest_closed_bar 不推进：与上一 watchdog 记录比较，> 24h 无推进 → alert
  4. post_approval 异常：status 值 < 只读重算值，或 latest_closed_bar > approval 后计数仍为 0 且持续 24h → alert（前期 0 属正常，不误报）
  5. status JSON stale：mtime 早于最近 ndjson 成功记录 → warning
  6. phase10 hash mismatch：重算 3 库 SHA256 vs `PHASE10_FILES` → alert
  7. canonical mtime 异常：`alpha_lifecycle.db` / `sigforge_evaluation.db` mtime 与上轮 watchdog 快照不同 → alert
  8. universe fingerprint 异常：status 内 fingerprint 与 `data/universe/binance_spot_v1.json` 不一致 → alert
  9. duplicate / monotonicity 失败：只读重跑 panel 完整性 SQL（不写）→ alert
  10. 任务缺失/停止：`Get-ScheduledTask` 状态非 Ready（Linux 分支：`systemctl is-active`）→ alert
- **输出**：`exit 0` 健康；`exit 2` warning（如连续网络失败但可自愈）；`exit 3` alert（integrity/canonical/task）。报告 JSON 含每项 `{check, ok, detail}`。
- **调度**：注册 `SigForge-Phase13-Watchdog`（每日 2 次，如 03:15/15:15），可手动 `python scripts/phase13_health.py --json` 按需运行。
- **通知**：可选复用现有 Feishu notifier，默认仅写报告 + 非零退出，不新增通知框架。

## 8. Retry / Backoff 策略

- **主策略 = 下一 tick 自动重试**（现有设计）：exit=2 → panel 不动 → 下个 4h15m 周期重跑；滑动窗口自动补齐漏 bar。
- **不引入 intra-run 重试循环**（YAGNI；避免长驻进程）。
- **退出码分类**：0=成功；2=可重试（网络/API）；3=不可自愈（integrity/canonical/startup guard）→ watchdog alert + 人工。
- **禁止**：填充虚假 bar、forward-fill、降低质量门槛、改历史 evidence。
- **机器重启/数天断网**：Task Scheduler StartWhenAvailable + Persistent 语义 + 滑动 backfill 自愈，无需 delta bookkeeping。

## 9. Permission Boundary

- **进程内（基线，必做）**：
  - 启动自检：`ALLOWED_WRITE_PATHS`（phase13 专用 DB、status、ndjson 及其所在目录）、`DENIED_WRITE_PATHS`（`alpha_cycle.db`、`alpha_lifecycle.db`、`sigforge_evaluation.db`、`data/phase10_r1/*`、`data/factor_panel_phase10.db`、`data/claim_*`、exit-gate 目录等）；配置异常或路径解析越界 → exit=3（`stage=startup_guard`）。
  - 运行时断言：每次写 artifact 前断言目标 ∈ ALLOWED 且 ∉ DENIED。
  - 事后校验：现有 canonical guard（phase10 hash / canonical mtime / cycle_db 创建）保留 + `files_touched ⊆ ALLOWED_WRITE_PATHS` 断言。
- **OS 级（可选，文档化）**：以受限用户运行任务 + data 目录 ACL（`data/phase10_r1`、canonical `*.db` 只读）；不作为默认实施，避免破坏现有环境。
- **构造上不可产生 Alpha 结论**：调度任务 Action 固定为 `phase13_accumulate.py`；watchdog 额外校验任务 Action 未被篡改；脚本不 import 任何 validation/claim/cycle 执行模块。

## 10. Failure Recovery Matrix

| 场景 | 行为 | 恢复 |
|---|---|---|
| Binance API 失败 | exit=2，panel 不动，status 保留 | 下一 tick 自动重试 |
| 机器重启 | Task Scheduler StartWhenAvailable 自动恢复 | 滑动 backfill 补齐 |
| 断网数天 | 每次 exit=2 记录 | 网络恢复后 backfill 补齐 closed bars |
| Python 异常 | exit 非 0，ndjson 记录 | 下一 tick 重启；连续失败 → watchdog alert |
| 数据完整性异常 | exit=3，保留现场，不自动修复 | alert + 人工 |
| Phase10 hash mismatch | exit=3 | alert + 人工（禁止自动改基线） |
| 任务被删/禁用 | watchdog 检测 | alert + 人工重注册 |
| 重复实例 | MultipleInstances IgnoreNew | 忽略新实例（已有） |

## 11. Testing Strategy（全部 hermetic）

- **Unit**：readiness 分级与 C1/C2/C3 边界（扩展 `test_readiness_tiers`）；approval 边界（已有）；exit 映射与 stage 分类（新）；连续 exit=2 计数与 stale heartbeat 检测（新）；status schema 字段（扩展 `test_status_artifact_fields`）。
- **Integration**（monkeypatch 数据源，tmp 目录）：Binance 成功/超时/4xx/5xx（已有 + 扩展）；partial backfill（已有）；duplicate bars（已有）；missing bars/bar_gap（新）；stale status（新）；phase10 hash mismatch（已有）；canonical 修改尝试（已有 + 写路径断言）；重复实例模拟（新）。
- **Security**：证明进程 CAN 写 phase13 data/status/log；CANNOT 写 `alpha_cycle.db`/`alpha_lifecycle.db`/`sigforge_evaluation.db`/phase10（写路径自检 + canonical guard 双重断言）。
- 测试不依赖真实 Binance、不读写真实 `data/`（沿用 `test_phase13_accumulate.py` 的 tmp + monkeypatch 模式）。

## 12. 文件变更清单（实施阶段，需批准）

| 操作 | 文件 |
|---|---|
| 修改（纯增量） | `scripts/phase13_accumulate.py`（heartbeat 字段、stage/run_id、启动写路径自检；exit 语义不变） |
| 修改 | `scripts/phase13_register_cron.ps1`（补 WakeToRun/RestartCount/ExecutionTimeLimit） |
| 新增 | `scripts/phase13_unregister_cron.ps1` |
| 新增 | `scripts/phase13_health.py`（只读 watchdog/health） |
| 新增（可选） | `deploy/systemd/sigforge-phase13-accumulate.service` + `.timer` |
| 修改 | `tests/test_phase13_accumulate.py`（扩展） |
| 新增 | `tests/test_phase13_health.py`（watchdog 检测规则） |
| 新增 | `docs/ops/phase13-long-running-ops.md`（运维命令、故障矩阵、回滚） |

## 13. 不变更文件清单（红线）

- `src/sigforge/**`（alpha/validation/claim/lifecycle/cycle/Phase10/ADR-0514 全部不动）
- `data/phase10_r1/*`、`data/factor_panel_phase10.db`（SHA256 基线不动）
- `alpha_cycle.db` / `alpha_lifecycle.db` / `sigforge_evaluation.db`（不创建、不修改）
- `docs/adr/0514-alpha-validity-claim-gate.md`
- 任何 claim/exit-gate/audit artifact
- 不引入新调度框架/服务（无 APScheduler/Redis/Docker/K8s/Celery/DB 服务）

## 14. Security Boundary

- accumulation 进程权限 = 最小写集（§9）；canonical 全 deny。
- 调度任务 Action 固定 + watchdog 校验；无 alpha 命令入口。
- readiness 仅报告 `NOT_READY / CYCLE_1_READY / CYCLE_2_READY / CYCLE_3_READY`，绝不等同 Alpha Validity；不自动决定进入 Cycle、不自动 research decision。
- 脚本不 import `sigforge.layer7_evolution.alpha` 中 validation/claim/cycle 执行路径（只读 readiness/完整性计算除外）。

## 15. 运维命令

```powershell
# register（幂等；已存在，升级设置）
powershell -ExecutionPolicy Bypass -File scripts/phase13_register_cron.ps1
# unregister（新增）
powershell -ExecutionPolicy Bypass -File scripts/phase13_unregister_cron.ps1
# start / stop（Task Scheduler 原生，文档化）
Start-ScheduledTask -TaskName SigForge-Phase13-Accumulate
Stop-ScheduledTask -TaskName SigForge-Phase13-Accumulate
# status（只读：任务状态 + 最近 status）
Get-ScheduledTaskInfo -TaskName SigForge-Phase13-Accumulate
Get-Content data/phase13_accumulation_status.json
# health / watchdog（新增，只读）
python scripts/phase13_health.py --json
# 手动触发一次积累（可选，不改数据语义）
python scripts/phase13_accumulate.py
```

## 16. Rollback Strategy

- **脚本字段/自检**：`git revert` 仅涉及 `scripts/phase13_accumulate.py` 的增量提交（纯增量，可干净回退）；heartbeat 字段为 additive，旧 reader 兼容。
- **register 设置**：回退 `phase13_register_cron.ps1` 后重注册；或 unregister 脚本一键移除。
- **新脚本**：删除 `phase13_health.py` / `phase13_unregister_cron.ps1` / systemd artifacts 即可，无状态残留（watchdog 报告目录可删）。
- **数据**：不改 canonical；phase13 DB/status/ndjson 若需重建，可删除后由 backfill 幂等重建（仅 phase13 专用数据）。
- **任务**：unregister 不触碰其他 SigForge 任务。

## 17. 风险清单

| 风险 | 缓解 |
|---|---|
| phase13 脚本增量修改引入回归 | 纯 additive + 既有测试扩展 + TDD；exit 语义测试锁定 |
| pythonw 无控制台、日志不可见 | NDJSON/status 为唯一事实源；watchdog 读取之 |
| 时区依赖（trigger 时刻） | 4h 网格与 UTC 对齐，文档注明 Asia/Shanghai |
| watchdog 误报（长停机/0 计数前期） | 阈值可配置；0 计数前期规则显式豁免 |
| 网络长期不可用 → 连续 exit=2 | 3 次 warning / 6 次 alert；不伪造数据 |
| canonical mtime 基线漂移 | watchdog 以首见快照为基线，变化即 alert，不自动改 |
| 任务被篡改指向其他命令 | watchdog 校验 Action 路径 |
| Feishu 通知不可用 | 通知可选；报告 + 退出码为最低保障 |

---

## 18. 设计决策（采用推荐默认值，可审阅修订）

1. **重试**：仅下一 tick 重试，不引入 intra-run 循环（与现有设计一致）。
2. **Heartbeat**：扩展 status/NDJSON 为单源（不加独立 heartbeat 文件），watchdog 派生状态。
3. **Watchdog 调度**：新增每日 2 次任务 + 按需运行；只读，仅写自身报告目录。
4. **写路径自检**：放入 `phase13_accumulate.py` 内部（启动断言 + 运行时断言 + 事后校验），而非 wrapper。
5. **Linux systemd**：仅提供 artifacts 与文档，不在本机激活。

## 19. 验收标准

> 系统可长期运行、网络失败可恢复、机器重启可恢复、漏跑可补齐、异常可发现、状态可审计，并且 accumulation automation 在技术上无法自动产生 Alpha Claim（构造性：任务 Action 固定 + 脚本不引入 alpha 执行路径 + watchdog 校验）。

**最终提醒：readiness 只报告数据准备状态，任何情况下不得解读为 Alpha Validity。**
