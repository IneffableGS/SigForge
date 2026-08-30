# C2 — Governance-as-Code Design（Phase E1）

* 日期：2026-08-30
* 版本：v0.2（DRAFT）
* 状态：**DRAFT（等待人工 review / approval）**
* 基线：`master` @ `46c1a29`（CI 全绿；P5 独立时间轨；Frozen Zone 未触碰）
* 范围：Phase E1 首个 Major Engineering Capability — C2 Governance-as-Code
* 上游：`docs/superpowers/specs/2026-08-30-sigforge-global-execution-map.md`、
  `2026-08-29-sigforge-master-execution-guide.md`（APPROVED）、
  `2026-08-30-sigforge-current-technical-direction-v2.md`
* 合规：本设计文档不修改 production code / Frozen Zone；不 commit / push。
  实施仅在 design 获批后，按 writing-plans → TDD 流程进行。

---

## Amendment Log

* **v0.2（2026-08-30）**：吸收 review 的 5 项必须修正 + 1 项建议 —
  A1. exception 闭环（severity downgrade / Frozen allowlist / baseline 更新
  必须携带 approved_id / reason / approved_at / approver，C2 不得自行制造或
  批准 exception）；
  A2. Frozen guard 覆盖完整 repository-state mutation（staged / unstaged /
  untracked / rename / delete），不依赖单一 `git diff`；
  A3. aggregate verdict 三态（PASS / FAIL / PENDING）与 exit code 分离；
  合法 PENDING 可 exit 0，但 evidence/stdout 不得伪装成 PASS；未声明 pending
  条件的 check 返回 PENDING ⇒ exit 2；
  A4. coverage 边界收窄：C2 只验证 coverage gate / 配置契约，不重复执行
  pytest / coverage；collection 与 seam 测试归测试套件；
  A5. architecture baseline 允许"存量 WARN、新增 BLOCK"，但 baseline 不得被
  check 自动扩张或静默更新；baseline 更新必须显式 Human Gate；
  A6. 新增 Governance Contract（§15）：每个 check 的 severity / required
  inputs / PENDING 条件 / exit 语义 / exception 与 Human Gate 要求，
  并明确 **Cannot Manufacture Authority**。

  保留不变：总体架构（方案 C：library + CLI + CI 三层）、C2 / Human Gate
  边界、P5 verifier 独立性（C2 只读不执行）、E1.1–E1.6 rollout。

---

## 0. 设计输入（只读核验证据）

| 事实 | 证据 |
| --- | --- |
| CI 仅 1 个 workflow（5 jobs）；live-mvp-hard-gate 只跑 T0+T1+T3 | `.github/workflows/ci.yml` |
| `pyproject` `fail_under = 75`，但 CI test job 未传 `--cov-fail-under` | `pyproject.toml` + `ci.yml` |
| settings 34 个 v0/v1 旗标；24 个在交易/根配置启用，10 个全库未启用 | `settings.py` + 8-12 对账 |
| `contracts` 反向依赖 layer1/2/3/7（"零外链"被违反） | contracts/ 下 import 扫描 |
| `scripts/_m0_dep_scan.py` 已含 EDGES/CYCLES/PLANE_VIOLATIONS/BROKER_HITS，未入 CI | 脚本本体 + ci.yml |
| P5 verifier 为独立脚本（读 state+日检 JSON，重算 7 日链，写 verify_report.json，exit 0/1），无单元测试 | `docs/audits/2026-08-28-p5-continuity/verifier.py` |
| `certification_decision.json` 已含 16 项 evidence_chain_recheck + decision_tree + final_state | `docs/audits/2026-08-27-h-xsec-official-evidence/` |
| `CERTIFIED_CANDIDATE` 无单一机器状态文件；以 trade_service fail-closed 表达 | `trade_service.py` + `candidate_lifecycle.py` |
| `evaluate_authority_from_resolved` 已有 8+ 测试（8-12"无覆盖"结论已过时） | `tests/test_alpha_authority_from_resolved.py` |
| 认证阈值：`PRODUCTION_MIN_EDGE_BPS = 22.0`、`min_samples = 50` | `production_contract.py` + `research_evaluation.py` |
| profile 安全语义：small_live `force_open=false`/`auto_confirm_modes=[]`；soak_demo `force_open=true`/`auto_confirm_modes=[]` | `config/small_live/sigforge.yaml` + `config/soak_demo/sigforge.yaml` |
| 本地收集：4,848 个测试可收集，2 个文件因 .venv 缺 zstandard 报错（CI 已声明依赖） | 本地 pytest collect + pyproject dev |

---

## 1. C2 的真实边界（7 个问题）

### 1.1 Governance-as-Code 负责什么

负责**可机器判定的事实、不变量与证据一致性的验证**，并产生确定性的 verdict
与 evidence artifact：

1. Frozen Zone 完整性（白名单外不得出现冻结路径的任何 repository-state
   mutation：staged / unstaged / untracked / rename / delete）；
2. 安全边界（下单/broker 调用不得出现在认知/控制层；live 安全旗标不变量）；
3. 架构边界（平面依赖、SCC、contracts 零外链的"新增违规阻断、存量入台账"）；
4. 治理状态一致性（P5 / Post-P5 Readiness / certification artifact /
   candidate 派生关系的机器可验证部分）；
5. 证据 artifact 完整性（schema、内部自洽、与底层数据一致）；
6. 认证阈值不变量（22bps / 50 samples 常量未被无授权修改）；
7. coverage 与测试收集门面（防回归）。

C2 的产出是 **PASS / FAIL / PENDING + findings + evidence JSON**。
它不产生任何授权，不写任何提交型治理证据（docs/audits 只读），不做自动修复。

### 1.2 什么必须仍然属于 Human Gate

最终授权类决策**永远不属于 C2**：

- Production Readiness Decision（P5 通过后的就绪判定）；
- 新 Research Unit Admission（Proposal→Feasibility→Contract→Gate）；
- Certification 判定（是否将证据确认为 `CERTIFIED_CANDIDATE` 并进入 Handoff）；
- Live Authorization（真实交易 / live drill / sanctioned execution）；
- Frozen Zone 语义变更或冻结路径修改；
- Gate 阈值调整（22bps / 50 samples / CI 标准本身）；
- push / PR 到 master。

C2 可以为以上决策**提供 evidence 摘要**（"机器已验证 X、未验证 Y"），
但**绝不允许把 CI 通过解释为授权**。Human Gate 是最终节点，不是流程装饰。

### 1.3 哪些治理规则应该机器强制（BLOCK）

| 规则 | 强制方式 |
| --- | --- |
| Frozen Zone 完整性 | 冻结路径出现**任何** repository-state mutation（staged / unstaged / untracked / rename / delete）→ FAIL（除非 allowlist 中存在 Human Gate 批准的 approved_id） |
| 认证阈值常量被改 | `PRODUCTION_MIN_EDGE_BPS`/`min_samples` 与 config 期望值不一致 → FAIL |
| live 安全旗标意外打开 | `auto_confirm_modes` 含 live、live profile `force_open=true`、`LIVE_MVP_EXECUTION_FLAGS` 默认非 off → FAIL |
| 下单/broker 调用越界 | 认知/控制层出现 order API / exchange 调用（白名单外）→ FAIL |
| 架构新增违规 | 出现 allowlist 之外的新平面依赖边 / contracts 新外链 → FAIL |
| 治理状态不一致 | P5 state 自洽性、readiness verdict 派生、cert artifact 内部矛盾 → FAIL |
| coverage gate 配置契约 | pyproject `fail_under=75` 存在、CI test job 带 `--cov-fail-under=75`；C2 **不重复执行 pytest / coverage**（测量归 test job） |
| 测试收集错误 | pytest 收集 error 即 CI 失败（已天然成立，C2 显式化） |

### 1.4 哪些规则只产生 warning / evidence（不阻塞 CI）

- 架构**存量**违规台账（contracts 反向依赖、CLI→L5 授权路径、SCC 当前环数）；
- SCC / LOC / alpha sprawl 趋势指标；
- dead code 候选报告（vulture 输出）；
- 文档漂移索引（doc 声明 vs 代码事实的差异清单）；
- candidate 双 DTO、通知栈 3 套等已知债务的跟踪指标；
- coverage 趋势（高于 75 的百分比漂移，不 fail）。

以上进入 evidence artifact / dashboard，供 Human Review 使用。

### 1.5 P5 verifier 与 C2 的边界

- **P5 verifier 是领域特定 verifier**（重读 state + 日检证据，重算 7 日链，
  产出 `verify_report.json`，exit 0/1）。它保持独立，继续由 P5 时间轨驱动。
- **C2 不执行 P5 verifier**（verifier 会向 `docs/audits/...` 写入
  `verify_report.json`，在 CI 中会产生脏树）。C2 只做**只读一致性校验**：
  `p5_continuity_state.json` 的 status/qualifying/pending/missing/day0 锚定
  是否自洽、是否与上次基线一致。
- **C2 提供 verifier 协议**（check_id/severity/inputs/outputs/exit code 约定），
  未来新 verifier（如 Post-P5 Readiness verifier）按同一协议实现，
  由 C2 runner 统一托管/聚合；P5 verifier 是否迁移进框架是可选项（需单独批准）。

### 1.6 Frozen Zone guard 与 ordinary architecture guard 的边界

| 维度 | Frozen Zone guard | Ordinary architecture guard |
| --- | --- | --- |
| 对象 | L5 语义文件 + 凭据 + preflight + 交易 profile | 包依赖/平面/SCC/import 规则 |
| 输入 | 完整 repo-state（staged / unstaged / untracked / rename / delete）+ 冻结路径清单 + 批准清单 | AST/import 扫描 + allowlist |
| 允许例外 | 仅 Human Gate 批准的变更（带 approved id） | 工程维护的 baseline 台账，随重构收敛 |
| 违规后果 | 直接 FAIL（block），无自动修复 | 新增违规 FAIL；存量违规 WARN |
| 修改权限 | allowlist 修改必须人工批准并记录 | allowlist 修改走 PR review |

关键区别：**Frozen guard 的例外必须可追溯到 Human Gate；architecture guard
的例外是可管理的工程债**。两者在 C2 中是不同的 check 族，不允许互相覆盖。

**Frozen guard 的 repo-state 覆盖（A2）**：guard 不得只依赖 `git diff`。
以 `git status --porcelain=v1 -z`（或 v2）枚举全部变更类别：

- ` M` / `M ` / `MM` — unstaged / staged / 双态修改；
- `A ` / `D ` — 新增 / 删除（删除同样是 mutation，必须阻断，除非批准）；
- `R ` / `C ` — rename / copy（含跨路径 rename 进冻结目录：源路径非冻结、
  目标路径冻结 ⇒ 视为违规；rename 出冻结目录同样记录）；
- `??` — untracked 文件出现在冻结路径下（如 `layer5_execution/**` 新文件）
  ⇒ 阻断；
- `!!`（gitignore 命中）— 冻结路径下的被忽略产物（如 `__pycache__`）只报
  WARN，不阻断；guard 用 `git check-ignore` 判定，避免噪音。

guard 还校验：冻结文件 staged 与 unstaged 的叠加状态（`MM`）按违规处理；
repo 非 git 仓库或 git 不可用 ⇒ exit 2（fail-closed）。C2 只读枚举，
不修改任何索引/工作树。

### 1.7 certification threshold / candidate state 哪些可机器验证

**机器可验证**：
- 阈值常量未被篡改（22bps / 50 samples / CI 区间语义）；
- `certification_decision.json` schema 完整、`final_state` 可由
  `decision_tree` 结果推导一致；
- `evidence_chain_recheck` 16 项内部自洽（如 sample_count≥50、ci_low≥22
  与嵌入指标一致）；
- `certified_candidate=true` ⇒ `evidence_chain_recheck.all_pass=true` 且
  `final_state` 为 CERTIFIED；
- `execution_blocked` 与 `final_state` 派生一致；
- `CERTIFIED_CANDIDATE` 存在性（仓库中是否有 certified artifact）可枚举。

**必须保持人工决定**：
- 是否把某 artifact 认定为 `CERTIFIED_CANDIDATE` 并授权进入 M4/R4-R7；
- 阈值本身是否调整（调整 = Human Gate + 全链重新验证）；
- `NO_CERTIFIED_CANDIDATE` 状态是否被接受为合法（机器只报告 NONE）。

---

## 2. B01 / B03 / B12 模块边界审查

**结论：不独立实现，全部并入 C2 作为 check 族 / 测试策略。**

| 原 backlog 项 | 归属 | 理由 |
| --- | --- | --- |
| B01 coverage + collection hygiene | C2 → CoverageEnforcementCheck + CI 改造 | coverage fail-under 是 CI 门面；"本地 venv 缺 zstandard"属环境维护，不进 C2（记录为独立 housekeeping） |
| B03 critical seam fail-closed tests | C2 → testing strategy + tests/governance/ 套件 | 不是"新 check"，是"每个 check 的 TDD + 关键 seam 补测"（P5 verifier 无测试、execution_gap/paper_live_gap/CandidateFirstOrderPreflight 无覆盖） |
| B12 architecture boundary guards | C2 → ArchitectureBoundaryCheck | `_m0_dep_scan.py` 已实现大部分扫描逻辑，C2 将其声明化、入 CI、加 allowlist 语义 |

**C2 组件树**：

```text
C2 Governance-as-Code
├── runner（统一执行 + 聚合 verdict + evidence 落盘 + exit code）
├── checks/
│   ├── frozen_zone_integrity      # BLOCK
│   ├── security_boundary          # BLOCK（order/broker/live 旗标）
│   ├── architecture_boundary      # BLOCK(新违规) + WARN(存量)
│   ├── governance_state           # BLOCK（P5/readiness/cert/candidate 一致性）
│   ├── config_invariant           # BLOCK（阈值常量、profile 安全语义）
│   └── coverage_enforcement       # BLOCK（fail-under 门面）
├── evidence/（artifact writer）
├── cli（薄壳；独立模块 CLI，首版不并入主 CLI）
├── config/governance.yaml（allowlist / severity / 阈值）
└── tests/governance/（pytest 套件，含 seam 补测）
```

---

## 3. 方案比较

| 维度 | A. 单一 runner + CI job | B. 多个独立脚本 + 聚合 | C. library + CLI + CI 三层 |
| --- | --- | --- | --- |
| Correctness | 单入口、顺序确定；但 check 间故障互相污染 | 独立隔离；聚合逻辑重复 | 纯函数 check + runner 聚合，最易证明 |
| Maintainability | 一个巨型 runner 会变成第二个 factory.py | 样板重复（arg/evidence/exit） | check 注册表静态声明，DRY |
| CI complexity | 最低 | 中（每脚本一个 step） | 低（CI 只调 CLI 一行） |
| False positive 控制 | 靠代码分支，难审计 | 各脚本自定，不一致 | severity/allowlist 集中在 config，可 review |
| Local reproducibility | 好 | 好 | 最好（同源 CLI = CI 同源） |
| Future C1 compatibility | 低（C1 需新 check 时改 runner） | 中 | 高（C1 只新增 check + allowlist，runner 不变） |

**推荐：方案 C（轻量三层）**。checks 是纯函数（输入 repo context，输出
`CheckResult`），runner 只做注册/排序/聚合/落盘，CLI 是薄壳，CI 只调用 CLI。
不引入插件系统；注册表是静态 dict。理由：C1（Execution Spine Consolidation）
未来需要同一套"check → verdict → evidence"结构做旗标一致性审计，C 的复用面
最大；纯函数保证确定性与可测性；抽象成本仅为一个 dataclass + 注册表。

---

## 4. Problem / Goals / Non-goals

### Problem

治理规则散落在文档（Master Guide / CTD / Execution Map）、脚本
（`_m0_dep_scan.py`、exit-gate、P5 verifier）与测试中，没有统一、
可复现、可审计的机器强制面；CI 只强制 T0/T1/T3 子集与依赖安全，
不强制 Frozen Zone 完整性、认证阈值不变量、架构边界与治理状态一致性。
结果是"文档规定了流程，机器不验证"。

### Goals

1. 建立统一 Governance Runner：本地 CLI 与 CI 同源、确定性输出、明确 exit code。
2. BLOCK 级机器强制：Frozen Zone 完整性（全 repo-state）、安全边界、架构新违规、治理状态
   一致性、阈值不变量、coverage fail-under。
3. WARN 级 evidence：存量债务/趋势报告，供 Human Review。
4. 每个 check 有测试（TDD）；关键 seam（P5 verifier、artifact 校验、
   未覆盖 seam）补测。
5. 为 C1 提供可复用的 check/allowlist/evidence 模型。

### Non-goals

- 不实现任何 Human Gate 的自动化授权（CI 绿 ≠ 授权）。
- 不修改 Frozen Zone 语义；不移动/重写 P5 verifier。
- 不做自动修复（auto-fix）与自动提交。
- 不做远程治理服务 / 多仓库聚合 / SaaS。
- 不重写 gitleaks / pip-audit（CI 已有，避免重复）。
- 不在首版引入插件系统、并行执行或网络依赖。

---

## 5. Architecture

```text
┌─ 输入（只读）─────────────────────────────────────────────┐
│ repo（HEAD sha + 完整 repo-state：staged/unstaged/untracked/│
│       rename/delete）                                      │
│ config/governance.yaml（allowlist/severity/阈值）         │
│ docs/audits/** 治理证据（P5 state、readiness、cert）       │
│ src/ 源码（AST 扫描，不 import Frozen 模块）               │
└────────────────────────────┬──────────────────────────────┘
                             ▼
┌─ governance runner ───────────────────────────────────────┐
│ registry（静态 check 注册表）→ 按 check_id 排序 → 顺序执行   │
│ 每个 check: run(ctx) -> CheckResult（纯函数，无网络）       │
│ 聚合: GovernanceReport（per-check verdict + 总 verdict）    │
└────────────────────────────┬──────────────────────────────┘
                             ▼
┌─ 输出 ────────────────────────────────────────────────────┐
│ stdout: text / json summary                                │
│ evidence: .scratch/governance/<run_id>/<check_id>.json     │
│          + summary.json（gitignored；CI 以 artifact 上传）  │
│ exit code: 0 PASS/PENDING / 1 BLOCK-FAIL / 2 runner-error   │
│            / 3 required-input-missing（fail-closed）       │
└────────────────────────────────────────────────────────────┘
```

**依赖纪律**：`sigforge/governance` 是 Cross-cutting 只读包；不 import
`layer5_execution` / `layer7_evolution` 等业务包（阈值用 AST 读源码比对，
不 import 常量），保证自身不产生架构边、可在任何环境确定性运行。
**exception 纪律**：C2 不得自行制造、生成或批准任何 exception（severity
downgrade / Frozen allowlist / baseline 条目）；所有 exception 只能由 Human
Gate 产出、写入 `config/governance.yaml`，并经 C2 schema 校验（approved_id /
reason / approved_at / approver 缺一即 exit 2）。

---

## 6. Components

| 组件 | 职责 | 关键接口 |
| --- | --- | --- |
| `governance/model.py` | `CheckResult` / `Finding` / `GovernanceReport` / `Verdict` | dataclass；`verdict ∈ {PASS, FAIL, PENDING}`；`severity ∈ {BLOCK, WARN}` |
| `governance/context.py` | `RepoContext`（root/config_dir/data_dir/head_sha/repo_state/evidence_dir） | 只读 Path + git 命令（`git status --porcelain=v1 -z` / `git check-ignore` / `git rev-parse HEAD`） |
| `governance/checks/*.py` | 6 个 BLOCK check + WARN checks | `run(ctx) -> CheckResult` |
| `governance/runner.py` | 注册表、排序、执行、聚合、exit code | `run_all(ctx, registry) -> GovernanceReport` |
| `governance/evidence.py` | 落盘 JSON artifact（确定格式） | `write_evidence(report, out_dir)` |
| `governance/config.py` | 加载 `config/governance.yaml`，schema 校验（含 exception 记录：approved_id / reason / approved_at / approver） | fail-closed：config 缺/坏/exception 字段缺失 → exit 2 |
| `governance/cli.py` | 薄壳 CLI | `python -m sigforge.governance check [--check ID] [--format text|json] [--output PATH]` |
| `config/governance.yaml` | allowlist / severity 覆盖 / 阈值 / 冻结路径清单 | 新提交文件；改动走 PR review |
| `tests/governance/*.py` | 每个 check 的 TDD + runner + seam 补测 | 纯 pytest，无网络 |

### v1 check 注册表

| check_id | severity | 输入 | verdict 推导 |
| --- | --- | --- | --- |
| `frozen_zone_integrity` | BLOCK | 完整 repo-state（staged/unstaged/untracked/rename/delete）+ 冻结路径清单 + allowlist | 冻结路径出现任何未批准 mutation → FAIL |
| `security_boundary` | BLOCK | AST/正则扫描 order/broker API + profile yaml | 白名单外调用或 live 旗标违规 → FAIL |
| `architecture_boundary` | BLOCK/WARN | import 扫描 + baseline allowlist | 新违规边 → FAIL；存量 → WARN（baseline 条目需 approved_id，禁止自动扩张/静默更新） |
| `governance_state` | BLOCK | docs/audits/** JSON | 自洽性/派生不一致 → FAIL |
| `config_invariant` | BLOCK | 源码 AST + config 期望值 | 阈值/旗标/profile 语义不符 → FAIL |
| `coverage_enforcement` | BLOCK | pyproject + ci.yml（不执行 pytest/coverage） | fail-under 契约缺失/不一致 → FAIL；coverage 测量归 test job |
| `dead_code_report` | WARN | vulture 输出 | 报告计数，不阻断 |
| `trend_report` | WARN | SCC/LOC/alpha sprawl | 趋势指标，不阻断 |

---

## 7. Data / Evidence Flow

```text
repo state ──► checks ──► CheckResult（findings + meta）
                        ──► GovernanceReport（聚合）
                              ├─ stdout summary（text/json）
                              ├─ .scratch/governance/<run_id>/<check_id>.json
                              └─ .scratch/governance/<run_id>/summary.json
CI 中：workflow artifact 上传；docs/audits/** 永不写入
```

**输入证据只读原则**：C2 读取 `docs/audits/**` 中已提交的治理证据
（P5 state、readiness audit、certification_decision），校验其一致性；
这些文件只能由人类/既有流程写入并 commit。C2 的任何运行不得修改它们。

**Artifact 格式（v1，固定）**：

```json
{
  "run_id": "<utc-iso>",
  "head_sha": "<sha>",
  "runner_version": "1",
  "checks": {
    "frozen_zone_integrity": {
      "severity": "BLOCK",
      "verdict": "PASS",
      "findings": [],
      "meta": {"frozen_mutations": 0}
    }
  },
  "summary": {
    "verdict": "PASS",
    "pending_reasons": [],
    "block_passed": true,
    "warn_findings": 0,
    "exit_code": 0
  }
}
```

**aggregate verdict 三态（A3）**：`summary.verdict ∈ {PASS, PENDING, FAIL}`。
无 FAIL 且无 PENDING ⇒ `PASS`；无 FAIL 且 ≥1 个已声明 PENDING ⇒ `PENDING`；
≥1 BLOCK FAIL ⇒ `FAIL`。**PENDING 是独立 verdict，不是 PASS 的别名**：
exit code 可以是 0，但 stdout 与 evidence 必须显式输出 `verdict=PENDING`
并附 `pending_reasons`，任何情况下不得打印/写入 `PASS` 来掩盖 PENDING。

确定性与可复现：check 排序按 check_id；同一 repo 状态 → 同一 report；
无网络；无并行；run_id 只影响文件名不影响 verdict。

---

## 8. Gate Semantics

1. **BLOCK check**：FAIL ⇒ 总 verdict FAIL，exit 1，CI job 红。
2. **WARN check**：只记录 findings；不影响 exit code；进 summary 供 review。
3. **aggregate verdict 三态**：无 FAIL 且无 PENDING ⇒ PASS；无 FAIL 且
   ≥1 PENDING ⇒ **PENDING**；≥1 BLOCK FAIL ⇒ FAIL（见 §7）。
4. **PENDING 契约声明（A3）**：只有 Governance Contract（§15）声明了
   pending 条件的 check 才允许输出 `verdict=PENDING`（必须附 reason +
   state_ref）；未声明却返回 PENDING ⇒ 视为 runner ERROR（exit 2）。
   合法 PENDING ⇒ exit 0，但 evidence/stdout 不得伪装成 PASS。
5. **exception 闭环（A1）**：severity downgrade / Frozen allowlist /
   baseline 更新的每个 exception 必须携带 approved_id + reason +
   approved_at + approver，经 C2 schema 校验；缺任一字段 ⇒ exit 2。
   C2 不得自行制造或批准 exception；exception 只能由 Human Gate 产出后
   写入 `config/governance.yaml`。
6. **Human Gate 不变**：C2 的 PASS 只代表"机器已验证的事实一致"，
   不代表"已授权"。任何授权动作仍需既有人工节点。

---

## 9. Failure Semantics

| 情形 | 行为 | exit code |
| --- | --- | --- |
| aggregate PASS（全部 BLOCK PASS，无 PENDING） | 绿；stdout/evidence 标 **PASS** | 0 |
| aggregate PENDING（无 FAIL，≥1 已声明 PENDING） | 绿（不阻塞）；stdout/evidence 必须标 **PENDING** + reasons，不得标 PASS | 0 |
| ≥1 BLOCK check FAIL | 红 + findings | 1 |
| runner/config 异常（yaml 坏、schema 错、exception 缺 approved_id 等） | fail-closed，红 | 2 |
| check 未声明 pending 条件却返回 PENDING | fail-closed，红 | 2 |
| 必需输入缺失（如 P5 state 文件不在） | fail-closed，红 + reason | 3 |

原则：**无法证明 → 失败**（fail-closed），除非状态机显式允许 PENDING。
不静默跳过缺失检查；缺失 = exit 3。

---

## 10. CI Integration

**新增独立 workflow `governance.yml`**（不修改 ci.yml 主体，缩小爆炸半径）：

```yaml
jobs:
  governance:
    runs-on: ubuntu-latest
    steps:
      - checkout（fetch-depth: 0，frozen guard 需要 diff 基线）
      - setup-python 3.11 + pip install -e ".[dev]"
      - pytest -q tests/governance
      - python -m sigforge.governance check --format json --output .scratch/governance
      - upload-artifact: governance-evidence（.scratch/governance）
```

**同时修改 ci.yml**（最小 diff）：
- test job 的 pytest 命令追加 `--cov-fail-under=75`；
- （可选）test job 的 `--ignore=tests/test_tsfm_kronos_inference.py` 保留；
  collection error 已天然 fail。

**本地等价**：`python -m sigforge.governance check` 与 CI 完全同源，
保证"本地绿 = CI 绿"（针对 governance 面）。

**PENDING 与 CI（A3）**：governance job 仅在 exit 0 时绿；当
`summary.verdict = PENDING` 时 job 绿但 artifact 与 job log 必须显式标注
**PENDING + reasons**，不得显示为 PASS。任何 check 的 PENDING 未在
Governance Contract 声明 ⇒ job 红（exit 2）。

---

## 11. Testing Strategy

- 每个 check：TDD（先写篡改 fixture → FAIL 的测试，再实现）。
- `tests/governance/test_runner.py`：exit code 语义、排序确定性、evidence 落盘。
- `tests/governance/test_frozen_zone_integrity.py`：在临时 git repo 上造冻结
  路径 mutation（staged / unstaged / untracked / rename 进冻结目录 / delete）
  → FAIL；allowlist 命中（含完整 approved_id 记录）→ PASS。
- `tests/governance/test_security_boundary.py`：模拟认知层 order API 引用 → FAIL；
  L5 白名单内引用 → PASS；profile yaml 篡改（live auto_confirm）→ FAIL。
- `tests/governance/test_governance_state.py`：篡改 P5 state（day0 变、
  qualifying 与 status 矛盾）→ FAIL；cert artifact final_state 与
  decision_tree 矛盾 → FAIL。
- `tests/governance/test_architecture_boundary.py`：fixture 小仓库，新违规边
  → FAIL；存量 baseline 条目 → WARN；config 中 baseline 条目缺 approved_id
  → exit 2；删除已不存在的 baseline 条目只报 stale WARN（不自动更新）。
- `tests/governance/test_p5_verifier.py`：以 fixture 数据驱动 verifier 子进程
  （临时目录 + 临时输出路径），断言 exit code 与 report 内容；**不触碰真实
  docs/audits**。
- `tests/governance/test_seam_coverage.py`：`execution_gap`、`paper_live_gap`、
  `CandidateFirstOrderPreflight` 的 fail-closed 语义补测。
- `tests/governance/test_exception_schema.py`：exception 记录缺
  approved_id / reason / approved_at / approver 任一字段 → exit 2；
  字段齐全且匹配 Human Gate 记录 → 放行。
- `tests/governance/test_pending_semantics.py`：已声明 PENDING → exit 0 且
  summary.verdict=PENDING（断言输出中**不存在** PASS 标签）；未声明 PENDING
  → exit 2；混合 PENDING + BLOCK FAIL → exit 1。
- 确定性测试：同一状态跑两遍 → 字节级相同 summary。
- 无网络测试；全部 check 不依赖外部服务。

---

## 12. Frozen Zone Impact

- C2 不修改、不 import `layer5_execution/**`、`core/config/binance_env.py`、
  `core/secrets`、`application/live_preflight.py`、`config/small_live/**`、
  `config/soak_demo/**`。
- `config/governance.yaml` 是**新文件**，不属于 Frozen Zone；其修改走
  PR review，其中 frozen allowlist 的修改额外要求 Human Gate 记录。
- 首版 `frozen_zone_integrity` 的 allowlist 为空：冻结路径出现任何
  repository-state mutation 即 FAIL。C1 阶段如需触碰 L5，必须经 Human Gate
  批准，以 approved_id + reason + approved_at + approver 入 allowlist
  （A1 闭环）；C2 不得自行放行。
- architecture baseline 与 severity 例外同理：任何 baseline 条目 / severity
  downgrade 都必须携带 approved_id 且由 Human Gate 显式批准；C2 只校验格式
  与存在性，不创建、不批准、不静默更新（A5）。
- 本设计本身对 Frozen Zone 的影响：0（只读核验）。

---

## 13. Migration / Rollout Strategy

| 里程碑 | 内容 | 出口条件 |
| --- | --- | --- |
| E1.1 | 包骨架 + model/context/runner/evidence + CLI + config schema | runner 单测绿；CLI 空跑 exit 0 |
| E1.2 | `frozen_zone_integrity`（含全 repo-state 覆盖）+ `security_boundary` + exception schema 校验 | 篡改测试全红→实现后全绿 |
| E1.3 | `governance_state` + `config_invariant` | P5/cert fixture 校验绿 |
| E1.4 | `architecture_boundary`（生成 baseline **proposal**，经 Human Gate 批准后入 config） | 新增违规阻断；存量 WARN；baseline 无批准不生效 |
| E1.5 | `governance.yml` + ci.yml `--cov-fail-under=75` | CI 全绿 + artifact 上传 |
| E1.6 | seam 补测 + WARN checks（dead_code/trend） | tests/governance 全绿 |

每里程碑独立 commit；每步 CI 全绿；Frozen Zone 全程 0 mutation
（全 repo-state 无未批准变更）。
Baseline allowlist 在 E1.4 首次生成时快照当前违规（contracts 反向依赖、
CLI→L5 授权路径、SCC 环），逐项登记 owner + 整改计划，不作为永久豁免。

---

## 14. Future Compatibility with C1

C1（Execution Spine Consolidation）将依赖 C2 的以下能力：

1. **旗标一致性 check**：C1 每退役一个 v0/v1 旗标，新增/更新 config_invariant
   check，断言所有 profile 一致（如 `policy_spine_v1` 成为唯一 live 路径时，
   断言 legacy 路径在 live profile 关闭）。
2. **Frozen allowlist 演进**：C1 获 Human Gate 批准触碰 L5 时，以 approved-id
   更新 frozen allowlist（A1 闭环）；guard 记录"哪些批准变更已落地"。
3. **Evidence 基线**：C1 逐旗标审计的机器可读结果（flag/消费者/测试/profile）
   以 C2 artifact 落盘，供回归对比。
4. **架构收敛验证**：C1 完成后 contracts 反向依赖应消失，C2 将对应
   allowlist 项移除并提升为硬 FAIL——"存量债清零即升级"。

C2 的设计保证：C1 只需新增 check + 更新 config，不改 runner/CLI/CI 骨架。

---

## 15. Governance Contract

> 每个 check 的契约字段。**PENDING 条件未声明 ⇒ 禁止 PENDING**（违规 = exit 2）。
> **exception 未携带 approved_id / reason / approved_at / approver ⇒ 无效**
> （违规 = exit 2）。C2 不制造 authority（见文末条款）。

| check_id | severity | required inputs | PENDING 条件 | exception / Human Gate 要求 | exit 语义 |
| --- | --- | --- | --- | --- | --- |
| `frozen_zone_integrity` | BLOCK | git HEAD + 完整 repo-state（staged/unstaged/untracked/rename/delete）+ 冻结路径清单 | 无（不允许 PENDING） | 仅 Human Gate 批准的 approved_id 可放行；异常记录字段齐全 | FAIL → 1 |
| `security_boundary` | BLOCK | src 扫描 + profile yaml（small_live/soak_demo） | 无 | 白名单变更需 Human Gate + approved_id | FAIL → 1 |
| `architecture_boundary` | BLOCK/WARN | import 扫描 + baseline allowlist | 无 | baseline 条目必须带 approved_id；新增违规无 exception | 新违规 FAIL → 1；存量 WARN → 0 |
| `governance_state` | BLOCK | `docs/audits/**` JSON（P5 state / readiness / certification） | P5 未来日、readiness 未满 7 日（状态机声明） | 无 | FAIL → 1；合法 PENDING → 0 |
| `config_invariant` | BLOCK | 源码 AST + config 期望值（22bps / 50 / flag 语义） | 无 | 阈值/旗标变更需 Human Gate + approved_id | FAIL → 1 |
| `coverage_enforcement` | BLOCK | pyproject + ci.yml（不执行 pytest/coverage） | 无 | 无 | FAIL → 1 |
| `dead_code_report` | WARN | vulture 输出 | 无 | 无 | 不阻断 → 0 |
| `trend_report` | WARN | SCC / LOC / alpha sprawl 指标 | 无 | 无 | 不阻断 → 0 |

**Cannot Manufacture Authority（不可制造授权）条款**：

C2 的全部输出（verdict、findings、evidence）只描述机器可验证的事实；
C2 不产生、不授予、不推断任何授权。以下节点必须由人显式执行，任何 CI 绿灯
不得被解释为授权：Production Readiness Decision、Research Admission、
Certification 判定、Live Authorization、Frozen Zone 变更、Gate 阈值调整、
architecture baseline 更新、push / PR。

---

## 16. Open Questions（供 review）

已由 v0.2 修订闭环（不再开放）：

1. `config/governance.yaml` 作为 allowlist / severity 单一真相 —— **已定**：
   接受，但 exception 必须携带 approved_id / reason / approved_at / approver，
   且 C2 不得自行制造或批准（A1）。
2. architecture baseline"当前违规入台账、新增违规阻断" —— **已定**：
   接受，但 baseline 不得被 check 自动扩张或静默更新；更新走显式 Human Gate
   （A5）。

仍待 review：

3. CI 采用独立 `governance.yml` 还是并入 ci.yml？（推荐独立）
4. WARN checks（dead_code/trend）首版是否纳入，还是 v1 只做 BLOCK？
   （推荐 v1 纳入 WARN 报告，成本低、Human Review 价值高）
5. CLI 首版用独立 `python -m sigforge.governance`，后续再并入
   `sig-forge governance` 主 CLI——是否接受？（避免扩大 cli 面爆炸半径）
6. P5 verifier 保持原位（docs/audits 下），C2 只读校验、不执行——
   是否确认？（执行它会在 CI 产生脏树）

---

## 附 A：C2 与既有能力的边界（不重复实现）

| 已有能力 | C2 的关系 |
| --- | --- |
| gitleaks / pip-audit CI | 不重复；C2 不接管 secrets/依赖扫描 |
| `live-mvp-hard-gate`（T0/T1/T3） | 保留；C2 是互补的"治理/结构"门面 |
| P5 verifier | 保留独立；C2 只读校验其证据一致性 |
| `tests/integration/flags.py` profile | 复用其模式；C2 config_invariant 与其互补 |
| `_m0_dep_scan.py` | 作为 architecture check 的实现种子，改造后退役脚本角色 |

---

* 本设计未修改任何 production code / Frozen Zone / CI 文件；未 commit / push。
