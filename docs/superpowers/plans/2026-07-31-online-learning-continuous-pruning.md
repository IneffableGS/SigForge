# Online Learning Layer（Phase 4 首版）：持续淘汰治理（Continuous Alpha Pruning）

**Goal:** 把 3A 的单点裁判（`evaluate_gate`）升级为时间序列稳健淘汰器——离线周期性扫描历史 scorecard 判定，滚动窗口连续确认后，产出 dry_run 降级提案。只减不加，绝不自动生效。
**Architecture:** 纯离线批处理，归属 `layer7_evolution/alpha/`。只读 EvaluationLedger 历史判定，产 `ConfigPatch(dry_run=True)` + 报告，默认 OFF、可回测、可撤销。
**Tech Stack:** Python 3.11、dataclass / pydantic、纯 stdlib、pytest。不引入 river / FTRL / SGD / 任何在线学习算法。

## 命名与定位（brainstorming 共识）
- 本模块**不含学习算法**，是「用 3A 裁判做时间序列稳健淘汰」，准确名为 **Continuous Alpha Pruning（持续淘汰治理）**。
- 真正的在线学习器（FTRL/SGD 类）继续推迟至更后阶段。
- 只减不加：首版**只产 kill/降级提案**，不产增权/调权提案（等 bandit 转正、strategy-weight 面有消费者后再做）。

## brainstorming 决策记录（Q1-Q6）
- Q1=B / Q2=C：范围 = 持续淘汰器 + 只减不加。
- Q3=B：滚动窗口连续 N 次 / 占比 ≥ 阈值判 killed 才触发（N、窗口 config 化）。
- Q4=B / Q5=B：产 `ConfigPatch(dry_run=True)`，新增可选字段 `downgrades: list[str] = []`，`target_file` 指向新 `sigforge_alpha_status.yaml`（暂无消费者，悬空但安全）。
- Q6=A：纯离线批处理，replay/CLI 入口，不接任何在线 pipeline hook。

## 硬约束（每个 Task 必须遵守）
- 不碰冻结区：Execution Truth / OMS Contract / RiskGate / Safety 状态机 / Fill-Outcome / L5。
- 绝不产 TradeIntent；绝不自动改配置（dry_run 默认永不落盘）；绝不自动改 hypothesis status。
- 阈值沿用 spec 4.2（`governance.py` 现有常量），不为淘汰放松；改动须走新 ADR。
- 新增均为纯函数 / dataclass / 可选字段默认值，向后兼容，旧测试零影响。
- Windows / PowerShell：命令用 `;` 串联不用 `&&`；测试用 `python -m pytest`（非 `rtk pytest`）；写文件用 .NET `[System.IO.File]::WriteAllText` + `UTF8Encoding($false)`（无 BOM），CRLF。
- 只在用户明确要求时 commit；只 stage 指定文件（禁止 `git add .`）。

## 基线核查（写计划前已验证）
- `alpha/governance.py::evaluate_gate(card, min_sample_n=200)` 已存在，返回 `GateVerdict(status in {passed,killed,backlog})`——单时点判定，本模块复用它、不改它。
- `layer7_evolution/ledger.py::EvaluationLedger` 支持 `append(kind, ...)` / `by_trace` / `count`，append-only；判定历史用新 `kind="alpha_gate_snapshot"` 写入。
- `layer7_evolution/schema.py::ConfigPatch` 现有字段 `target_file / regime / adjustments / dry_run / message`，**无降级字段**，需追加可选 `downgrades: list[str] = []`（纯追加、默认空、向后兼容）。
- 无独立 Alpha 假设库 status 存储；`hypothesis_id` 只是 scorecard 字段。降级提案 `target_file` 指向新 `sigforge_alpha_status.yaml`（本计划不建消费者）。
- `alpha/report.py::build_alpha_report / report_to_dict / render_text` 已存在，淘汰报告在其外新增独立 render，不改现有函数。
- `alpha/optimizer_run.py` 是既有 run 入口范式（`ConfigPatch` + apply 开关），CLI 参照它。

---

## 文件级修改计划

| 文件 | 责任 | 改动性质 | 冻结区 |
|---|---|---|---|
| `docs/adr/0307-continuous-alpha-pruning.md` | 新 ADR：Phase 4 首版 = 离线持续淘汰器 / 只减不加 / dry_run 提案，落地 ADR-0303 | 新建 ADR | 否 |
| `src/sigforge/layer7_evolution/schema.py` | `ConfigPatch` 追加可选 `downgrades: list[str] = []` | dataclass 加可选字段 | 否 |
| `src/sigforge/layer7_evolution/alpha/pruning.py` | 新建：滚动窗口稳健淘汰核心（纯函数 + dataclass） | 新建 | 否 |
| `src/sigforge/layer7_evolution/alpha/pruning_run.py` | 新建：离线 replay/CLI 入口，从 Ledger 读判定 → 产 ConfigPatch + 报告 | 新建 | 否 |
| `src/sigforge/layer7_evolution/alpha/__init__.py` | 导出淘汰器公共符号 | 追加导出 | 否 |
| `tests/test_alpha_pruning.py` | 滚动窗口确认 / 阈值 / 边界对拍 | 新建测试 | 否 |
| `tests/test_alpha_pruning_run.py` | 离线 replay 端到端 + dry_run ConfigPatch 断言 | 新建测试 | 否 |
| `tests/test_config_patch_downgrades.py` | ConfigPatch 新字段向后兼容对拍 | 新建测试 | 否 |

---

## Task 拆分（subagent-driven，顺序实现，单 feature branch）

### Task 0 — ADR-0307（先立契约）
- 新建 `docs/adr/0307-continuous-alpha-pruning.md`：Status=Accepted，落地 ADR-0303 前置已满足（3A 闭环）。
- 记录决策：离线持续淘汰 / 只减不加 / dry_run 提案 / 默认 OFF / 不碰冻结区 / 沿用 spec 4.2 阈值。
- 记录 Alternatives Rejected：单次快照即判（噪声误杀）、自动改 status（越红线）、首版即上 FTRL（非平稳过拟合）。
- **验收：** ADR 存在、无 BOM、CRLF。

### Task 1 — ConfigPatch 追加 `downgrades` 字段
- `schema.py::ConfigPatch` 加 `downgrades: list[str] = Field(default_factory=list)`。
- 语义：待降级 hypothesis_id 列表；`message` 写人类可读理由；`target_file` 降级提案时置 `sigforge_alpha_status.yaml`。
- **验收：** `tests/test_config_patch_downgrades.py` — 旧构造零参默认空、序列化含新字段、旧字段不变（3 用例）。旧 optimizer 测试全绿。

### Task 2 — pruning.py 淘汰核心（纯函数）
- `GateSnapshot` dataclass：`hypothesis_id / status / created_at`（从 Ledger `alpha_gate_snapshot` 反序列化）。
- `PruningConfig` dataclass：`window / min_kill_count / kill_ratio`（默认 config 化，示例 window=10 / min_kill_count=6 / kill_ratio=0.6）。
- `PruningVerdict` dataclass：`hypothesis_id / should_downgrade / kill_count / sample_in_window / reason`。
- `evaluate_pruning(snapshots_by_hypothesis, config) -> list[PruningVerdict]`：对每个 hypothesis 取窗口内最近 N 条，统计 killed 次数/占比，连续或占比达阈值 → should_downgrade=True。纯函数，不读 IO。
- **验收：** `tests/test_alpha_pruning.py` — 窗口不足→不降级、单次 killed→不降级、连续达标→降级、占比达标→降级、passed 恢复→不降级（≥5 用例，含对拍）。

### Task 3 — pruning_run.py 离线入口
- `load_gate_snapshots(ledger) -> dict[str, list[GateSnapshot]]`：读 `kind="alpha_gate_snapshot"`，按 hypothesis 分组、按时间排序。
- `run_pruning(ledger, config, *, apply=False) -> ConfigPatch`：调 `evaluate_pruning` → 汇总 should_downgrade 的 hypothesis_id → 产 `ConfigPatch(target_file="sigforge_alpha_status.yaml", downgrades=[...], dry_run=not apply, message=理由)`。`apply=False` 默认永不落盘。
- `render_pruning_report(verdicts) -> str`：独立文本报告，不改 `report.py` 现有函数。
- CLI `__main__`：参照 `optimizer_run.py`，默认 dry_run，`--apply` 显式开关（但首版 apply 分支仅写 `sigforge_alpha_status.yaml`，不碰权重/冻结区）。
- **验收：** `tests/test_alpha_pruning_run.py` — 用内存/临时 Ledger 塞入判定序列，端到端产出 `dry_run=True` ConfigPatch，`downgrades` 命中预期 hypothesis，apply=False 不写盘（≥3 用例）。

### Task 4 — 导出 + 收尾
- `alpha/__init__.py` 追加导出 `PruningConfig, PruningVerdict, evaluate_pruning, run_pruning`（`__all__` 字母序）。
- 全量回归 3A + 淘汰新套件；确认 2 个 ops_gate 预存失败与本次无关。
- **验收：** 新套件全绿，导出可 import，旧测试零回归。

---

## commit 拆分建议（feature branch，Batch 风格）
1. `docs(aae): ADR-0307 continuous alpha pruning (Phase 4, dry_run only)`
2. `feat(pruning): ConfigPatch.downgrades optional field (back-compat)`
3. `feat(pruning): rolling-window robust pruning core (pure fn)`
4. `feat(pruning): offline replay run + dry_run ConfigPatch + report`
5. `feat(pruning): export pruning API surface`
最后 `--no-ff` merge：`merge(aae): continuous alpha pruning (Phase 4) - default OFF`。

## 测试计划
- 单元：滚动窗口确认逻辑（窗口不足/单次/连续/占比/恢复）、ConfigPatch 兼容、pruning 纯函数对拍。
- 端到端：临时 Ledger → run_pruning → dry_run ConfigPatch 断言 + 不写盘断言。
- 回归：`python -m pytest tests/test_ic_information_ratio.py tests/test_risk_metrics.py tests/test_walk_forward.py tests/test_alpha_stability.py tests/test_alpha_scorecard.py tests/test_alpha_governance.py tests/test_alpha_pruning.py tests/test_alpha_pruning_run.py tests/test_config_patch_downgrades.py`。
- 预存失败（out-of-scope，不修）：`test_ops_gate.py::test_ops_gate_passing_synthetic_go`、`..._resolves_decay_from_monitor_without_manual_override`（已在 clean master 复现）。

## 禁止事项
- 不写任何在线学习算法（FTRL/SGD/river）。
- 不接在线 pipeline hook。
- 不自动改权重 / 不自动改 hypothesis status / 不 apply 到冻结区。
- 不为凑淘汰放松 spec 4.2 阈值。
- 不建 `sigforge_alpha_status.yaml` 的消费者（悬空提案，等后续阶段）。