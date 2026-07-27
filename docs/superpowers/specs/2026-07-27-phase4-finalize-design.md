# Phase 4 收尾（Operational Reliability Plane 完整化）：设计规格

| 字段 | 值 |
|---|---|
| **日期** | 2026-07-27 |
| **阶段** | 4 收尾 — runner + 事件自动关闭 + 硬 block_open 门禁 |
| **分支** | `develop/production-hardening` |
| **前置** | Phase 4 core（ops health/notifier/incident/escalation/service/config//health/runbook）已完成 |
| **设计依据** | `docs/superpowers/specs/2026-07-27-phase4-operational-reliability-design.md`；Roadmap v2 §Phase 4 |
| **状态** | PROPOSED（已自审） |

---

## 1. 目标

把 Phase 4 从「core 可调用」推进到「可运营闭环」：让 `OpsReliabilityService.evaluate()` 有明确的**驱动入口**、**事件生命周期自动收敛**、以及**可选的开仓硬门禁**。三项均为纯附加、默认 OFF/兼容，Safety 仍是唯一 HALT 权威。

## 2. 范围（用户已批准）

- P1：`OpsReliabilityRunner.tick()`（纯库式，不含线程/定时器）+ 薄 CLI 包装。
- P2：事件自动关闭（per-check 维度 + 去重开单 + 精准 auto-close）。
- P3：硬 `block_open` 门禁（复用 RiskGuard provider 范式，默认 OFF）。
- **保留延后（Known Gap）**：外部告警传输（Lark/webhook，网络封锁无法验证）；`last_order_age`（无数据源）。

## 3. 复用的既有接口（不重复造）

| 接口 | 位置 | 用途 |
|---|---|---|
| `OpsReliabilityService.evaluate(...)` / `latest_health()` | `ops/service.py` | runner 调用；provider 数据源 |
| `OpsHealth`（heartbeat=None 跳过；truth 非 True=critical） | `ops/health.py` | tick 缺失输入按已定义语义 |
| `IncidentLog`（durable blob） | `ops/incident.py` | 扩展 per-check 维度 |
| `read_freqtrade_heartbeat(data_dir)` | `application/freqtrade_worker.py` | 心跳时间戳 → age |
| `CircuitBreaker.api_failure_count` | `risk/circuit_breaker.py` | api 失败数输入 |
| `SafetyStateMachine(repo).state.value` | `safety/machine.py` | safety_state 输入（小写枚举值） |
| `RiskGuard(risk_decision_provider=...)` + `_OPENS_NEW_RISK` + `_risk_rule_hits` | `risk/guard.py` | provider 拦截范式；CLOSE 豁免 |

## 4. 设计决策

### D1 — OpsReliabilityRunner（P1，容错=A）
新增 `ops/runner.py`：
- `OpsReliabilityRunner(service, *, repository, data_dir="data", circuit_breaker=None, exchange=None)`
- `tick(*, trace_id=None) -> dict`：
  1. `repository is None` → 返回 `{"skipped": True, "reason": "no_repository"}`（不报警不升级）。
  2. Truth：`repo.load_execution_truth_state()`；无 blob → `truth_verified=None`（→ critical，fail-closed）。有 blob → `bool(blob.get("truth_verified"))`。
  3. Safety：`SafetyStateMachine(repo).state.value`；异常 → `"unknown"`。
  4. 心跳 age：`read_freqtrade_heartbeat(data_dir)` 取时间戳，`(now - ts).total_seconds()`；无文件/无时间戳/解析失败 → `None`（skip）。
  5. api 失败数：`getattr(circuit_breaker, "api_failure_count", 0)`。
  6. 调 `service.evaluate(truth_verified=..., safety_state=..., heartbeat_age_sec=..., api_failure_count=...)`，返回其 report。
- **无副作用于采集**：采集失败一律走 skip/fail-closed，绝不臆造健康。

CLI（写实落点）：argparse 体系，`sig-forge admin ops-health-tick`。在 `cli/admin.py` 的 `register_admin_parsers` 内 `_add("ops-health-tick", ...)`（`--data-dir` 默认 `data`、`--json`），`dispatch_admin` 加分支 → `cli/admin_ops.py::cmd_ops_health_tick(args)`（与 `admin_kill.py`/`admin_native_recovery.py` 同风格薄模块）。命令仅：构建 repo/CircuitBreaker/service/runner → `tick()` → 打印 JSON report。不含调度/循环。

### D2 — 事件自动关闭（P2，per-check 去重）
`IncidentLog` 扩展（向后兼容）：
- `open_incident(..., check: str | None = None)`：`check` 非空时 `source` 记为 `"ops:<check>"`，并在 dict 内保留 `check` 字段；`check=None` 时行为与现状一致。
- 新增 `find_open_by_check(check) -> Incident | None`；`close_by_check(check, *, reason, now=None) -> bool`（关闭该 check 的 OPEN 单，无则 False）。
- `Incident` dataclass 增加可选 `check: str | None = None`（`to_dict`/`from_dict` 同步）。

`service.evaluate()` 改为「按 check 对账」（仅当 `incident_log` 注入时）：
- 遍历 report.checks：
  - `not check.ok`：发 alert（audit 恒开；notifier 受 `ops_alerts_v0`）；若该 check 无 OPEN incident → `open_incident(check=check.name, ...)`（去重）。
  - `check.ok` 且存在该 check 的 OPEN incident → `close_by_check(check.name, reason="auto:recovered")`。
- 手动 `close_incident(id, ...)` 不变。
- 无 `incident_log` 时：仅发 alert（与 core 行为一致）。

### D3 — 硬 block_open 门禁（P3，provider 范式）
- `RiskGuard.__init__` 增加可选 `ops_block_open_provider: Callable[[], bool] | None = None`。
- 在 `_risk_rule_hits`（或 pre 等价拦截点）：仅对 `intent.intent_type in _OPENS_NEW_RISK`，当 `ops_block_open_provider` 存在且返回 True → 追加拦截原因 `"ops:block_open"`；`CLOSE` 天然豁免。provider 为 None/False → 逐字节不变。
- `pipeline.ExecutionPipeline.__init__` 增加 `ops_block_open_v0: bool = False` + `self.ops_block_open_v0`；当 ON 且存在 ops service 句柄时，注入 `lambda: bool((ops_service.latest_health() or {}).get("block_open"))` 到 RiskGuard。
- **注意**：pipeline 当前未持有 ops service。P3 需在 pipeline 内按需构造一个只读用途的 `OpsReliabilityService`（或直接读 `repo.get_state("ops_health")`）作为 provider 数据源，避免引入调度。首选：provider = `lambda: _read_ops_block_open(repository)`，其中 helper 直接 `json.loads(repo.get_state("ops_health",""))` 取 `block_open`，None-safe。这样 pipeline 不需要新依赖 service 实例。

## 5. 模块/文件

```
src/sigforge/layer5_execution/ops/runner.py        # 新增（P1）
src/sigforge/layer5_execution/ops/incident.py      # 扩展（P2）
src/sigforge/layer5_execution/ops/service.py       # 改造对账（P2）
src/sigforge/layer5_execution/risk/guard.py        # ops provider（P3）
src/sigforge/layer5_execution/pipeline.py          # ops_block_open_v0 接线（P3）
src/sigforge/core/config/settings.py               # 已有 ops_block_open_v0；确认可用
src/sigforge/cli/admin_ops.py                       # 新增：cmd_ops_health_tick（P1）
src/sigforge/cli/admin.py                           # 注册 ops-health-tick parser + dispatch 分支（P1）
tests/test_ops_runner.py / 扩展 test_ops_incident.py / test_ops_service.py / test_ops_block_open.py
docs/hardening/Ops_Reliability_Runbook.md          # 补 CLI/自动关闭/门禁
docs/hardening/Phase4_Operational_Reliability_Report.md  # 去除已交付 Known Gap
docs/hardening/{P0_Issue_Tracker,Change_Log,Production_Hardening_Roadmap_v2}.md
```

## 6. 任务拆分（写入面互斥）

- **4-5**：IncidentLog per-check 扩展 + service 按 check 对账（自动关闭）+ 测试。
- **4-6**：OpsReliabilityRunner.tick() + 薄 CLI + 测试。
- **4-7**：RiskGuard ops provider + pipeline ops_block_open_v0 接线 + 测试。
- **4-8**：文档收尾 + Phase 4 完成状态更新。

## 7. 验证策略（环境约束）

`.venv` broken + 网络封锁 → 真实 pytest env-pending。纯模块（runner tick 逻辑、incident 对账、escalation）用 Py3.12 `importlib` 直载 + 逻辑 harness（fake repo/CB/heartbeat）；pydantic/pipeline/guard 路径用 `ast.parse` + duck-typed harness。git 写入被 sandbox 拦截 → 命令交给用户执行。

## 8. 验收映射

| 项 | 交付 | 默认 |
|---|---|---|
| Phase 4 有驱动入口 | `OpsReliabilityRunner.tick()` + CLI | 库式，显式调用 |
| Incident 自动关闭（关闭条件闭环） | per-check auto-close `auto:recovered` + 手动 close | 有 incident_log 即生效 |
| Health 恶化硬阻断开仓 | RiskGuard ops provider + pipeline 接线 | `ops_block_open_v0` OFF |
| 零回归 | 三项纯附加/兼容；CLOSE 永不受影响 | 全默认 OFF/兼容 |

```text
Phase 4 收尾 = runner 驱动 + incident 自动收敛 + 可选开仓硬门禁
纯附加、默认 OFF/兼容 = 零回归；Safety 仍是唯一 HALT 权威
保留延后：外部告警传输、last_order_age（均需外部依赖）
```
