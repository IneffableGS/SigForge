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

1. ~~44 个既有真实测试失败~~ → **已解决**（第 8 节）：全部是测试漂移或测试隔离问题，修复时没有放宽任何门禁或断言。
2. **`governance_state` PENDING**：P5 旧链已永久 `P5_FAIL_CLOSED`。按所有者 2026-10-20 的决定**暂不开新链**；开新链的流程见第 8 节。
3. ~~前端与 bridge 的契约不一致~~ → **已解决**（`225b298`）。仍建议给 bridge 加 response model，让前端从同一份 schema 生成类型，防止再次漂移。
4. ~~`/ui/react` 返回 404~~ → **已解决**（`0c58e2e`）。
5. ~~约 70 个只被测试引用的模块~~ → **部分处理**：删除了 16 个 7–8 月的旧实验框架模块；其余约 55 个是 9–10 月主线在建的能力或合同，予以保留（第 8 节）。`production_simulation/chain.py` 与 `/api/simulation/run` 的接线仍待做。
6. **重复实现收敛**（drawdown/Sharpe/RSI/sizing/regime/通知出口）：先为每组写数值等价测试，再合并到单一原语。
7. **14 对包级双向依赖**：把高层被依赖的类型下沉到 `contracts`，并把 `architecture_boundary` 规则扩展到更多方向（当前只禁止 4 类边）。
8. **超大文件**：`cli/admin_alpha_commands.py`（2922 行）、`application/factory.py`（2000 行）、`frontend/src/context/SigForgeContext.tsx`（1685 行）、`ExecutionPanel.tsx`（1467 行）。另有约 80 个 admin 命令的顶层别名，可以设定弃用期后移除。
9. **lint 下一步**：逐步打开 F401（需要先处理 re-export，用 `__all__` 显式声明）和 B 类规则；scripts 也纳入 lint。目前已知 `scripts/research/rg05_v2_execute.py` 有语法错误，`scripts/binance_official_bookticker_audit.py` 有 F823。
10. **测试套件性能**：约 12 个 `analyze` 路径的测试在离线环境下各要等 90–140 秒外网超时；xdist 下偶发 worker 崩溃。建议在测试 fixture 中统一禁用外部网络。
11. **安装**：Windows ARM64 上 ccxt 新版依赖的 `zlib-ng`、`pyarrow`、`cryptography` 没有 wheel，`pip install -e .[...]` 会失败。可以用 `uv` 加锁文件来固定可安装版本。

## 8. 第二轮处理（2026-10-20）

### 8.1 分支基点的澄清

- `origin/integrated`（GitHub 默认分支）= `a65fcc0`，本身已经包含 `9583286..a65fcc0` 这 10 个提交（Hyperliquid 数据源、Data Layers 视图、UniverseScanner 移植、API 融合、D7/D8 接线、Deflated Sharpe）。
- `origin/master`（`4932b6b`）是前端 TS 那条线，**不在**本地 `master` 的历史里。
- 只是本地 `integrated` 落后远程 10 个提交，停在 `90df60b`。按所有者决定，已将本地 `integrated` fast-forward 到 `a65fcc0`，无文本冲突。所以 `refactor/cleanup` 实际上就是基于默认分支开的。
- **语义冲突评估**：在 LF 检出的 `90df60b` 上跑全量测试，与 `a65fcc0` 对比。没有任何测试是"合并前通过、合并后失败"；`a65fcc0` 上的 44 个失败在 `90df60b` 上同样存在，结论是**无冲突**。

### 8.2 44 + 3 个测试失败（4 个并行子代理，各在独立 worktree 中工作；只改测试，src 未改）

| commit | 组 | 根因 |
|---|---|---|
| `e1f1643` | L2 canonical run（14） | `1c2b07b` 按合同把 `requirement`/`replay_manifest` 设为必填，测试仍停在旧的 WIP API |
| `70e1a5e` | 权限链（17） | fixture 写死了 `decision_id`，被防篡改校验拒绝；没有传入 Plan A 要求的证据绑定；证据日期、授权窗口按固定日期写死，已经过期；ledger 新增了 `STRATEGY_DECISION` 阶段，测试未更新 |
| `edeb9dd` | experiment0（4） | 门禁默认值的测试、C08 fail-closed 测试拆分；`strategy_decision_id` 参数 |
| `4459455` | 数据/环境（13） | 测试读到了本机 `.env`、实时 BBO 库和当前日期；VS02I 策略提交 `f0c116e` 漏改了 3 个测试 |

额外收获：`test_m06` 里的若干负向测试，之前只是因为缺少证据绑定而"碰巧通过"，现在会因各自应该触发的原因被拒绝。

### 8.3 所有者决策及执行

| 事项 | 决定 | commit |
|---|---|---|
| `EXPERIMENT0_REAL_EXECUTION_ENABLED`（`2e0bae4` 设为 True，引用的授权记录不存在） | 关闭，改回 False | `788968b` |
| 依赖本地真实数据的测试 | wave2a 只保留下限；vs02c 缺少 universe 合同时显式 skip（不伪造数据） | `8357e73` |
| 7–8 月旧实验框架 | 删除 16 个模块 + 14 个专属测试文件，4 个混合测试文件只删相关用例 | 见 8.4 |
| P5 新链 | 暂不启动 | — |

### 8.4 旧模块删除

已删除：`application/{backtest_spine,walk_forward_spine,live_comparison}`、`layer2_factor/{readiness,acceptance}`、`layer2_forecast/regime_shadow`、`layer7_evolution/{shadow_trading}`、`layer7_evolution/alpha/{lifecycle_advice,validation_pipeline,strategy_registry,combination_comparison,authority_comparison,sol_evidence,research_pipeline}`、`layer7_evolution/bandit/{selection_eval,selector_shadow}`。

**与获批清单的偏离（保守方向）**：`layer4_decision/runtime/{drift_controls,version_pinning,negative_paths}` 保留。`tests/test_m5_exit.py` 断言的是 M5 设计 §1.5 的出口声明，要求这些核心模块存在；`negative_paths` 是检查 M5 禁止依赖边的架构守卫。它们是有设计记录约束的交付物，不是废弃代码。

### 8.5 P5 新链的启动方式（待所有者批准）

1. 由所有者写出批准记录：范围为"仅 P5 连续性 soak，不授权任何交易"。
2. 执行 `python scripts/p5_continuity_supervisor.py init --state <新链路径> --approval-record <记录>`。
3. 把 `config/governance.yaml` 的 `inputs.p5_state_path` 指向新链。
4. 连续 7 个 UTC 日每天执行 `run-daily`（计划任务），第 7 天由 verifier 判定。

### 8.6 第二轮结束时的状态

- 全量测试（`-n 6`，14m43s）：**8206 passed / 0 failed / 21 skipped**。重构开始时为 8197 passed / 76 failed。
- `ruff check src tests`：0；governance check：只剩 `governance_state` PENDING（人工闸门，见 8.5）；Frozen Zone：零 diff；前端 `npm run build`：通过。
- 附录 A 是第一轮结束时的失败集合，现已全部清零，保留作为历史记录。

## 9. 与 origin/master 的对比分析与补全（2026-10-20，第三轮）

### 9.1 对比范围与方法

- 对象：`origin/master`（GitHub 上的前端 TS 线，最新为 `d354d8e`），与 `integrated` 的共同祖先是很早的 `ecb6884`。最近 3 天有 10 个提交：`ec048e7` → `d354d8e`。
- `origin/master` 是一个**完整的 TS 全栈应用**：Express `server.ts`，`src/server/` 下 76 个路由加 15 个 service，React 前端，bun 构建。本地前端最初从它移植而来，后端则是 Python。
- 用三份并行的只读分析分别覆盖：
  - master 新增的 17 份 Markdown 开发文档（plans / implementation / architecture / research / roadmap / audits）；
  - 前端逐文件、逐块的差异；
  - master 后端路由与本地 bridge 的对照。

### 9.1b 实施方案（原 `2026-10-20-master-parity-plan.md`，提交 `2ea1569`，已并入本节）

- **原则**：bridge 采用 master 前端读取的响应契约（字段名一致），master 组件代码就能几乎原样使用；master 用种子数据或启发式编出来的值，bridge 返回 null 加 `source`，前端显示 "--"。新路由放在独立模块里，由 `mount_frontend` 挂载，不再往 `frontend_bridge.py` 里堆。
- **全局约束**：
  - Frozen Zone 零 diff；
  - 不移植真实下单、写入凭证、setLeverage、修改持仓模式；
  - 不伪造数据；
  - MACD 用业界标准口径；
  - 保留本地的 `apiFetch`、DataLayers 视图和 SMTP 端口校验；
  - 外部接口变化必须同步更新 golden。
- **执行方式**（superpowers 的 subagent-driven-development）：
  - 第一波 3 个子代理并行，各在独立 worktree 中：W1-A 决策管线与模拟后端，W1-B 行情与只读账户，W1-C 前端；
  - 第二波 1 个子代理：B5–B8 + D7 修复；
  - 主会话负责拣选、解决冲突、更新 golden、全量验证和冒烟测试。

### 9.2 主要发现

1. **前端**：本地前端是 master `31b8e95` 时的拷贝。之后的 `2b18b3f`、`4932b6b`、`289202d`、`18ef8f8`、`d354d8e`，以及 `b9a1109` 的样式，都没有进入本地；21 个文件内容不同。
2. **master 后端大多是种子数据或模拟实现**：基准测试结果是固定数值；推理是 `tanh(sum)*28.5`；邮件"发送"永远返回成功；决策管线的 `grossEdgeBps` 是启发式数值（含 +15 常量）。真正有实际逻辑的只有 Binance 公共行情、决策管线里的指标计算，以及飞书 webhook。
3. **master 的安全问题（不移植）**：
   - `POST /binance/order` 会直接在主网真实下单并调用 `setLeverage`；
   - 唯一的门禁是一个非空字符串，而它由前端自己生成；
   - `reduceOnly` 的平仓单跳过所有检查；
   - kill switch 从未被检查。
4. **master 文档与代码不符**：
   - 实现日志声称 Controlled Simulation 四步重构"COMPLETED & VERIFIED"，但对应组件在这段时间里没改过；
   - 文档说 Quant 图表绘制了 EMA 9/21/50，实际只有 MA20/MA50；
   - 图表叠加层、TimesFM 推理、多模型集成、WebSocket 行情、snake_case 合同等都只停留在规划阶段。

### 9.3 差异项与处置

| # | 项 | 来源 | 处置 | 状态 |
|---|---|---|---|---|
| A1 | 双引擎图表 + `TradingViewChartWidget` | d354d8e | 移植，修复 master 的交易对映射 bug（`BTC/USDT` 被映射成 `BINANCE:BTCUSDTUSDT.P`） | ✅ `12e076a` |
| A2 | RSI / MACD 切换、参数抽屉、重置 | 289202d | 移植 UI；计算按业界标准口径（MACD 柱状图不 ×2，SMA 种子，预热期无值） | ✅ |
| A3 | 交易方向跟随共识，HOLD 时禁止生成意图 | 18ef8f8 / 289202d | 移植 | ✅ |
| A4 | DecisionCouncil：HALTED 与持仓 3/3 阻断、toast、默认杠杆 2 | 4932b6b | 移植 | ✅ |
| A5 | 持仓 / 盈亏徽标，点击跳转到活跃持仓 | 289202d / 18ef8f8 | 移植 | ✅ |
| A6–A7 | 扫描器联动；点击交易对不再自动分析 | 2b18b3f | 移植 | ✅ |
| A8 | 告警聚合窗口设置 | 4932b6b / 289202d | 移植；配置由 B5 持久化（dispatcher 目前仍使用自己的去重规则） | ✅ |
| A9–A10 | 文案清理；字体与滚动条样式 | 2b18b3f / b9a1109 | 移植 | ✅ |
| A11 | 扫描器换成 master 版（数据来自 analyze-all） | 2b18b3f 等 | 移植；HOLD 行不允许下单（master 会把 HOLD 默认当成 BUY） | ✅ |
| D4 | 去掉前端假行情（`DEFAULT_SNAPSHOTS`、随机价格漂移、各处硬编码回退值） | 规划项 | 删除，缺数据时显示 "--" | ✅ |
| D1 | 受控模拟四步界面 | master 规划（未实现） | 新做；只走 FakeExchange；必须由具名人工批准 | ✅ 前后端 |
| B1 | `/api/decision/pipeline/analyze`、`analyze-all` | e524e3c / 2b18b3f | 包装 `AnalyzeService`（`publish_trade_intent=False`）；`grossEdgeBps` 只用实测值，否则为 null；需要 key | ✅ `c46a25d` `994243e` |
| B2 | 行情接口采用 master 的格式（tickers / klines / funding / symbols / stats / exchange-info / spec） | 928fa50 / e524e3c | 追加字段，不伪造数值；按每个交易对的真实资金费率周期年化 | ✅ `bb8ca84` |
| B3 | `/api/binance/leverage-brackets` | BinanceService | 官方静态杠杆表 | ✅ |
| B4 | `/api/binance/account`、`test-connection` | 0df83d7 / 928fa50 | 只读签名，限白名单内的 GET；需要 key；没有凭证时返回 `authenticated:false` | ✅ |
| B5 | 通知配置 / 测试 / 发送 | 31b8e95 | 配置持久化到 data 目录并脱敏，读写都需要 key；经 `NotificationDispatcher` 走飞书，返回真实结果；邮件明确标为不支持 | ✅ `42b8b20` |
| B6 | `governance/status` 返回真实的 D7 授权与执行尝试列表；修复 D7 签发的 `risk_scope` 类型错误 | — | 结构化风险范围（最大仓位 / 杠杆 / 亏损），必须人工填写；签发时使用规范交易对格式 | ✅ `42b8b20` |
| B7 | P3 生命周期只读接口 | — | decay / drift / knowledge-base / recommendations 只读；写操作保持 501；没有漂移监控时返回空列表，不把 UNKNOWN 当成健康 | ✅ `42b8b20` |
| B8 | 研究数据只读接口 | — | runs / datasets / evidence / certification / p1，均来自真实 store；被篡改的认证文件不展示 | ✅ `42b8b20` |
| C | 真实下单 / 写入凭证 / setLeverage / 种子与模拟数据 | master | **不移植** | — |
| D2/D3/D5 | 图表叠加层、TimesFM 推理与集成、WebSocket、snake_case 合同、SMTP、ExecutionBridge | master 规划 | 留待以后 | — |

### 9.4 开发中发现并修复的问题

- **`AnalyzeService.analyze(publish_trade_intent=False)` 在没有 intent_handler 的应用里仍会发布 TradeIntent**（`sf serve` 构建的正是这种应用）。已修复：`factory.py`，`c46a25d`；撤掉修复后测试失败，证明修复是必要的。
- master 的 TradingView 交易对映射错误。
- **D7 签发的请求体把字符串 `risk_scope` 传给要求 `RiskScope` 模型的签发函数**，网页签发 D7 因此一直失败（来自之前的 API 融合提交）。由第二波 B6 修复。

### 9.5 已知限制（如实标注）

- **受控模拟是 fixture 级的工程证据**：只支持 BTCUSDT，按 FakeExchange 的固定价格 100000 成交，用固定的 1 倍杠杆，C07/C08 不评估，手续费、滑点和平仓腿为 null。界面标注为"仅沙盒，不构成交易授权"。
- **分析接口的 `stepSize` / `tickSize` 为 null**：这条只读路径不加载交易所过滤规则，所以数量和价格没有按交易所规则取整。
- **`/api/binance/klines?interval=1s` 返回 422**：fapi 没有秒级 K 线。
- **决策管线分析依赖已训练的模型**。在全新数据目录里冒烟测试时返回 500：`ml-direction` 模型未注册，需要先执行 `sf forecast-train`。这是如实的 fail-closed。离线或空环境下，L1 的备用数据源（Binance Vision、持仓量、标记价格）各要等 22 秒超时，因此约 5 分钟才报错，建议后续缩短超时或在 analyze-all 里加快速失败。在真实数据目录里的端到端分析尚未验证。
- **master 的 `AlphaScorecardView`"创建假设"按钮会用随机数生成指标并把所有门禁标为通过**，等于伪造研究证据。按所有者决定，新假设改为以"未验证"（backlog）状态创建，指标为 null，门禁不通过；晋级检查遇到 null 时一律视为不满足。
- **通知测试按钮在当前策略下会显示 SUPPRESSED**：canonical 策略把非信号类消息归为 P3，只记录、不投递。没有为此加旁路。
- **P3 生命周期、研究数据里很多字段为 null**：例如 bps 衰减、KS/PSI 漂移、OOS 窗口，因为运行时里本来就没有这些数据源。

### 9.6 验证

- 第一波集成后：全量 **8265 passed / 0 failed / 21 skipped**；ruff 0；governance 只剩 `governance_state` PENDING；Frozen Zone 零 diff；前端 build 通过。
- 特征快照的变化仅限预期的接口改动（见 `994243e`、`e873d6b`）。
- 第二波集成后：全量 **8314 passed**，没有回归（唯一一个串行失败是 `test_vs02b` t1 访问 Binance 时网络超时，重跑通过）；Frozen Zone 零 diff；前端 build 通过。
- 真实服务冒烟测试（临时数据目录 + 临时 key）：26 项检查全部通过，包括公开行情拿到 Binance 实时数据、敏感读取不带 key 返回 401、下单带 key 仍是 403、模拟运行走 FakeExchange 并写入 WAL 记录、`/ui/react/` 返回 200。
- 已推送到 `origin/integrated`：`01c6b80..0252d86`。

### 9.7 真实环境验证决策管线（2026-10-21）

- **ml-direction 准入**：根配置目录名推不出准入阶段，而且本机没有晋级注册表，所以分析在 L2 被健康检查拦下，报错还把原因指向了别处。处理（`886cf26`）：`forecast.prediction.admission_stage: research` 在配置里显式声明阶段，运行时统一由 `runtime_target_stage()` 解析，显式值优先。随后正式重训 BTC/USDT h6/h12/h24，并用 `sf model-promote --evidence-dir data/models` 晋级到 research，由所有者决定；旧模型备份在 `data/models_backup_20261021_pre_admission`。`data/` 不进 git。
- **L1 慢、出现 fallback miss**：根因是 `RssNewsSource.fetch` 在协程里逐个同步拉取 RSS，阻塞事件循环；同一快照中其他源的 `wait_for` 因此一起报 "timeout after 22s"。去掉 RSS 后的对照实验确认了这一点。修复方式：各 feed 用 `asyncio.to_thread` 并发拉取，保持顺序，失败的源直接跳过；回归测试在 `tests/test_rss_news_nonblocking.py`。实测 L1 从 109 秒降到 31 秒；单次分析从 126 秒降到 51 秒（独立脚本）和 65 秒（经服务），两种方式都没有 fallback miss。
- **扫描（analyze-all，`SCAN_CONCURRENCY=3`，预算 120 秒）超时**：修复前两次实测，一次 BTC 超出预算，一次 98 秒完成；两次都出现 fallback miss（5 次和 8 次），而单次分析为 0 次。定位方法：打开 asyncio debug 的 slow-callback 记录，再加一个看门狗线程，事件循环停顿超过 2 秒时抓取主线程调用栈。查到以下阻塞点，并逐一修复：
  - **每个 HTTP 客户端都新建 SSL 上下文**：`httpx.AsyncClient()` 每次加载 certifi CA 约 1 秒（本机 OpenSSL 3），L1 每次取数都新建一个客户端。多个线程同时创建会排队，12 个 RSS feed 并发也要各约 8 秒，RSS 因此在扫描时超时。修复：`layer1_data/http_client.shared_ssl_context()` 进程内共享一个，校验语义与 httpx 默认相同。`market_data_http_client`、L1 里所有直接创建的 `httpx.AsyncClient`、RSS 的 `fetch_parsed_feed` 和 `intelligence/prediction_markets` 都改为使用它；`tests/test_l1_shared_ssl_context.py` 用 AST 检查防止回归。
  - **`social.py` 在协程里同步调用 `requests.get`**（Fear & Greed、CryptoPanic）：改为 `asyncio.to_thread`，与 `coingecko.py` 的现有写法一致。
  - **L2 模型同步计算**：Kronos 首次加载约 6–7 秒（还会访问 HuggingFace），每次推理约 1 秒；ml-direction 首次加载 artifact 并做准入哈希约 4.5 秒。修复：放到线程里执行，并用模块级锁串行化，保持原来"predict 中途不会被打断"的语义。
  - 结果（真实环境）：BTC 和 ETH 并发分析从 167 秒降到 25 秒，没有 fallback miss；经服务调用 analyze-all 两次分别为 46 秒和 35 秒，`timedOut=False`，没有 fallback miss。
  - 仍存在的（已知）：进程内首次创建共享 SSL 上下文时，会同步阻塞事件循环约 1–2.5 秒，只发生一次。
- **ETH 等交易对没有晋级的模型**：扫描时 ETH 在 L2 健康检查报 `ml-direction 状态为 'missing_artifact'`。原因是 `data/models/eth_usdt_h*` 是 2026-06 训练的旧 artifact，没有 `model_id`，也没有 run manifest，准入时找不到身份链。这是如实的 fail-closed。处理（所有者授权）：把旧 artifact 备份到 `data/models_backup_20261021_eth_pre_admission`，然后用与 BTC 相同的命令 `sf forecast-train ETH/USDT --all-horizons` 重训（lightgbm、extended、已校准）：h6 `model_947cd3bcb0ad8073`、h12 `model_c6508ec59cfe2ec9`、h24 `model_fa3387601d05bd0c`，样本外准确率 0.70 / 0.69 / 0.87，**但样本外只有 30–33 个样本，统计上不可靠**。随后用 `sf admin model-promote --evidence-dir data/models` 晋级到 research（research 只表示可以进入研究评估，不构成交易授权）。复测 analyze-all：BTC 和 ETH 都完成，耗时 56 秒和 49 秒，没有 fallback miss；并发扫描的结果与单独分析逐项一致，没有串数据。
- **分析追踪记录不收尾**：数据库里有 36 条记录一直停在 `running`，分布在 2026-08 到 2026-10，都是进程在分析中途被杀掉留下的；而且 GC 会跳过 `ended_at` 为空的记录，所以它们永远不会被归档。另外还发现一个真实性问题：analyze-all 超出预算时取消任务，`CancelledError` 不是 `Exception`，trace 因此被记为 `ok`（例如 2026-10-21 01:29 那条 BTC 记录，只有 l1 span，决策摘要为空）。修复：取消时记为 `cancelled`；每次新建 trace 前，把开始超过 1 小时仍是 `running` 的记录标为 `abandoned`（结果未知，`ended_at` 记为清理时间，之后可以被 GC 归档）。测试在 `tests/test_analysis_trace_terminal_status.py`。

---

## 附录 A：第一轮结束时的失败集合（47，第二轮已全部清零）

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
