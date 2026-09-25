# Wave K Closure — Evidence / Checkpoint

> **Type:** Read-only evidence checkpoint（Wave K authority 接线收口）
> **Date:** 2026-08-11
> **Branch:** `codex/production-alpha-pipeline`
> **Scope:** 仅未提交 Wave K authority 接线；未进入 P0-A；未新增功能；Frozen Zone 零接触

---

## 1. 范围核对

### 未提交源码（Wave K）

- `src/sigforge/layer7_evolution/alpha/authority.py`（untracked，Wave K P1）
- `src/sigforge/layer7_evolution/alpha/authority_comparison.py`（untracked，Wave K P4）
- `src/sigforge/layer7_evolution/alpha/readiness_authority.py`（untracked，Wave K P5）
- `src/sigforge/layer7_evolution/alpha/runtime_factory.py`（M：`evaluate_authority_from_resolved` + 证据提供者）
- `src/sigforge/application/decision_pipeline.py`（M：`run_alpha_gate` 增加 `alpha_authority` 参数 + `authority_edge_bps` 消费）

### 未提交测试（Wave K）

- `tests/test_alpha_authority.py`（纯函数矩阵）
- `tests/test_alpha_authority_binding.py`（E2E binding）
- `tests/test_alpha_authority_comparison.py`
- `tests/test_alpha_authority_readiness.py`
- `tests/test_alpha_gate_authority.py`
- `tests/test_alpha_authority_from_resolved.py`（本次新增：seam 直接覆盖 + fail-closed 矩阵）

### 不在 Wave K 范围（未纳入 commit）

- `docs/ops/native-soak-*.md`（soak 文档更新）
- `docs/superpowers/audits/*`、`docs/superpowers/plans/*`（审计/计划）

---

## 2. 接线闭合检查

| 环节 | 结论 |
| --- | --- |
| factory.py → `evaluate_authority_from_resolved` | 已提交调用；seam 在 runtime_factory（本次收口） |
| runtime_factory → `authority.evaluate_alpha_authority` | 闭合（import 已存在） |
| factory.py → `bind_authority_to_intent` | 仅 ENHANCE_ACTIVE 绑定到 `strategy_source.alpha_authority` |
| factory.py → `run_alpha_gate(..., alpha_authority=...)` | HEAD 签名无该参数 → **HEAD 在交易路径 TypeError**；本次 diff 闭合 |
| HEAD 缺失 `authority.py` | factory 的 authority 块 import 会 ModuleNotFoundError → 本次 untracked 文件补齐 |
| `authority_edge_bps` 消费 | 仅 ENHANCE_ACTIVE + 有效 edge 才替换 gate edge；其余回退 forecast edge（`test_alpha_gate_authority.py` 锁定） |

**结论**：HEAD `f8f9327` 的 Wave K 接线未闭合（缺 authority 模块 + gate 参数）；工作区 diff 使 authority → runtime_factory → decision_pipeline → factory 全链闭合，默认路径（无 provider）行为不变。

---

## 3. 测试结果

### Wave K 核心套件（6 文件 + 新增 seam）

```text
pytest tests/test_alpha_authority.py
      tests/test_alpha_authority_binding.py
      tests/test_alpha_authority_comparison.py
      tests/test_alpha_authority_readiness.py
      tests/test_alpha_gate_authority.py
      tests/test_alpha_authority_from_resolved.py
→ 93 passed, 1 warning (opentelemetry deprecation, 无关)
```

新增 seam 测试（`test_alpha_authority_from_resolved.py`）18 项：dict/object 两种 resolver 输入、registry 缺失 → SHADOW、mode off → NO_ALPHA、ENHANCE_ACTIVE（全绿+批准）、PENDING_APPROVAL、ELIGIBLE、fail-closed 矩阵（edge 缺失 / health 缺失 / decay breach / evidence 缺失 / symbol 不匹配 / regime 不匹配 / samples 不足 → BLOCKED）。

### 扩展相关套件（13 文件）

```text
126 passed, 2 failed
```

2 个失败为 `tests/test_alpha_decision_p0_integration.py`：

- `test_audit_only_writes_audit_and_intent_untouched`
- `test_enhance_adds_metadata_keeps_trade_params`

**根因（已定位，非 Wave K 引入）**：fixture 记录锚定 2026-07-10~21；`ShadowEvaluationPipeline` 使用 30 天窗口（`now=2026-08-11`），窗口内样本 9 < `min_samples=10` → `INSUFFICIENT_EVIDENCE` → decision rejected。**日期炸弹**。

**基线验证**：将 Wave K 两个改动文件 stash 回 HEAD 后重跑 → 同样 2 failed。确认该失败存在于 HEAD，与本次改动无关，属已提交测试的时间敏感问题，按 scope 纪律不顺手修复，留待单独处置。

---

## 4. Diff / Frozen Zone 检查

```text
git diff --check                        → clean
git diff --name-only -- layer5_execution/ binance_env.py secrets/ live_preflight.py
                                        → 空（Frozen Zone 零接触）
git diff --stat                         → 仅 decision_pipeline.py + runtime_factory.py（源码）
                                          + docs/ops/soak 文档（不在 Wave K commit）
```

---

## 5. Commit

独立 commit（仅 Wave K 源码 + 测试）：

```text
feat(alpha): Wave K production alpha authority closure - runtime seam + gate consumer
```

---

## 6. 剩余阻塞项（Wave K 之后）

1. `test_alpha_decision_p0_integration.py` 2 个日期敏感测试（基线失败，待单独修复方案：锚定 now 或冻结窗口）。
2. P0-A 实测 edge（`expected_edge_bps` 仍恒 None）。
3. P0-B 激活：无 profile 开启 `alpha_runtime_enabled`；small_live 无 `alpha_registry.db`；authority 生产调用默认 audit_only（Wave K 只保证 seam 闭合）。
4. 工作区 soak 文档与审计/计划文档仍未提交（按纪律留待用户决定）。
