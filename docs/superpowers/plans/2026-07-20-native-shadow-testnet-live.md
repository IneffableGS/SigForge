# Native Shadow / Testnet / Small-Capital Live — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 以方案 2（脊柱小硬化 + 运营包）交付 Native Dry Run → Testnet soak → ≤200 USDT Live 升档能力：显式 Dry Run、Native Outcome→alpha（含 Sample Quality）、P0 Emergency + 分阶段 ops_gate、Capital Thin Limits、Native Runbook/Checklist。

**Architecture:** 不新建执行引擎。扩展 `TradingMode.DRY_RUN` + `build_dry_run_app`；成交仍仅 `OMS.record_fill()`；alpha 投影挂 Native Outcome；Emergency 复用 `kill_switch`/`HALTED` + `promotion_locked`；ops_gate 分 phase1/phase2；文档为唯一升档手册。

**Tech Stack:** Python 3.11+ · 现有 `application/factory` · `layer5_execution` · `layer7_evolution/alpha` · pytest · 现有 CLI `admin ops-gate`

**Spec:** `docs/superpowers/specs/2026-07-20-native-shadow-testnet-live-design.md`（Accepted + Ops Safety patches）

## Global Constraints

- G01-B / PEW 边界必须绿；禁止 glue / bus forge。
- Flags / 新能力默认 OFF；可一键回滚；不删 EventStore / Ledger / Fill 事实。
- 不新增 Risk Engine、Emergency Service、Phase3、Runner、Dashboard。
- 不修改 OMS / RiskGuard / ApprovalPolicy **核心合同**（仅扩展枚举、配置键、闩、投影过滤）。
- 不把 Freqtrade 拉回升档主路径；`require_ft_health` 在 Native 升档配置为 false。
- Phase2 Hard：`valid_samples >= 50` + soak ≥14d + capital≤200；`valid_ratio < 0.95` 仅 Warning。
- Position Sync：Promotion/Restart **Mandatory**；15/30min 仅为 Runbook 默认。
- CI 回归：`tests/integration/test_wp_g01b_golden_chain.py` + PEW + `test_live_mvp_flags_default_off.py`。

### 文件地图

| 区域 | 路径 |
|------|------|
| Mode 合同 | `src/sigforge/contracts/trading_context.py` |
| 工厂 | `src/sigforge/application/factory.py` |
| ModeRuntime | `src/sigforge/application/mode_runtime.py` |
| Adapter 守卫 | `src/sigforge/layer5_execution/exchange/binance.py` 或 pipeline submit 前守卫 |
| Alpha 投影 | `src/sigforge/layer5_execution/pipeline.py` / outcome 路径；`bridge/fill_ingest.py` |
| Sample Quality | `src/sigforge/layer7_evolution/alpha/sample_quality.py`（新建） |
| Ops gate | `src/sigforge/layer7_evolution/alpha/ops_gate.py`、`sample_progress.py` |
| Settings | `src/sigforge/core/config/settings.py`、`config/sigforge.yaml` |
| CLI | `src/sigforge/cli/admin.py`、`src/sigforge/cli/trade.py` |
| 文档 | `docs/ops/native-shadow-testnet-live-runbook.md`、`docs/implementation/Native_Soak_WP_Checklist.md` |
| 测试 | `tests/test_dry_run_*.py`、`tests/test_native_alpha_*.py`、`tests/test_ops_gate_phases.py` 等 |

### Flag 建议（默认 OFF）

- `execution.dry_run_mode_v0`
- `execution.native_alpha_projection_v0`
- `execution.emergency_gate_v0`
- `execution.ops_gate_phases_v0`
- `execution.capital_thin_limits_v0`

（若某能力可无 flag、仅靠 mode 构造断言，则在该 WP 注明；原则仍是默认不改变现有 paper/G01-B 行为。）

---

## WP-A: Dry Run 显式能力

**目标:** `mode=dry_run` 进程语义；`allow_real_order=false` 构造强制；Binance 配置可注入但 submit 失败关闭；CLI 与单次 `--dry-run` 区分。

### Task A1: TradingMode.DRY_RUN + Context 断言

**Files:**
- Modify: `src/sigforge/contracts/trading_context.py`
- Test: `tests/test_trading_context_dry_run.py`

**Interfaces:**
- Produces: `TradingMode.DRY_RUN = "dry_run"`
- Produces: helper 或工厂约定：`mode=DRY_RUN` ⇒ `allow_real_order` 必须为 `False`

- [ ] **Step 1: Write failing test**

```python
# tests/test_trading_context_dry_run.py
import pytest
from decimal import Decimal
from sigforge.contracts.trading_context import (
    CapitalLimit,
    TradingContext,
    TradingMode,
)

def test_trading_mode_has_dry_run():
    assert TradingMode.DRY_RUN == "dry_run"

def test_dry_run_context_rejects_allow_real_order_true():
    with pytest.raises(ValueError, match="allow_real_order"):
        TradingContext(
            mode=TradingMode.DRY_RUN,
            venue="binance_testnet",
            risk_profile="dry",
            approval_policy="hitl",
            capital_limit=CapitalLimit(max_usdt=Decimal("200")),
            allow_real_order=True,
        )
```

- [ ] **Step 2: Run test — expect FAIL**

```bash
pytest tests/test_trading_context_dry_run.py -v
```

- [ ] **Step 3: Minimal implementation**

在 `TradingMode` 增加 `DRY_RUN = "dry_run"`。在 `TradingContext` 上用 `model_validator`：若 `mode == DRY_RUN` 且 `allow_real_order`，raise `ValueError`。

- [ ] **Step 4: Run test — expect PASS**

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/contracts/trading_context.py tests/test_trading_context_dry_run.py
git commit -m "feat: add TradingMode.DRY_RUN with allow_real_order forced false"
```

### Task A2: build_dry_run_app

**Files:**
- Modify: `src/sigforge/application/factory.py`
- Modify: `src/sigforge/application/mode_runtime.py`（绑定 dry_run Context）
- Test: `tests/test_dry_run_factory.py`

**Interfaces:**
- Produces: `build_dry_run_app(*, config_dir, data_dir, with_execution=True, env=None, settings=None) -> SigForgeApp`
- Consumes: BinanceExchange(testnet=True)；`allow_real_order=False`；`app.mode == "dry_run"`

- [ ] **Step 1: Write failing test**

```python
# tests/test_dry_run_factory.py
from sigforge.application.factory import build_dry_run_app
from sigforge.core.config.settings import EnvSettings

def test_build_dry_run_app_mode_and_no_real_order(tmp_path):
    app = build_dry_run_app(
        config_dir="config",
        data_dir=tmp_path / "data",
        with_execution=False,
        env=EnvSettings(api_key="k", api_secret="s"),
    )
    assert app.mode == "dry_run"

def test_build_dry_run_app_with_execution_sets_context(tmp_path, monkeypatch):
    # When with_execution=True and keys present, mode_runtime.context.allow_real_order is False
    app = build_dry_run_app(
        config_dir="config",
        data_dir=tmp_path / "data",
        with_execution=True,
        env=EnvSettings(api_key="k", api_secret="s"),
    )
    assert app.mode == "dry_run"
    assert app.mode_runtime is not None
    ctx = app.mode_runtime.context
    assert ctx.allow_real_order is False
    assert ctx.mode.value == "dry_run"
```

- [ ] **Step 2: Run — expect FAIL（build_dry_run_app missing）**

- [ ] **Step 3: Implement `build_dry_run_app`**

镜像 `build_testnet_app`：注入 `BinanceExchange(..., testnet=True)`，`bind_mode_runtime(..., mode="dry_run")`，强制 `allow_real_order=False`。`build_app_for_mode("dry_run")` 路由到此函数（若存在统一入口则扩展）。

- [ ] **Step 4: PASS + Commit**

```bash
git commit -m "feat: add build_dry_run_app for Native Shadow mode"
```

### Task A3: Adapter / pipeline 禁真单守卫

**Files:**
- Modify: `src/sigforge/layer5_execution/pipeline.py`（submit 前检查 Context）**或** BinanceExchange 包装；优先 pipeline 统一守卫以免 Fake 路径误伤
- Test: `tests/test_dry_run_submit_denied.py`

**Interfaces:**
- Produces: 当 `trading_context.allow_real_order is False` 且非 Fake 演练路径需要拒真单时，submit 返回失败关闭（明确错误，非 success ACK）
- Dry Run 使用真实 Binance 客户端时：**禁止**调用会创建订单的 ccxt create_order

推荐：在 pipeline 调用 `exchange.submit_order` 前：

```python
if ctx is not None and not ctx.allow_real_order and ctx.mode == TradingMode.DRY_RUN:
    return OrderResult(success=False, message="[DRY_RUN] real submit denied", ...)
```

（具体 OrderResult 字段对齐现有类型。）

- [ ] **Step 1: Failing test** — dry_run Context 下 mock exchange，断言 `submit_order` **未被调用**，且结果失败
- [ ] **Step 2: Implement guard**
- [ ] **Step 3: PASS + Commit** `fix: deny venue submit when dry_run allow_real_order false`

### Task A4: CLI 命名区分

**Files:**
- Modify: `src/sigforge/cli/trade.py`（或 main 入口）
- Modify: 相关 help 文案

- [ ] 增加 `--mode dry_run` 或 `trade --shadow-dry-run` 走 `build_dry_run_app`
- [ ] Help 明确：进程级 Dry Run ≠ 单次 `--dry-run` 风控预检
- [ ] 测试：argparse/help 或轻量调用测试
- [ ] Commit: `docs/cli: distinguish dry-run mode from --dry-run precheck`

### WP-A 回归

```bash
pytest tests/test_trading_context_dry_run.py tests/test_dry_run_factory.py tests/test_dry_run_submit_denied.py tests/test_live_mvp_flags_default_off.py tests/integration/test_wp_g01b_golden_chain.py -q
```

**Rollback:** 不调用 `build_dry_run_app`；关 `dry_run_mode_v0`（若引入）。

---

## WP-B: Native Outcome → alpha + Sample Quality

**目标:** 升档 `live_alpha` 仅来自 Native OMS 闭环；FT fill-ingest 改为 `ft_shadow_alpha`（或不写）；Sample Quality 过滤计数。

### Task B1: FT ingest 不再写升档 live_alpha

**Files:**
- Modify: `src/sigforge/layer5_execution/bridge/fill_ingest.py`（约 kind 赋值处）
- Test: `tests/test_fill_ingest_ft_shadow_alpha.py`（扩展现有 `tests/test_fill_ingest_paper.py` 模式）

```python
# FT / non-paper engine → kind "ft_shadow_alpha" (not "live_alpha")
# PAPER → still "paper_alpha"
```

- [ ] Failing test: freqtrade fill ingest ⇒ ledger kind `ft_shadow_alpha`，且无新 `live_alpha`
- [ ] Implement
- [ ] Commit: `fix: stop FT fill-ingest from writing promotion live_alpha`

### Task B2: Native Outcome 投影 → live_alpha

**Files:**
- Create or Modify: projection hook near PEW outcome / pipeline after `OMS.record_fill`（优先现有 outcome 写入点；搜索 `EvaluationLedger` + outcome）
- Flag: `execution.native_alpha_projection_v0` 默认 OFF
- Test: `tests/test_native_alpha_projection.py`

**规则:**
- 仅 `mode in {testnet, live}` 且存在 `fill_id`
- payload 含：`mode`, `venue`, `fill_id`, `outcome_id`, `fee_usdt`（或 fee）, `correlation_id`
- 幂等：同 `fill_id` 不重复插入

- [ ] Flag OFF：无投影  
- [ ] Flag ON + fake testnet mode Context：一次 fill ⇒ 一条 `live_alpha`  
- [ ] 重复 fill_id ⇒ 仍一条  
- [ ] Commit: `feat: project Native Outcome fills to live_alpha when flag on`

### Task B3: Sample Quality 模块

**Files:**
- Create: `src/sigforge/layer7_evolution/alpha/sample_quality.py`
- Test: `tests/test_sample_quality.py`

```python
@dataclass
class SampleQualityReport:
    total: int
    valid: int
    invalid: int
    valid_ratio: float
    warnings: list[str]

def assess_live_alpha_row(payload: dict, *, mode: str | None) -> tuple[bool, str]:
    """Return (ok, reason)."""

def summarize_sample_quality(rows: list[dict]) -> SampleQualityReport:
    ...
```

Hard 不合格：缺 fill_id、无 fill 闭环标记、缺 fee、orphan、mode 非 testnet/live、重复 id。

- [ ] TDD 覆盖上述 case  
- [ ] Commit: `feat: add Native live_alpha sample quality assessor`

### Task B4: sample_progress / ops_gate 使用 valid 计数

**Files:**
- Modify: `src/sigforge/layer7_evolution/alpha/sample_progress.py`
- Modify: `src/sigforge/layer7_evolution/alpha/ops_gate.py`
- Test: `tests/test_sample_progress_valid.py`

- [ ] `live_count` / gate 样本改为 **valid** 计数  
- [ ] `valid_ratio < 0.95` 时 ops_gate 增加 check `status="warning"`（或 skipped/pass + message），**不**进入 blockers  
- [ ] Commit: `feat: count valid Native samples for soak gate; ratio warning only`

### WP-B 回归

```bash
pytest tests/test_fill_ingest_ft_shadow_alpha.py tests/test_native_alpha_projection.py tests/test_sample_quality.py tests/test_sample_progress_valid.py tests/integration/test_wp_g01b_golden_chain.py -q
```

**Rollback:** 关 `native_alpha_projection_v0`；FT kind 变更保留（避免再污染升档样本）。

---

## WP-C: P0 Emergency + Phase1/2 ops_gate + Capital Thin Limits

**目标:** Emergency 闩；分阶段 verdict；Thin Limits 配置；CLI `--phase`。

### Task C1: Emergency 状态（复用 Kill + promotion_locked）

**Files:**
- Create: `src/sigforge/application/emergency_gate.py`（薄模块，非 Risk Engine）
- Modify: `TradingContext` 可选字段 `promotion_locked: bool = False` 与/或 `emergency_reason: str | None = None`（加法字段，不改核心语义）
- Flag: `execution.emergency_gate_v0` 默认 OFF
- Test: `tests/test_emergency_gate.py`

```python
@dataclass
class EmergencyState:
    active: bool
    reason: str = ""
    promotion_locked: bool = False

def activate_emergency(runtime, reason: str) -> EmergencyState:
    """Set kill_switch=True, trading_state=HALTED, promotion_locked=True."""

def clear_emergency(runtime) -> EmergencyState:
    """Manual clear only — never auto."""
```

- [ ] Active ⇒ opens 被既有 Kill 路径拒绝（集成现有 RiskGuard 测试模式）  
- [ ] Active ⇒ `promotion_locked` True  
- [ ] clear 仅显式调用  
- [ ] Commit: `feat: P0 emergency latch via kill_switch and promotion_locked`

### Task C2: 分阶段 evaluate_ops_gate

**Files:**
- Modify: `src/sigforge/layer7_evolution/alpha/ops_gate.py`
- Modify: `src/sigforge/cli/admin.py`（`--phase 1|2|all`）
- Flag: `execution.ops_gate_phases_v0` 默认 OFF 时保持旧单一 verdict 兼容；ON 时输出 phase1/phase2
- Test: `tests/test_ops_gate_phases.py`

**Phase1 Hard（自动化可测子集）:** Emergency CLEAR；其余清单项可先以 settings/证据钩子或 `checks` 占位 + Runbook（自动化：至少 emergency + dry_run_days 若有持久化；最小：emergency clear + require_ft_health false）

**Phase2 Hard:** Emergency CLEAR；soak≥14；valid≥50；capital_max≤200；thin limits 键存在；`opens_blocked` false（若可注入 PositionSync）

**Warning:** valid_ratio < 0.95  
**Observation:** gap/decay/excess（不进 blockers）  
**FT health:** skipped when `require_ft_health=false`

```python
def evaluate_ops_gate_phased(..., phase: Literal[1, 2, "all"] = "all") -> OpsGatePhasedResult:
    ...
```

- [ ] TDD：样本不足 ⇒ phase2 no_go，phase1 可 go（emergency clear）  
- [ ] TDD：emergency active ⇒ 两阶段均 no_go  
- [ ] TDD：valid_ratio 低 ⇒ warning check，verdict 仍可 go（若 valid≥50）  
- [ ] CLI：`sig-forge admin ops-gate --phase 2`  
- [ ] Commit: `feat: phased ops_gate with emergency override and ratio warning`

### Task C3: Capital Thin Limits 配置

**Files:**
- Modify: `src/sigforge/core/config/settings.py`（SigForgeSettings / Capital 相关）
- Modify: `config/sigforge.yaml`（注释默认；Native live 档文档写 200）
- Wire: CapitalGuard 或 RiskGuard 读取（**最小**：配置存在 + ops_gate 检查键；日亏触发可复用现有 halt 钩子若已有，否则先配置+gate 检查，日亏执行闩放在有现成 PnL 日聚合处）
- Flag: `execution.capital_thin_limits_v0`
- Test: `tests/test_capital_thin_limits_settings.py`

默认值（Live 升档档）：

| 键 | 默认 |
|----|------|
| live_capital_max_usdt | 200 |
| max_position_notional_usdt | 100 |
| max_open_orders | 3 |
| max_total_exposure_usdt | 200 |
| max_daily_loss_percent | 0.10 |
| max_daily_loss_usdt | null（有值则优先） |

```python
def effective_max_daily_loss_usdt(settings) -> Decimal:
    if settings.max_daily_loss_usdt is not None:
        return Decimal(str(settings.max_daily_loss_usdt))
    return Decimal(str(settings.live_capital_max_usdt)) * Decimal(str(settings.max_daily_loss_percent))
```

- [ ] Settings 测试  
- [ ] ops_gate phase2 检查 thin limits 已配置  
- [ ] Commit: `feat: capital thin limit settings for small-capital live`

### Task C4: Soft-block 仅 live + phase2_no_go

**Files:**
- Modify: `should_soft_block_open` / factory `_ops_gate_soft_block`
- Test: 扩展 `tests/test_ops_gate_phases.py`

- [ ] testnet + phase2_no_go ⇒ **不** soft-block  
- [ ] live + phase2_no_go ⇒ soft-block 开仓类  
- [ ] emergency active ⇒ soft-block 开仓类（任意 mode∈testnet/live）  
- [ ] Commit: `fix: soft-block live opens on phase2_no_go; never starve testnet soak`

### WP-C 回归

```bash
pytest tests/test_emergency_gate.py tests/test_ops_gate_phases.py tests/test_capital_thin_limits_settings.py tests/test_live_mvp_flags_default_off.py tests/integration/test_wp_g01b_golden_chain.py -q
```

**Rollback:** 关 `emergency_gate_v0` / `ops_gate_phases_v0` / `capital_thin_limits_v0`。

---

## WP-D: Native Runbook + Checklist + P0 降级

**目标:** 唯一升档手册；Promotion Checklist；Sync 默认建议；旧 P0 降级声明。

### Task D1: Native Runbook

**Files:**
- Create: `docs/ops/native-shadow-testnet-live-runbook.md`

必须包含：
- Stage 0–4（本机 Dry Run → 本机短 Testnet → VPS soak → Live≤200）  
- 重建 app 纪律（非 promote）  
- P0 Emergency allow/deny  
- Sample Quality / Phase1 / Phase2  
- Capital Thin Limits  
- Promotion Checklist（§7 全文）  
- Position Sync：**Promotion/Restart Mandatory**；Testnet **30min** / Live **15min** 为 **Runbook Default Recommendation（非 Hard Gate）**  
- Non-claim  

- [ ] 写完自检无 TBD  
- [ ] Commit: `docs(ops): add native shadow/testnet/live runbook`

### Task D2: Native_Soak_WP_Checklist

**Files:**
- Create: `docs/implementation/Native_Soak_WP_Checklist.md`

含：WP-A…D 勾选、T0 回归命令、Promotion Checklist、flags 默认 OFF 表、链到 Spec/Plan/Runbook。

- [ ] Commit: `docs: add Native Soak WP checklist`

### Task D3: 降级旧 P0 + 链接 Live MVP Checklist

**Files:**
- Modify: `docs/ops/p0-live-alpha-runbook.md`（文首 Deprecated for promotion）  
- Modify: `docs/implementation/Live_MVP_WP_Checklist.md`（Ops 段链到 Native Runbook）

- [ ] Commit: `docs: demote P0 FT runbook; link native promotion runbook`

### Task D4: 最终回归门

```bash
pytest tests/integration/test_wp_g01b_golden_chain.py tests/integration/test_pew_exit_smoke.py tests/test_pew0_intent_wiring.py tests/test_pew1_outcome_wiring.py tests/test_live_mvp_flags_default_off.py tests/test_trading_context_dry_run.py tests/test_dry_run_factory.py tests/test_sample_quality.py tests/test_ops_gate_phases.py tests/test_emergency_gate.py -q
```

- [ ] 全绿  
- [ ] Commit: `test: native soak exit regression bundle`（若需聚合标记；否则仅确认）

**Rollback:** 文档可逆；代码 flags OFF。

---

## 计划自检（相对 Spec）

| Spec 要求 | 计划落点 |
|-----------|----------|
| Dry Run 显式 / 禁真单 / 重建 app | WP-A |
| Native→live_alpha；FT 不写升档 | WP-B1/B2 |
| Sample Quality；valid≥50 Hard；ratio Warning | WP-B3/B4、WP-C2 |
| P0 Emergency；Kill+promotion_locked | WP-C1 |
| Phase1/2 ops_gate | WP-C2 |
| Capital Thin Limits；daily loss % | WP-C3 |
| Soft-block 不误杀 testnet | WP-C4 |
| Runbook + Checklist + P0 降级 | WP-D |
| Sync Mandatory vs 15/30 Default | WP-D1 文案 |
| 无新 Risk Engine / Phase3 / Runner | Global Constraints |
| G01-B / flags OFF | 每 WP 回归 |

占位符扫描：无 TBD。命名：`build_dry_run_app`、`ft_shadow_alpha`、`promotion_locked`、`evaluate_ops_gate_phased` 前后一致。

---

## 执行交接

Plan 已保存至 `docs/superpowers/plans/2026-07-20-native-shadow-testnet-live.md`。

**两种执行方式：**

1. **Subagent-Driven（推荐）** — 每任务新 subagent，任务间审查  
2. **Inline Execution** — 本会话按 executing-plans 批量推进并设检查点  

选哪一种？
