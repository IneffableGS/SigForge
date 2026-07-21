# Handoff — Native Shadow / Testnet / Small-Capital Live

> 给另一台 AI / 另一会话：打开本仓库后 **先读本文件**，再按 Plan 从 **Task B3** 继续。

**Last updated:** 2026-07-21  
**Branch:** `master`（已与 `origin/master` 同步）  
**HEAD at handoff:** `83c8feb`

---

## 1. 目标（一句话）

方案 2（脊柱小硬化 + 运营包）：交付 **Native Dry Run → Binance Testnet Soak → ≤200 USDT Live** 升档能力。不新建执行引擎。

---

## 2. 必读（按序）

1. 本文件 `HANDOFF-native-soak.md`
2. Design Spec（Accepted）：`docs/superpowers/specs/2026-07-20-native-shadow-testnet-live-design.md`
3. Implementation Plan（从 B3 起勾选执行）：`docs/superpowers/plans/2026-07-20-native-shadow-testnet-live.md`
4. 进度账本：`.superpowers/sdd/progress.md`
5. 规范：`.cursor/rules/development.mdc` · `architecture.mdc` · `quant_os.mdc`

---

## 3. 环境确认

```bash
cd <repo-root>   # 例如 D:\SigForge
git fetch origin
git checkout master
git pull origin master
git log -1 --oneline   # 期望 ≥ 83c8feb
```

不必依赖旧 worktree；实现已合并进 `master`。若需隔离，可从当前 master 新建分支再做剩余 Task。

---

## 4. 已完成

| WP | Status | Key commits |
|----|--------|-------------|
| A1 | ✅ | `4f6303e` TradingMode.DRY_RUN + allow_real_order 强制 false |
| A2 | ✅ | `614fa7b` build_dry_run_app |
| A3 | ✅ | `1270d97` dry_run submit deny |
| A4 | ✅ | `1f6eb16` CLI `--shadow-dry-run`（≠ 单次 `--dry-run` 预检） |
| B1 | ✅ | `a763d3b` FT fill-ingest → `ft_shadow_alpha`（不再写升档 `live_alpha`） |
| B2 | ✅ | `1d5d7f8` Native OMS fill → `live_alpha`（`native_alpha_projection_v0`，默认 OFF） |

进度备注：`83c8feb` 更新了 SDD progress（B2 完成）。

---

## 5. 剩余任务（严格按序，一次一个 Task）

### WP-B（进行中）

| Task | 做什么 | 主要产物 | 建议 commit message |
|------|--------|----------|---------------------|
| **B3** ← **下一步** | Sample Quality | `src/sigforge/layer7_evolution/alpha/sample_quality.py` + `tests/test_sample_quality.py` | `feat: add Native live_alpha sample quality assessor` |
| **B4** | valid 计数进 progress/ops_gate；ratio&lt;95% 仅 Warning | `sample_progress.py` / `ops_gate.py` + `tests/test_sample_progress_valid.py` | `feat: count valid Native samples for soak gate; ratio warning only` |

**WP-B 回归：**

```bash
pytest tests/test_fill_ingest_ft_shadow_alpha.py tests/test_native_alpha_projection.py tests/test_sample_quality.py tests/test_sample_progress_valid.py tests/integration/test_wp_g01b_golden_chain.py -q
```

### WP-C

| Task | 做什么 |
|------|--------|
| C1 | P0 Emergency（复用 Kill + `promotion_locked`）；`emergency_gate.py`；flag `emergency_gate_v0` |
| C2 | 分阶段 `evaluate_ops_gate` + CLI `--phase`；flag `ops_gate_phases_v0` |
| C3 | Capital Thin Limits（含 `live_capital_max_usdt=200`、`max_daily_loss_percent=0.10`） |
| C4 | soft-block：**仅** live + phase2_no_go；testnet soak 不饿死 |

**WP-C 回归：**

```bash
pytest tests/test_emergency_gate.py tests/test_ops_gate_phases.py tests/test_capital_thin_limits_settings.py tests/test_live_mvp_flags_default_off.py tests/integration/test_wp_g01b_golden_chain.py -q
```

### WP-D

| Task | 做什么 |
|------|--------|
| D1 | `docs/ops/native-shadow-testnet-live-runbook.md` |
| D2 | `docs/implementation/Native_Soak_WP_Checklist.md` |
| D3 | 降级 `docs/ops/p0-live-alpha-runbook.md`；链到 Live MVP Checklist |
| D4 | 最终回归门（Plan 内命令全绿） |

---

## 6. 硬约束（违反即返工）

- **Flags 默认 OFF**；可回滚；不删 EventStore / Ledger / Fill 事实。
- **G01-B / PEW T0** 每 WP 保持绿；禁止 glue / bus forge。
- **不新增** Risk Engine、Emergency Service（薄闩模块可以）、Phase3、Runner、Dashboard。
- **不改** OMS / RiskGuard / ApprovalPolicy **核心合同**（仅扩展枚举、配置键、闩、投影过滤）。
- **唯一成交真相：** `OMS.record_fill()`。
- **双轨 Analytics：** Native Outcome/Fill → `live_alpha`（升档）；Freqtrade → `ft_shadow_alpha`（可选 Shadow，不参与升档）。
- **Shadow = Native Dry Run**（`mode=dry_run`，`allow_real_order=false`）；不是 Freqtrade。
- Dry Run / paper **不计**升档 `live_alpha`。
- **升档必须 rebuild app**；禁止 ModeRuntime promote 热切换 Fake↔Binance。
- Phase2 Hard：`valid_samples >= 50` + soak ≥14d + capital ≤200 USDT；`valid_ratio < 0.95` **仅 Warning**（不进 blockers）。
- Position Sync：Promotion/Restart **Mandatory**；15/30min 仅为 Runbook 建议。
- HITL 必须；不宣称 Production Ready。
- 流程：Small Changes / Incremental / TDD → 最小实现 → 回归 → commit → 更新 `.superpowers/sdd/progress.md`。

### Flag 建议（默认 OFF）

- `execution.dry_run_mode_v0`（若仍靠 mode 构造即可，以 Plan 为准）
- `execution.native_alpha_projection_v0`（已落地，默认 OFF）
- `execution.emergency_gate_v0`
- `execution.ops_gate_phases_v0`
- `execution.capital_thin_limits_v0`

---

## 7. 启动 Prompt（复制到另一 AI）

```text
你在 SigForge 仓库继续「Native Shadow / Testnet / Small-Capital Live」实现。

先读：
1. HANDOFF-native-soak.md
2. docs/superpowers/specs/2026-07-20-native-shadow-testnet-live-design.md
3. docs/superpowers/plans/2026-07-20-native-shadow-testnet-live.md（从 Task B3 起）
4. .superpowers/sdd/progress.md

现状：master，HEAD ≥ 83c8feb；WP-A1..A4、B1、B2 已完成。
下一步：严格按 Plan 执行 Task B3（Sample Quality），TDD → 最小实现 → 回归 → commit → 更新 progress。

硬约束见 HANDOFF §6。不要重新设计；不要跳 Task；不要一次改多个核心模块。
```

---

## 8. 关键已落地线索（避免重复造轮）

| 能力 | 位置 |
|------|------|
| DRY_RUN 合同 | `src/sigforge/contracts/trading_context.py` |
| `build_dry_run_app` | `src/sigforge/application/factory.py` |
| dry_run submit deny | `src/sigforge/layer5_execution/pipeline.py` |
| `--shadow-dry-run` | `src/sigforge/cli/trade.py` |
| FT → `ft_shadow_alpha` | `src/sigforge/layer5_execution/bridge/fill_ingest.py` |
| Native → `live_alpha` | `src/sigforge/layer7_evolution/alpha/native_projection.py`（pipeline 挂钩） |
| Flag 登记 | `src/sigforge/core/config/settings.py`、`tests/integration/flags.py` |

每 Task 额外建议：

```bash
pytest tests/integration/test_wp_g01b_golden_chain.py tests/test_live_mvp_flags_default_off.py -q
```

---

## 9. 完成定义（整包）

- B3→D4 全部按 Plan 勾选完成且测试绿  
- progress 账本与 commits 对齐  
- 文档无 TBD；升档唯一手册为 Native Runbook  
- Flags 仍默认 OFF；不宣称 Production Ready  

---

*本文件仅为跨工具交接；权威需求与步骤仍以 Spec + Plan 为准。*
