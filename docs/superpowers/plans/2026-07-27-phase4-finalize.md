# Phase 4 收尾（Runner + 自动关闭 + 硬 block_open 门禁）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (- [ ]) syntax for tracking.

**Goal:** 把 Phase 4 从 core 推进到可运营：新增 OpsReliabilityRunner.tick() + 薄 CLI；incident 按 check 去重开单与自动关闭；可选硬 block_open 开仓门禁。

**Architecture:** 三项纯附加、默认 OFF/兼容。Safety 仍是唯一 HALT 权威（ops 只经 auto:ops 边界请求）。沿用 RiskGuard 的 provider 拦截范式；runner 为纯库式无线程。

**Tech Stack:** Python 3.12（本地 venv broken → 用 S:\Python\Python312-arm64\python.exe 直载/ast 验证）；argparse CLI；pydantic settings（已就绪）。

## 环境约束（每次 subagent dispatch 必带）
- .venv broken + 网络封锁 → pytest 不可运行。系统 Python：S:\Python\Python312-arm64\python.exe（3.12 stdlib，无 pydantic）。
- 验证：纯模块用 importlib.util.spec_from_file_location（exec_module 前先 sys.modules[spec.name]=mod）；pydantic/pipeline/guard 路径用 ast.parse + duck-typed .scratch harness。pytest 标 env-pending。
- 编辑：PowerShell Set-Content 破坏多行 Python；heredoc apply_patch 被拦截。可靠法：Python editor 脚本写入 .scratch（io.open utf-8，anchored replace 带 assert，写 newline="\n"）；或 node_repl fs 读改写（settings.py/app.py 为 CRLF 注意 EOL；settings.py 有 BOM，ast 用 utf-8-sig）。
- git 写入被 sandbox 拦截 → 精确 git 命令交用户。.scratch/ 已 gitignore。
- 忽略 AGENTS.md 的 rtk 前缀（未安装）。

## 文件结构（写入面互斥）
- Create: src/sigforge/layer5_execution/ops/runner.py（P1，任务 4-6）
- Create: src/sigforge/cli/admin_ops.py（P1，任务 4-6）
- Modify: src/sigforge/cli/admin.py（P1 注册+dispatch，任务 4-6）
- Modify: src/sigforge/layer5_execution/ops/incident.py（P2，任务 4-5）
- Modify: src/sigforge/layer5_execution/ops/service.py（P2，任务 4-5）
- Modify: src/sigforge/layer5_execution/risk/guard.py（P3，任务 4-7）
- Modify: src/sigforge/layer5_execution/pipeline.py（P3，任务 4-7）
- Tests: tests/test_ops_incident.py(扩展), tests/test_ops_service.py(扩展), tests/test_ops_runner.py(新), tests/test_ops_block_open.py(新)
- Docs（任务 4-8）: docs/hardening/{Ops_Reliability_Runbook.md, Phase4_Operational_Reliability_Report.md, P0_Issue_Tracker.md, Change_Log.md, Production_Hardening_Roadmap_v2.md}

依赖顺序：4-5 → 4-6 → 4-7 → 4-8（逐个 subagent，写入面互斥）。

---
### Task 4-5: IncidentLog per-check 维度 + service 按 check 对账（自动关闭）

**Files:** Modify ops/incident.py, ops/service.py; Test tests/test_ops_incident.py(扩展), tests/test_ops_service.py(扩展)

- [ ] Step 1: incident.py —— Incident dataclass 增加可选字段 check（放在 close_reason 之后）
    check: str | None = None
to_dict 增加 "check": self.check；from_dict 增加 check=data.get("check")。

- [ ] Step 2: incident.py —— open_incident 增加 check 参数
签名：def open_incident(self, *, severity, source, reason, now=None, incident_id=None, check=None) -> Incident:
校验 severity 后：
    resolved_source = f"ops:{check}" if check else source
    incident = Incident(incident_id=incident_id or uuid4().hex, opened_at=now or _now(), severity=severity, source=resolved_source, reason=reason, status="OPEN", check=check)
其余不变。check=None → source 保持原值（向后兼容）。

- [ ] Step 3: incident.py —— 新增 find_open_by_check / close_by_check（list_all 之后）

    def find_open_by_check(self, check: str):
        for inc in self.list_open():
            if inc.check == check:
                return inc
        return None

    def close_by_check(self, check: str, *, reason: str, now=None) -> bool:
        rows = self._load()
        changed = False
        for row in rows:
            if row.get("check") == check and row.get("status") == "OPEN":
                row["status"] = "CLOSED"; row["closed_at"] = now or _now(); row["close_reason"] = reason
                changed = True
                break
        if changed:
            self._save(rows)
        return changed

- [ ] Step 4: service.py —— evaluate 循环体整体替换为按 check 对账

        critical_names = []
        for check in report.checks:
            if not check.ok:
                severity = "SEV1" if check.severity == "critical" else "SEV2"
                if check.severity == "critical":
                    critical_names.append(check.name)
                alert = Alert(
                    alert_type="ops_" + check.name,
                    severity=severity,
                    message=check.detail,
                    payload={"score": report.score, "block_open": report.block_open},
                )
                self._emit(alert, trace_id)
                if self.incident_log is not None and self.incident_log.find_open_by_check(check.name) is None:
                    self.incident_log.open_incident(
                        severity=severity, source="ops", reason=check.detail, check=check.name
                    )
            else:
                if self.incident_log is not None and self.incident_log.find_open_by_check(check.name) is not None:
                    self.incident_log.close_by_check(check.name, reason="auto:recovered")

其余（critical→ops_escalate / _persist / return report）不变。

- [ ] Step 5: 扩展 tests/test_ops_incident.py

def test_open_with_check_sets_source():
    from sigforge.layer5_execution.ops.incident import IncidentLog
    class R:
        def __init__(s): s._={}
        def get_state(s,k,d="0"): return s._.get(k,d)
        def set_state(s,k,v): s._[k]=v
    log = IncidentLog(R())
    inc = log.open_incident(severity="SEV1", source="ops", reason="hb", check="heartbeat")
    assert inc.check == "heartbeat" and inc.source == "ops:heartbeat"
    assert log.find_open_by_check("heartbeat") is not None
    assert log.close_by_check("heartbeat", reason="auto:recovered") is True
    assert log.find_open_by_check("heartbeat") is None

def test_close_by_check_missing_false():
    from sigforge.layer5_execution.ops.incident import IncidentLog
    class R:
        def __init__(s): s._={}
        def get_state(s,k,d="0"): return s._.get(k,d)
        def set_state(s,k,v): s._[k]=v
    assert IncidentLog(R()).close_by_check("nope", reason="x") is False

- [ ] Step 6: 扩展 tests/test_ops_service.py（沿用文件内 FakeRepo/FakeAudit/Settings）

def test_dedup_open_and_auto_close():
    from sigforge.layer5_execution.ops.incident import IncidentLog
    repo = FakeRepo(); audit = FakeAudit(); log = IncidentLog(repo)
    svc = OpsReliabilityService(repo, audit, settings=Settings(), incident_log=log)
    svc.evaluate(truth_verified=False, safety_state="normal", heartbeat_age_sec=5, api_failure_count=0)
    svc.evaluate(truth_verified=False, safety_state="normal", heartbeat_age_sec=5, api_failure_count=0)
    assert len(log.list_open()) == 1
    svc.evaluate(truth_verified=True, safety_state="normal", heartbeat_age_sec=5, api_failure_count=0)
    assert log.list_open() == []
    assert log.list_all()[0].close_reason == "auto:recovered"

- [ ] Step 7: 验证（.scratch\verify_45.py）
fake package tree（sigforge/.layer5_execution/.ops 设 __path__=[]），依次 load health/notifier/incident/service，跑 Step5/Step6 断言 + 既有 incident/service 用例。命令：
    S:\Python\Python312-arm64\python.exe .scratch\verify_45.py
预期全 PASS；并对 incident.py/service.py 做 ast.parse（utf-8）。

- [ ] Step 8: Commit（交用户）
git add src/sigforge/layer5_execution/ops/incident.py src/sigforge/layer5_execution/ops/service.py tests/test_ops_incident.py tests/test_ops_service.py
git commit -m "feat(P4): 4-5 incident per-check dedup + auto-close (auto:recovered)"

---
### Task 4-6: OpsReliabilityRunner.tick() + 薄 CLI

**Files:** Create ops/runner.py, cli/admin_ops.py; Modify cli/admin.py; Test tests/test_ops_runner.py

- [ ] Step 1: 写 ops/runner.py

from __future__ import annotations
from datetime import datetime, timezone

_HEARTBEAT_TS_KEYS = ("timestamp", "ts", "updated_at", "heartbeat_at")


class OpsReliabilityRunner:
    """纯库式驱动：采集执行面输入 → OpsReliabilityService.evaluate()。无线程/定时器。"""

    def __init__(self, service, *, repository, data_dir="data", circuit_breaker=None, exchange=None):
        self.service = service
        self.repo = repository
        self.data_dir = data_dir
        self.circuit_breaker = circuit_breaker
        self.exchange = exchange

    def _truth_verified(self):
        blob = self.repo.load_execution_truth_state()
        if blob is None:
            return None
        return bool(blob.get("truth_verified"))

    def _safety_state(self):
        try:
            from sigforge.layer5_execution.safety.machine import SafetyStateMachine
            return str(SafetyStateMachine(self.repo).state.value)
        except Exception:  # noqa: BLE001
            return "unknown"

    def _heartbeat_age_sec(self):
        try:
            from sigforge.application.freqtrade_worker import read_freqtrade_heartbeat
            hb = read_freqtrade_heartbeat(self.data_dir)
        except Exception:  # noqa: BLE001
            return None
        if not hb:
            return None
        raw = None
        for k in _HEARTBEAT_TS_KEYS:
            if hb.get(k):
                raw = hb.get(k); break
        if raw is None:
            return None
        try:
            ts = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            return (datetime.now(timezone.utc) - ts).total_seconds()
        except (ValueError, TypeError):
            return None

    def _api_failures(self):
        return int(getattr(self.circuit_breaker, "api_failure_count", 0) or 0)

    def tick(self, *, trace_id=None) -> dict:
        if self.repo is None:
            return {"skipped": True, "reason": "no_repository"}
        report = self.service.evaluate(
            truth_verified=self._truth_verified(),
            safety_state=self._safety_state(),
            heartbeat_age_sec=self._heartbeat_age_sec(),
            api_failure_count=self._api_failures(),
            trace_id=trace_id,
        )
        return report.to_report()

- [ ] Step 2: 写 cli/admin_ops.py

from __future__ import annotations
import json


def cmd_ops_health_tick(args) -> int:
    from pathlib import Path
    from sigforge.persistence.repository import Repository
    from sigforge.audit.logger import AuditLogger
    from sigforge.core.config.settings import OpsSettings
    from sigforge.layer5_execution.ops.service import OpsReliabilityService
    from sigforge.layer5_execution.ops.runner import OpsReliabilityRunner
    from sigforge.layer5_execution.ops.incident import IncidentLog

    data_dir = getattr(args, "data_dir", "data")
    repo = Repository(Path(data_dir) / "sigforge.db")
    audit = AuditLogger(Path(data_dir) / "audit")
    service = OpsReliabilityService(
        repo, audit, notifier=None, incident_log=IncidentLog(repo), settings=OpsSettings()
    )
    runner = OpsReliabilityRunner(service, repository=repo, data_dir=data_dir)
    report = runner.tick()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0

- [ ] Step 3: admin.py 注册 parser（register_admin_parsers 内，任一 _add 段后）
    ops_tick = _add("ops-health-tick", help=f"{prefix}Run one ops-reliability health tick (Phase 4)")
    if ops_tick is not None:
        ops_tick.add_argument("--data-dir", default="data")
        ops_tick.add_argument("--json", action="store_true")

- [ ] Step 4: admin.py dispatch 分支（dispatch_admin 内，kill 分支附近）
    if cmd == "ops-health-tick":
        from sigforge.cli.admin_ops import cmd_ops_health_tick
        return cmd_ops_health_tick(args)

- [ ] Step 5: 写 tests/test_ops_runner.py

from __future__ import annotations
from sigforge.layer5_execution.ops.runner import OpsReliabilityRunner


class FakeService:
    def __init__(self): self.calls = []
    def evaluate(self, **kw):
        self.calls.append(kw)
        class R:
            def to_report(self): return {"ok": True, "score": "healthy", "block_open": False, "checks": []}
        return R()


class FakeRepo:
    def __init__(self, truth=None): self._truth = truth
    def load_execution_truth_state(self): return self._truth
    def get_state(self, k, d="0"): return d
    def set_state(self, k, v): pass
    def load_safety_state(self): return None


def test_no_repository_skips():
    r = OpsReliabilityRunner(FakeService(), repository=None)
    assert r.tick() == {"skipped": True, "reason": "no_repository"}


def test_tick_passes_inputs():
    svc = FakeService()
    r = OpsReliabilityRunner(svc, repository=FakeRepo(truth={"truth_verified": True}), data_dir="data")
    r._safety_state = lambda: "normal"
    r._heartbeat_age_sec = lambda: None
    out = r.tick()
    assert out["score"] == "healthy"
    assert svc.calls[0]["truth_verified"] is True
    assert svc.calls[0]["heartbeat_age_sec"] is None
    assert svc.calls[0]["api_failure_count"] == 0


def test_truth_none_when_no_blob():
    r = OpsReliabilityRunner(FakeService(), repository=FakeRepo(truth=None))
    assert r._truth_verified() is None

- [ ] Step 6: 验证（.scratch\verify_46.py）
直载 runner.py（stub service + fake repo），实例上直接赋 _safety_state/_heartbeat_age_sec lambda，跑 Step5 三用例。对 runner.py/admin_ops.py/admin.py 做 ast.parse。命令：
    S:\Python\Python312-arm64\python.exe .scratch\verify_46.py
预期 PASS。

- [ ] Step 7: Commit（交用户）
git add src/sigforge/layer5_execution/ops/runner.py src/sigforge/cli/admin_ops.py src/sigforge/cli/admin.py tests/test_ops_runner.py
git commit -m "feat(P4): 4-6 OpsReliabilityRunner.tick() + admin ops-health-tick CLI"

---
### Task 4-7: RiskGuard ops provider + pipeline ops_block_open_v0

**Files:** Modify risk/guard.py, pipeline.py; Test tests/test_ops_block_open.py

- [ ] Step 1: guard.py —— __init__ 增加 provider（risk_decision_provider 之后）
参数：ops_block_open_provider: "Callable[[], bool] | None" = None,
body（self._risk_decision_provider 之后）：self._ops_block_open_provider = ops_block_open_provider

- [ ] Step 2: guard.py —— 新增 _ops_block_open_hits（_risk_rule_hits 之后）

    def _ops_block_open_hits(self, intent: TradeIntent) -> list[str]:
        # Phase 4: 顾问式 ops 硬门禁；仅对开新风险的意图，CLOSE 永不受影响。
        if self._ops_block_open_provider is None:
            return []
        if intent.intent_type not in _OPENS_NEW_RISK:
            return []
        try:
            blocked = bool(self._ops_block_open_provider())
        except Exception:  # noqa: BLE001
            return []
        return ["[OPS_BLOCK_OPEN] ops health degraded — opens blocked"] if blocked else []

- [ ] Step 3: guard.py —— pre() 接入（risk_rule_hits 检查块之后、thin_hits 之前）
        ops_hits = self._ops_block_open_hits(intent)
        if ops_hits:
            return RiskCheckResult(passed=False, reasons=ops_hits, phase="pre")

- [ ] Step 4: pipeline.py —— ctor 参数 + self（protector_stops_v0 之后）
参数：ops_block_open_v0: bool = False,
body：self.ops_block_open_v0 = bool(ops_block_open_v0)

- [ ] Step 5: pipeline.py —— 注入 provider（RiskGuard(...) 构造前，约 line 200）

        def _ops_block_open() -> bool:
            if repository is None:
                return False
            import json as _json
            raw = repository.get_state("ops_health", "")
            if not raw:
                return False
            try:
                return bool(_json.loads(raw).get("block_open"))
            except (ValueError, TypeError):
                return False

        ops_provider = _ops_block_open if self.ops_block_open_v0 else None
RiskGuard(...) 关键字参数追加：ops_block_open_provider=ops_provider,

- [ ] Step 6: 写 tests/test_ops_block_open.py（单元测私有方法，避开真实 RiskContext/pydantic）

from __future__ import annotations
from sigforge.contracts.intent import IntentType
from sigforge.layer5_execution.risk.guard import RiskGuard


class FakeEngine:
    def pre_check(self, intent, ctx): raise AssertionError("not reached in these tests")


def _intent(intent_type):
    class I: pass
    i = I(); i.intent_type = intent_type
    return i


def _guard(provider):
    return RiskGuard(FakeEngine(), ops_block_open_provider=provider)


def test_block_open_denies_open_long():
    g = _guard(lambda: True)
    hits = g._ops_block_open_hits(_intent(IntentType.OPEN_LONG))
    assert hits and "OPS_BLOCK_OPEN" in hits[0]


def test_block_open_allows_close():
    g = _guard(lambda: True)
    assert g._ops_block_open_hits(_intent(IntentType.CLOSE)) == []


def test_provider_false_no_hit():
    g = _guard(lambda: False)
    assert g._ops_block_open_hits(_intent(IntentType.OPEN_LONG)) == []


def test_no_provider_no_hit():
    g = _guard(None)
    assert g._ops_block_open_hits(_intent(IntentType.OPEN_LONG)) == []


def test_provider_raises_swallowed():
    def boom(): raise RuntimeError("x")
    g = _guard(boom)
    assert g._ops_block_open_hits(_intent(IntentType.OPEN_LONG)) == []

- [ ] Step 7: 验证
对 guard.py/pipeline.py 做 ast.parse（utf-8）。tests/test_ops_block_open.py 依赖真实 RiskGuard(pydantic RiskEngine 类型注解)——若能 import 则跑；否则标 env-pending，改在 .scratch\verify_47.py 里用 ast.parse 确认新方法/pre() 接入锚点存在（grep _ops_block_open_hits 出现在 pre 与方法定义两处）。命令：
    S:\Python\Python312-arm64\python.exe .scratch\verify_47.py
预期 PASS（结构校验）。

- [ ] Step 8: Commit（交用户）
git add src/sigforge/layer5_execution/risk/guard.py src/sigforge/layer5_execution/pipeline.py tests/test_ops_block_open.py
git commit -m "feat(P4): 4-7 RiskGuard ops_block_open provider + pipeline ops_block_open_v0"

---

### Task 4-8: 文档收尾 + Phase 4 完成状态

**Files:** Modify docs/hardening/{Ops_Reliability_Runbook.md, Phase4_Operational_Reliability_Report.md, P0_Issue_Tracker.md, Change_Log.md, Production_Hardening_Roadmap_v2.md}

- [ ] Step 1: Runbook 补充
新增小节：§8 CLI（sig-forge admin ops-health-tick --data-dir data；说明它跑一轮 tick 并打印 report）；§3 incident 关闭条件补「自动关闭：check 恢复 healthy → close_reason=auto:recovered；手动关闭仍可用」；§4 门禁补「ops_block_open_v0=ON 时 block_open 成为开仓硬门禁（[OPS_BLOCK_OPEN]），CLOSE 豁免」。

- [ ] Step 2: Phase4 报告更新
Known Gaps 移除已交付项：删「周期调度 runner」「incident 自动关闭」「硬 block_open 门禁」三条；保留「外部告警传输」「last_order_age」。Delivered 表追加 runner / CLI / per-check auto-close / ops provider 四行。结尾 verdict 改为 Phase 4 = COMPLETE（含 runner + 自动关闭 + 门禁）。

- [ ] Step 3: P0_Issue_Tracker.md
把 Phase 4 状态行由「COMPLETE (core)」改为「COMPLETE」，删「Deferred」中已交付三项，保留外部传输/last_order_age。Next allowed 保持 Start Phase 5。

- [ ] Step 4: Change_Log.md 追加 4 行（4-5/4-6/4-7/4-8，格式同前，Commit 列 (pending)）。

- [ ] Step 5: Production_Hardening_Roadmap_v2.md
Phase 4 状态标签由 [CORE DONE ...] 改为 [DONE — runner+自动关闭+block_open 门禁]；Status 行同步；保留延后两项说明。

- [ ] Step 6: 验证
node_repl fs 或 rg 确认各文档锚点替换成功、无 mojibake（Get-Content -Encoding UTF8 抽查中文行）。

- [ ] Step 7: Commit（交用户）
git add docs/hardening/Ops_Reliability_Runbook.md docs/hardening/Phase4_Operational_Reliability_Report.md docs/hardening/P0_Issue_Tracker.md docs/hardening/Change_Log.md docs/hardening/Production_Hardening_Roadmap_v2.md docs/superpowers/specs/2026-07-27-phase4-finalize-design.md docs/superpowers/plans/2026-07-27-phase4-finalize.md
git commit -m "docs(P4): Phase 4 收尾 report/runbook/tracker/roadmap + Phase 4 COMPLETE"

---

## 最终
- 全实现完成后：整体 code review 一遍；调用 superpowers:finishing-a-development-branch。
- 交用户完整 git 序列（4 提交 + push origin develop/production-hardening）。
