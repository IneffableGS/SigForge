# SigForge 重构记录（2026-10）

> 本文件合并了重构过程中的三份文档：01 审计、02 方案、03 报告。原始的 01/02 文件见 commit `e8f587d`。
> 分支 `refactor/cleanup`；基线 tag `pre-refactor-baseline` = `a65fcc0`，所有删除的文件都可以从这个 tag 恢复。

## 1. 结论摘要

| 指标 | 重构前 | 重构后 | 变化 |
|---|---|---|---|
| tracked 文件 | 4032 | 2899 | −1133（−28%） |
| `docs/` 文件 | 1564 | 480 | −1084 |
| md 文件 | 1259 | 343 | −916 |
| 根目录条目 | 43 | 25 | −18 |
| src Python LOC | 180,325 | 180,254 | −71 |
| tests Python LOC | 172,509 | 172,776 | +267（新增特征/回归/鉴权测试） |
| frontend ts/tsx LOC | 12,789 | 12,818 | +29（`apiFetch`） |
| Python 核心依赖 | 11 | 11 | −anyio，+numpy |
| Python optional 包 | 35 | 38 | +anthropic（llm），+pytest-xdist、+pytest-timeout（dev） |
| npm 依赖 | 6 + 7 dev | 3 + 7 dev | −clsx、−tailwind-merge、−decimal.js |
| 全量测试 | 8197 passed / 76 failed | 8246 passed / 47 failed | 修好 29 个失败；测试净增 20 个（新增 23、删除 3） |
| governance check | `architecture_boundary` **FAIL** | PASS | 只剩人工闸门 `governance_state` PENDING |
| 模块级 import 循环 | 1 | 0 | |
| lint（ruff F + E9） | 无配置；137 条 | 0 条，已接入 CI | |
| CI 覆盖前端 | 否 | 是（`npm ci` + `tsc` + `vite build`） | |
| Frozen Zone diff | — | 0 | 每个批次都验证 |

所有 git diff 合计：1300 files changed，+2094 / −382,085 行，其中约 368k 行来自删除的过程文档。

**外部行为**：CLI 命令集合（117 个顶层 + 82 个 admin）、OpenAPI 路由表、37 个离线 GET 端点的状态码与响应结构，都与基线逐项一致，由 `tests/characterization` 锁定。只有一处**有意的变更**（已获批准）：`/api/*` 的写请求不带 key 时，现在返回 401。

## 2. 审计结论（阶段 1）

技术栈：Python ≥3.11（`src/sigforge`，hatchling）、FastAPI、pydantic v2、ccxt、pandas、SQLite；React 19 + Vite 6 + Tailwind 4 前端；Windows NSSM/PowerShell 运维脚本、Docker、Freqtrade；治理即代码（`python -m sigforge.governance check`）。

主要发现：

1. **分层名存实亡**。包级双向依赖有 14 对（例如 `layer1_data↔layer7_evolution`、`layer5_execution↔layer7_evolution`、`application↔layer2_*`）。按治理检查的口径（含 lazy import），26 个包构成一个强连通分量。真正的模块级循环只有 `sigforge.cli ↔ sigforge.cli.main` 这一个。
2. **`docs/` 是承重数据**：406 个 docs 文件被 src、测试或脚本按路径读取，很多还按字节哈希（证据 JSON、研究单元 lock、governance 合同）。所以文档不能整目录删除。
3. **Windows 换行导致假失败**：系统级 `core.autocrlf=true`，仓库又没有 `.gitattributes`，151 个证据文件被检出为 CRLF，29 个身份/指纹测试因此失败（Linux CI 上不会）。
4. **真实 bug**：3 处缺 import（NameError）；改名 `sig-forge → sf` 留下的 Dockerfile 和脚本断链；`sf.ps1` 与 `sf.exe` 互相转发导致 `sf serve <参数>` 无限递归。
5. **安全问题**：`/api` 整个前缀被列为 public，kill-switch reset、D7 签发/撤销等写操作都不需要鉴权。
6. **死代码**：src 中有 98 个模块没有任何 src 内的 importer，其中 74 个只被测试引用（约 1.1 万行，多为尚未接线的路线图能力），完全无引用的极少。
7. **重复实现**：max drawdown 6 份、Sharpe 3 份、两套通知出口、两套风控规则引擎、多个 regime 引擎、两个 UI。
8. **风格与工具**：没有任何 lint 配置；14 个文件带 UTF-8 BOM；根目录堆了 12 份报告类 md；有一个没有 `package.json` 的孤儿 `package-lock.json`；新旧两个 docker-compose 文件并存。

## 3. 方案与决策（阶段 2）

**目标架构：保留现有包结构，修正依赖方向，清理冗余，不做大规模重新分层。** 理由：

- 源码 18 万行、测试 8300 个；
- 大部分反向依赖边穿过 Frozen Zone（`layer5_execution`），而它必须零 diff；
- layer 的命名被 45 个 ADR、知识库、治理检查和大量测试引用。

全面重排的风险远大于收益。

```mermaid
graph TD
  subgraph Interfaces["接口层"]
    cli["cli (sf)"]
    api["api (FastAPI + /api bridge)"]
    fe["frontend (React/Vite)"]
    tui
    workflow
  end
  App["application（组合根 factory.py + 用例）"]
  subgraph Domain["领域层"]
    l1[layer1_data] --> l2[layer2_*] --> l4[layer4_decision]
    l7[layer7_evolution]
    l5["layer5_execution 🔒"]
  end
  subgraph Foundation["基础层"]
    contracts
    core
    persistence
  end
  fe -- "HTTP /api/*（写需 key）" --> api
  cli --> App
  api --> App
  tui --> App
  workflow --> App
  App --> Domain
  Domain --> Foundation
  App --> Foundation
  governance["governance（CI）"] -. 检查 .-> App
  governance -. 检查 .-> Domain
```

依赖规则：接口 → application → 领域 → 基础；`contracts` 不 import 任何 `layer*`（BLOCK）；不新增反向边。

人工决策记录（2026-10-20）：

| # | 事项 | 决定 |
|---|---|---|
| 1 | `docs/audits/` 中未被引用的 502 个文件 | 全部删除 |
| 2 | 已知 bug | 修复，每处配回归测试 |
| 3 | `/api/*` 写操作无鉴权 | 本次修复（B9） |
| 4 | 约 70 个只被测试引用的模块 | 不删，列为后续 |
| 5 | `/ui/react` 返回 404、前端与 bridge 字段不匹配 | 列为后续 |

## 4. 执行记录（阶段 3）

每个批次的验证（脚本化，结果全部记录）：

- 全量 pytest（xdist 8 进程）：失败集合必须是允许集合的子集；xdist 下的新失败会自动串行复跑，只有串行仍失败才算回归。
- `python -m sigforge.governance check`。
- Frozen Zone 与基线逐路径 diff，必须为 0。
- 涉及前端的批次再跑 `npm run build`。

| 批次 | commit | 内容 | 验证结果 |
|---|---|---|---|
| B0 | `31cdc4e` | 特征测试：CLI 命令集、OpenAPI 路由 + mount、37 个离线 GET 端点（带 key / 不带 key 的状态码与结构）、docs 引用守卫 | 8201 passed，76 failed 与基线一致 |
| — | `e8f587d` | 01 审计 / 02 方案 | — |
| B1 | `56100c6` | 删根目录报告、孤儿 lock、废弃 compose、`.cursor*`、`.rtk`、`.superpowers`；`.gitattributes` 固定证据文件字节；`.gitignore` 补全 | 失败 76 → 49（换行问题修复） |
| B2 | `2024f41` | 删 1087 个过程文档；`CONTEXT.md` → `docs/glossary.md` | 守卫测试抓到 6 个脚本输出路径，确认是输出后加入允许清单；10 个 xdist worker 崩溃，串行复跑全部通过 |
| B3 | `294b59c` | `PRODUCTION_CONSERVATIVE_TCA_BPS` 下沉到 `contracts/production_costs.py`；`sigforge.cli` 改为惰性导出 `main` | `architecture_boundary` 恢复 PASS；模块级循环归零；RuntimeWarning 消失 |
| B4 | `a57794c` | 依赖声明对齐：−anyio、+numpy、llm +anthropic；前端 −3 个包 | governance、前端 build、相关测试通过（不涉及运行时代码） |
| B7 | `e7cd27c` | 3 处 NameError、`sf.ps1` 递归、Dockerfile 与 20 个脚本中的 `sig-forge` | 先写回归测试确认失败，再修复；全量通过；实测 `sf serve --port … --no-watch` 4 秒就绪 |
| B5 | `9310cd4` | ruff 基线（排除 Frozen Zone）+ CI `lint`/`frontend` job；修复约 120 条 pyflakes 告警；去除 BOM | ruff 0 条；全量通过 |
| B6 | `e733bcf` | 删 4 个死模块（`foundation_provenance_resolver`、`rl/placeholder`、`plugins/catalog`、`layer1_data/providers`）及其测试；前端未用 import | 全量与前端 build 通过 |
| B9 | `b8b4d88` | `/api` 只对 GET/HEAD/OPTIONS 公开；前端 `apiFetch` 带 `VITE_SIGFORGE_API_KEY` | 先写 16 个测试（12 个确认失败），再修复；全量与前端 build 通过 |
| 收尾 | `6c20aa8` | `/init` 生成 CLAUDE.md 后精简；AGENTS.md 只做引用；更新 README；dev 依赖补上 xdist/timeout | governance 与特征测试通过 |

执行中偏离方案的地方：

- **执行顺序**：B7 提前到 B5 之前，这样 B5 提交时 lint 就能是 0 条（那 3 个 NameError 本身就是 F821）。
- **B6 少删两个模块**：`legacy_alpha_evidence_adapter` 是旧证据的无损迁移路径；`production_simulation/chain.py` 是尚未接线的模拟能力，与前端 `/api/simulation/run`（当前 501）对应。两者都按决策 4 的口径保留。
- **前端 legacy tab 归一化保留**：审计时认为它是死代码，复核发现 `Header.tsx` 仍然会调用 `setActiveTab('execution')`。
- **`cryptography` 没有加进 dev 依赖**：它是 ccxt 自己的依赖，之前那个 venv 只是安装残缺。
- **提交归属问题**：`.claude/CLAUDE.md` 的删除在 `git rm` 后留在暂存区，被一起提交进了 B9（`b8b4d88`），而不是收尾 commit。内容正确，只是归属不对；按项目合同不改写历史。
- **lint 修复方式**：交给一个在独立 git worktree 中工作的子代理并行完成。我逐行审查了 patch，额外删除 3 处它留下的无副作用空语句，再把 patch 应用到主分支。

## 5. 删除了什么

| 类别 | 内容 | 数量 |
|---|---|---|
| 根目录 | `ARCHITECTURE_*`、`SigForge_*`（4 份）、`NautilusTrader-*`、`TradingAgents-zh`、`HANDOFF-native-soak`、`_PUSH_INSTRUCTIONS_3C`、`global-packages.txt`、`package-lock.json`、`docker-compose.yaml`、`.cursorrules` | 16 |
| 工具残留 | `.cursor/`、`.rtk/`、`.superpowers/`（39）、`.claude/CLAUDE.md` | 42 |
| `docs/audits/` | 未被引用部分（296 md、186 json、19 py、1 txt） | 502 |
| `docs/planning/`、`docs/superpowers/`（保留 4 个 spec）、`docs/implementation/`（保留 1 个） | 计划、spec、执行日志 | 390 |
| `docs/system-reconstruction/`、`docs/hardening/`、`docs/audit/` 未被引用部分 | 过程报告 | 160 |
| `docs/architecture/`（保留 15 个规格）、`docs/ops/` 日志、roadmap/plans/plugins 等 | 计划与日志 | 35 |
| src 模块 | 4 个模块（含 `layer1_data/providers` 包）及 3 个对应测试 | 6 + 3 |
| npm 依赖 | clsx、tailwind-merge、decimal.js | 3 |
| Python 依赖 | anyio（核心依赖，httpx 仍会间接安装） | 1 |

保留下来的历史文档里，有 175 处链接指向已删文件（其中 53 处在 `docs/governance/CHANGE-LEDGER.md`）。按"历史记录不可变"原则，这些链接不修改，统一以 tag `pre-refactor-baseline` 为准。

## 6. 架构变化

- `contracts` 不再依赖 `layer7_evolution`（新建 `contracts/production_costs.py`，`production_contract` 做 re-export，所有 import 路径不变）。
- `sigforge.cli` 包不再急切导入 `cli.main`：`python -m sigforge.cli.main` 不再双重执行，`from sigforge.cli import main` 仍然得到函数。
- `api/auth.py`：公开前缀分为两类，"完全公开"与"只对读请求公开（`/api`）"。
- 前端所有后端调用统一走 `utils/api.ts` 的 `apiFetch()`。
- `.gitattributes`：`docs/**`、`config/**`、fixtures、golden、`*.json(l)` 设为 `-text`，跨平台字节一致。
- 治理文件只剩 `CLAUDE.md`（唯一事实来源）和 `AGENTS.md`（只做引用）。
- CI 新增 `lint`、`frontend` 两个 job。
- 新增 `tests/characterization/` 与 `scripts/dev/regen_characterization_golden.py`。

## 7. 遗留问题与建议

按建议优先级排序：

1. **44 个既有真实测试失败**（附录 A，除去其中 3 个与本机环境相关的）。成因主要有三类：
   - `build_canonical_research_run()` 新增了 2 个必填参数，12 个测试没有跟上；
   - `DECISION_ID_TAMPERED` / `AUTHORITY_EVIDENCE_BINDING_MISSING`；
   - `l2_*` 引用不可变性测试。

   需要对照合同判断"该改测试还是该改实现"，不能为了变绿去改门禁。
2. **`governance_state` PENDING**：P5 连续性链缺 2026-08-31 至 09-03 四天，需要人工批准一条新的 day-0 链。
3. **前端与 bridge 的契约不一致**：
   - `fundingRates`/`rates`、`futuresStatus`、`tickers` 的类型对不上；
   - `GET /api/models/experiments` 返回 405；
   - `/api/decision/pipeline/analyze`、`/api/models/benchmark/*` 不存在；
   - Vite 没有代理 `/scan`；
   - `/api/governance/status` 硬编码 `kill_switch_active: False`。

   建议给 bridge 加 response model，前端从同一份 schema 生成类型。
4. **`/ui/react` 返回 404**：`/ui` 的挂载先于 `/ui/react`，而且 build 引用的 `/assets/*` 没有人提供。要么修好挂载顺序并设置 Vite `base`，要么明确只支持 Vite dev server。
5. **约 70 个只被测试引用的模块**（约 1.1 万行，含 `production_simulation/chain.py`）：逐个决定接线还是删除。优先处理 `chain.py` ↔ `/api/simulation/run`。
6. **重复实现收敛**（drawdown/Sharpe/RSI/sizing/regime/通知出口）：先为每组写数值等价测试，再合并到单一原语。
7. **14 对包级双向依赖**：把高层被依赖的类型下沉到 `contracts`，并把 `architecture_boundary` 规则扩展到更多方向（当前只禁止 4 类边）。
8. **超大文件**：`cli/admin_alpha_commands.py`（2922 行）、`application/factory.py`（2000 行）、`frontend/src/context/SigForgeContext.tsx`（1685 行）、`ExecutionPanel.tsx`（1467 行）。另有约 80 个 admin 命令的顶层别名，可以设定弃用期后移除。
9. **lint 下一步**：逐步打开 F401（需要先处理 re-export，用 `__all__` 显式声明）和 B 类规则；scripts 也纳入 lint。目前已知 `scripts/research/rg05_v2_execute.py` 有语法错误，`scripts/binance_official_bookticker_audit.py` 有 F823。
10. **测试套件性能**：约 12 个 `analyze` 路径的测试在离线环境下各要等 90–140 秒外网超时；xdist 下偶发 worker 崩溃。建议在测试 fixture 中统一禁用外部网络。
11. **安装**：Windows ARM64 上 ccxt 新版依赖的 `zlib-ng`、`pyarrow`、`cryptography` 没有 wheel，`pip install -e .[...]` 会失败。可以用 `uv` 加锁文件来固定可安装版本。

---

## 附录 A：重构后的允许失败集合（47）

均为重构前就存在的失败：44 个既有真实失败，加上 `test_binance_env` / `test_futures_preflight` / `test_wave2a`（读取本机 `.env` 或本地数据）。网络偶发失败：`tests/test_slice_a_canonical_entry.py::test_f_real_data_smoke`（访问 `fapi.binance.com` 超时）。

```
tests/test_alpha_evaluation.py::test_window_filtering
tests/test_alpha_validation_pipeline.py::test_outcome_records_feed_alpha_decision_and_bandit
tests/test_binance_env.py::test_mainnet_provider_supports_legacy_source
tests/test_core_convergence_remediation.py::test_offline_foundation_chain_resolves_back_to_research
tests/test_decision_ledger.py::test_trade_decision_projection_links_prediction_intent_and_order
tests/test_experiment0_cli.py::test_proposal_and_real_execution_are_distinct_gates
tests/test_experiment0_cli.py::test_real_execution_commands_fail_closed
tests/test_experiment0_cli.py::test_real_execution_gate_is_off
tests/test_experiment0_cli.py::test_real_gate_blocks_real_commands_without_enablement
tests/test_experiment0_generic_confirm_block.py::test_generic_confirm_still_proceeds_when_no_intent_is_resolvable
tests/test_futures_preflight.py::test_offline_preflight_is_fail_closed_everywhere
tests/test_hourly_research_cycle.py::test_certified_version_produces_decision_and_intent
tests/test_hourly_research_cycle.py::test_certified_version_without_evidence_fails_closed
tests/test_hourly_research_cycle.py::test_cycle_agrees_with_sanctioned_resolver
tests/test_hourly_research_cycle.py::test_recertification_is_definitional_not_hourly
tests/test_hourly_research_cycle.py::test_stale_or_gapped_window_fails_closed_without_intent
tests/test_hourly_research_cycle.py::test_uncertified_or_mismatched_bindings_are_refused
tests/test_l2_canonical_entry.py::test_a_different_requirement_is_refused
tests/test_l2_canonical_entry.py::test_a_path_cannot_substitute_for_an_admission
tests/test_l2_canonical_entry.py::test_an_ineligible_admission_is_refused
tests/test_l2_canonical_entry.py::test_byte_identity_is_verified_before_persistence
tests/test_l2_canonical_entry.py::test_canonical_entry_requires_an_admission
tests/test_l2_canonical_entry.py::test_canonical_run_carries_the_bundle_and_keeps_its_identity
tests/test_l2_canonical_entry.py::test_dataset_identity_mismatch_is_refused_and_leaves_no_artifact
tests/test_l2_reference_immutability.py::test_canonical_run_classification_and_verification
tests/test_l2_reference_immutability.py::test_dataset_identity_conflict_is_detected
tests/test_l2_reference_immutability.py::test_legacy_run_is_unbound_and_never_canonical_consumable
tests/test_l2_reference_immutability.py::test_requirement_drift_on_the_admission_is_detected
tests/test_l2_reference_immutability.py::test_requirement_drift_on_the_unit_requirement_is_detected
tests/test_l2_reference_immutability.py::test_unresolved_admission_fails_closed
tests/test_l2_reference_immutability.py::test_verification_is_read_only
tests/test_live_startup_truth_risk.py::test_cmd_trade_live_ensure_before_trade
tests/test_m06_production_strategy_authority.py::test_m06_expired_authority_cannot_authorize
tests/test_m06_production_strategy_authority.py::test_m06_revoked_authority_cannot_authorize
tests/test_m06_production_strategy_authority.py::test_m06_valid_authority_grant
tests/test_m06_production_strategy_authority.py::test_m06_valid_path_b_end_to_end
tests/test_m06_production_strategy_authority.py::test_m18a_full_pass_allows_authority
tests/test_p5_continuity.py::test_init_anchors_chain_on_real_evidence
tests/test_phase13_accumulate.py::test_e2e_excludes_unfinished_bar
tests/test_production_evidence_wiring.py::test_provider_feeds_certified_first_order_candidate
tests/test_production_evidence_wiring.py::test_provider_low_ci_returns_uncertified
tests/test_production_evidence_wiring.py::test_provider_returns_certified_evidence
tests/test_vs02b_real_research_foundation.py::test_n5_tampered_artifact_fails
tests/test_vs02b_real_research_foundation.py::test_t2_replay_and_run_from_real_data
tests/test_vs02b_real_research_foundation.py::test_t8_qualification_insufficient_honest
tests/test_vs02c_claim_plane.py::test_t4_verdict_to_qualification
tests/test_wave2a.py::test_load_panel_bars_real
```

## 附录 B：承重 docs 的判定方法

1. 机械扫描 src/tests/scripts/tools/config/CI 中的 `docs/...` 字面量、`ROOT / "docs" / ...` 拼接和 glob；
2. 把目录级读取替换为代码实际使用的 glob，例如 `measurement_qualification_store` 只 `rglob("measurement_qualification_result.json")`，`phase6_gate` 只 glob `Phase*`；
3. `docs/research`、`docs/governance` 被测试按目录读取，因此整体保留；
4. 删除后由 `tests/characterization/test_docs_references.py` 持续守护。
