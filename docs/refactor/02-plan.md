# SigForge 重构方案（阶段 2）

依据：`docs/refactor/01-audit.md`。原则：合理优先、不为重构而重构；外部行为（API、CLI、数据格式、UI 功能）不变；GitHub 前端功能完整保留；遵守 AGENTS.md 合同（Frozen Zone 零 diff、历史证据不可变、显式路径 stage、不 push）。

---

## 1. 目标架构

### 1.1 结论：保留现有包结构，修正方向、清理冗余，不做大规模重新分层

```mermaid
graph TD
  subgraph Interfaces["接口层"]
    cli["cli (sf)"]
    api["api (FastAPI + /api bridge)"]
    fe["frontend (React/Vite)"]
    tui
    workflow
  end
  subgraph App["application（组合根 + 用例）"]
    factory["factory.py 组合根"]
    services["服务 / 研究证据链 / 生产授权链"]
  end
  subgraph Domain["领域层（layer0..layer7 + experiments/pilot/research_*）"]
    l1[layer1_data] --> l2[layer2_*]
    l2 --> l4[layer4_decision]
    l7[layer7_evolution]
    l5["layer5_execution 🔒 Frozen"]
  end
  subgraph Foundation["基础层"]
    contracts
    core
    persistence
  end
  fe -- "HTTP /api/*" --> api
  cli --> App
  api --> App
  tui --> App
  workflow --> App
  App --> Domain
  Domain --> Foundation
  App --> Foundation
  governance["governance（CI 检查）"] -. 检查 .-> App
  governance -. 检查 .-> Domain
```

规则（由 `python -m sigforge.governance check` 的 `architecture_boundary` 执行）：
1. `contracts` 不依赖任何 `layer*` / `application`（当前唯一 BLOCK 违规，本次修复）。
2. 接口层 → application → 领域 → 基础；不新增反向边（现有反向边作为已知债务记录，不在本次一次性消除）。
3. `layer5_execution` 等 Frozen Zone 路径不改动。

### 1.2 为什么不做彻底的重新分层

| 方案 | 评估 |
|---|---|
| A. 按 hexagonal/clean architecture 重排 26 个包，消除 14 对双向依赖 | ❌ 18 万行 src、8292 个测试；双向边大多穿过 Frozen Zone（`layer5↔layer7`、`layer5→application`）无法改动；layer 名称被 45 个 ADR、`docs/system-knowledge`、治理检查和数百个测试引用；风险极高、收益是"图更好看" |
| B. 合并重复实现（6 份 max drawdown、两套通知、两套风控、多个 regime 引擎） | ⚠️ 各份实现的口径不同（例如价格精度规则、drawdown 符号约定），合并会改变数值输出（= 外部行为）；需要逐个做数值等价证明，列入后续建议 |
| **C. 保留结构，做"高确定性、低风险"的清理（采用）** | ✅ 修真违规、删无引用代码与过程文件、修依赖声明、建立 lint 基线、修 CLI 循环导入；每一步都可以用现有 8292 个测试 + API/CLI 快照验证 |

---

## 2. 验证手段（每个批次都跑）

| 代号 | 命令 | 通过标准 |
|---|---|---|
| V-test | `pytest -q -n 8 --dist loadfile -m "not windows_only and not embedding_integration" --ignore=tests/test_tsfm_kronos_inference.py -o addopts=""` | 失败集合 ⊆ 76 个基线失败（见 01-audit §4.1）；44 个既有真实失败不在本次修复范围 |
| V-gov | `python -m sigforge.governance check --format json` | 除 `governance_state` PENDING（人工闸门）外不新增失败；Frozen Zone 零 diff |
| V-lint | `ruff check src tests`（B5 起） | 0 error |
| V-fe | `cd frontend && npm run build` | 通过 |
| V-api | 启动 `python -m sigforge.cli.main serve --port 8765 --no-watch` 后跑 `tests/characterization` 中的 API 快照 | 44 个端点状态码 + JSON 结构与基线一致 |
| V-cli | `tests/characterization/test_cli_surface.py` | `sf` 顶层命令集合不变 |
| V-docs | `scripts`/`src`/`tests` 中所有 `docs/...` 引用都能解析到 tracked 文件 | 0 个新的悬空引用 |

---

## 3. 迁移批次

每批：改动 → 全部验证 → 只按显式路径 `git add` → conventional commit（英文）。失败则 `git restore` 本批文件（只限本批改动的路径）、记录原因、调整后再试。

### B0 特征测试（characterization tests）—— 先锁行为
- 范围：新增 `tests/characterization/`
  - `test_cli_surface.py`：断言 `sf` 解析器的顶层命令集合（117 个）与 golden 列表一致。
  - `test_api_surface.py`：用 `create_app` + `TestClient` 枚举所有路由（method + path）与 golden 列表一致；对离线可用的 GET 端点断言状态码与 JSON 顶层结构。
  - `test_docs_references.py`：扫描 src/tests/scripts/config 中的 `docs/` 路径字面量，断言都能解析到存在的文件（为 B2 删除 docs 兜底）。
- 风险：低（只加测试）。验证：V-test。

### B1 仓库卫生（根目录与工具残留）
- 删除：`.cursorrules`、`.cursor/mcp.json`、`.rtk/filters.toml`、`.superpowers/`（39）、根 `package-lock.json`、`docker-compose.yaml`、`global-packages.txt`、`HANDOFF-native-soak.md`、`_PUSH_INSTRUCTIONS_3C.md`、`ARCHITECTURE_*.md`（2）、`SigForge_*.md`（4）、`NautilusTrader-architecture*.md`（2）、`TradingAgents-zh.md`。
- `.gitignore` 增加：`node_modules/`、`.codex/`、`.vscode/`、`.vitest/`、`artifacts/`、`data_runs/`（`artifacts/` 与 `data_runs/` 只是不再出现在 status，文件本身不动）。
- 新增 `.gitattributes`：证据与配置路径（`docs/**`、`config/**/*.json*`、`*.jsonl`）设为 `-text`（不做换行转换），使 Windows 检出与 Linux 字节一致。仓库内容不变（仓库里本来就是 LF）；工作区中这些文件需要重新检出为 LF，前提是先确认 `git diff --ignore-cr-at-eol` 为空（即只有换行差异）。预期效果：约 29 个 CRLF 导致的基线失败消失。
- 风险：低。测试与代码不引用这些文件（已核对）。验证：V-test、V-gov、V-docs。

### B2 文档收敛
- 删除（详见 §4）：`docs/planning/`、`docs/superpowers/`（保留 3 个被引用/被 README 链接的 spec）、`docs/implementation/`（保留 `Live_MVP_WP_Checklist.md`）、`docs/architecture/` 中的计划/报告类、`docs/system-reconstruction/` 未被引用部分、`docs/hardening/` 未被引用部分、`docs/ops/` 中的日志类、`docs/roadmap|plans|plugins/`、`docs/B_Autonomous_Alpha_Operating_System.md`。
- `CONTEXT.md` 与 `docs/architecture/ubiquitous-language.md` 合并为 `docs/glossary.md`，更新 docstring 中的路径。
- `docs/audits/` 未被引用部分：**待你决策**（见 §5 决策 1）。
- 风险：中，某些文档可能被动态构造的路径读取。缓解：B0 的 `test_docs_references.py` + 全量测试 + 对 scripts 做 `docs/` 字符串扫描。
- 验证：V-test、V-gov、V-docs。

### B3 修复架构违规与循环导入
- `PRODUCTION_CONSERVATIVE_TCA_BPS` 下沉到 `contracts`（新常量模块或已有 `contracts/economic_model.py`），`layer7_evolution/alpha/production_contract.py` 改为从 contracts re-export（保持原 import 路径可用）；`contracts/economic_scenario.py` 改为从 contracts 取值。→ `architecture_boundary` 恢复 PASS。
- `cli/__init__.py` 去掉对 `cli.main` 的急切导入（改为 lazy `__getattr__` 保持 `from sigforge.cli import main` 兼容）→ 消除 `python -m sigforge.cli.main` 的 RuntimeWarning 与双重执行。
- 风险：低。验证：V-test、V-gov（architecture_boundary PASS）、V-cli。

### B4 依赖声明修正
- `pyproject.toml`：
  - core 删除未使用的 `anyio`（httpx 仍会传递安装）；core 显式声明 `numpy`（19 个 src 文件顶层 import）。
  - `llm` extra 加 `anthropic`；`dev` 加 `cryptography`（9 个测试收集需要）。
  - `dev` 去掉与 `memory`/`llm` 重复的 `chromadb`、`openai`？→ 不去：测试依赖它们，保留，仅加注释。
  - `forecast` 中 `transformers`/`huggingface_hub`/`safetensors` **保留**（外部 Kronos checkout 运行时需要，src 中无 import 但非无用）。
- `frontend/package.json`：删除未使用的 `clsx`、`tailwind-merge`、`decimal.js`，重新生成 `frontend/package-lock.json`。
- 风险：低。验证：V-test、V-fe。

### B5 Lint 基线
- `pyproject.toml` 增加 `[tool.ruff]`：`target-version = "py311"`，`select = ["F", "E9"]`，`ignore = ["F401", "E402"]`（F401 涉及 re-export，自动删除有破坏风险，留作后续）；`extend-exclude` = Frozen Zone 路径（不能改动的代码不纳入）。
- 修复范围内的 F821（缺 import 的类型注解）、F811、F841、F541。
- 去除 14 个文件的 UTF-8 BOM（均不在 Frozen Zone）。
- CI `ci.yml` 增加 `ruff check src tests` 步骤。
- 风险：低到中（F841 删变量需确认无副作用；只删纯赋值）。验证：V-lint、V-test。

### B6 死代码删除（只删证据充分的）
- 删除（src 与 tests/scripts 中**零引用**，或只被自身测试引用且自述为 placeholder/legacy）：
  - `application/production_simulation/chain.py`（431 行，零引用）
  - `application/foundation_provenance_resolver.py`（零引用）
  - `application/legacy_alpha_evidence_adapter.py` + 其测试（自述 legacy，仅测试引用）
  - `layer7_evolution/rl/placeholder.py` + 其测试（自述 placeholder）
  - `plugins/catalog.py` + 其测试（自述 placeholder，只返回 `host.list()`）
  - `layer1_data/providers/openbb_macro.py` + 其测试（不使用 OpenBB 的薄包装）
  - 前端：`App.tsx` 中未用 import 与 legacy tab ID 归一化死代码。
- **不删**：其余约 70 个"只被测试引用"的模块。它们是 AGENTS.md 路线图中尚未接线的研究/认证/授权能力，带有 governance 文档与测试锁定；删除需要产品决策（见 §5 决策 3）。
- 风险：中。验证：V-test、V-api、V-cli、V-fe。

### B7 已知 bug 修复（**需你确认**，见 §5 决策 2）
- `cli/factor.py` 补 `run_portfolio_backtest` import；`contracts/pnl_record.py`、`contracts/balance.py` 补 `timezone` import —— 各配一个回归测试。
- `Dockerfile` CMD 与 7 个脚本 `sig-forge` → `sf`。
- 风险：低。属于"从崩溃变为可用"，不改变任何已成功路径的行为。

### B8 收尾（阶段 4）
- `/init` 生成并精简 `CLAUDE.md`（架构/命令/约定/禁忌）；`AGENTS.md` 改为保留项目合同正文并引用 `CLAUDE.md` 的共享部分，去掉 RTK 样板；删除 `.claude/CLAUDE.md`（内容并入）。
- 更新 `README.md`（命令、目录、前端启动方式）。
- 写 `docs/refactor/03-report.md`，然后把 01/02/03 合并为单一 `docs/refactor/REFACTOR-2026-10.md`。

---

## 4. 删除清单

| 路径 | 数量 | 理由 |
|---|---|---|
| `.cursorrules`、`.cursor/`、`.rtk/` | 3 | 编辑器/工具样板；规则并入 CLAUDE.md/AGENTS.md |
| `.superpowers/` | 39 | 历史 SDD 产物，无引用 |
| 根 `package-lock.json` | 1 | 无 `package.json` 的旧 Express/Gemini 应用残留 |
| `docker-compose.yaml` | 1 | 自标 DEPRECATED，与 canonical `docker-compose.yml` 冲突 |
| `global-packages.txt` | 1 | 环境快照，非锁文件 |
| 根部报告 md（`ARCHITECTURE_*`、`SigForge_*`、`NautilusTrader-*`、`TradingAgents-zh`、`HANDOFF-*`、`_PUSH_*`） | 12 | 过程产物 / 外部项目笔记，无引用 |
| `docs/planning/` | 172 | 10 月 review pack |
| `docs/superpowers/`（保留 3） | 156 | 插件生成的计划/spec |
| `docs/implementation/`（保留 1） | 63 | 执行日志 |
| `docs/architecture/` 计划/报告类（`M*_*`、`Phase*_Plan`、`*_Baseline`、`SigForge_*`、`migration-board`、`phase0-*`、`*-review`、`target-architecture-proposal`） | ~28 | 已完成阶段的计划与评审；保留 Execution/Safety/Risk/Production 规格、constitution、current-architecture-guide、canonicalization、data-provenance、trade-intent-spine、execution-lifecycle、engine-boundary-map |
| `docs/system-reconstruction/` 未被引用 | 99 | 过程文档（被测试读取的 22 个保留） |
| `docs/hardening/` 未被引用 | 15 | 过程文档（被 `phase6_gate` glob 的 29 个保留） |
| `docs/ops/` 日志类（`native-soak-incident-log`、`day1-operational-review`、`ov03c-*`、`production-hardening-status`、`runtime-status`、`g3-recovery-*`、`pilot-p5-soak-plan`） | ~7 | 历史记录；runbook 保留 |
| `docs/roadmap/`、`docs/plans/`、`docs/plugins/`、`docs/B_Autonomous_Alpha_Operating_System.md` | 4 | 愿景/计划 |
| `.claude/CLAUDE.md`、`CONTEXT.md` | 2 | 合并到 CLAUDE.md / `docs/glossary.md` |
| B6 中的 6 个 src 模块及其专属测试 | ~10 | 见 B6 |
| `docs/audits/` 未被引用部分 | 502 | **待决策** |

全部删除可从 `pre-refactor-baseline` tag 恢复。

---

## 5. 决策记录（2026-10-20 已确认）

| # | 事项 | 决定 |
|---|---|---|
| 1 | `docs/audits/` 未被引用的 502 个文件 | **全部删除**（tag 可恢复） |
| 2 | B7 已知 bug | **修复**，每处配回归测试 |
| 3 | `/api/*` 写操作无鉴权 | **本次修复（B9）** |
| 4 | 约 70 个只被测试引用的模块 | 本次不删，列为后续 |
| 5 | `/ui/react` 404、前端 ↔ bridge 字段不匹配 | 列为后续 |

### B9 API 写操作鉴权
- `api/auth.py`：`/api` 前缀只对安全方法（GET/HEAD/OPTIONS）公开；`/api/*` 的 POST/PUT/PATCH/DELETE 与其它受保护路径一样，要求 `Authorization: Bearer <key>` 或 `X-API-Key`（未配置 key 时默认拒绝，与现有中间件语义一致）。
- 前端：新增 `frontend/src/utils/api.ts` 的 `apiFetch()`，从 `import.meta.env.VITE_SIGFORGE_API_KEY` 读取 key 并附加 `X-API-Key`；所有 `fetch` 调用改走它。新增 `frontend/.env.example` 与 `vite-env.d.ts` 类型声明。
- 外部行为变化（有意）：不带 key 的 `/api/*` 写请求 200/403/501 → 401。GET 不变。
- 测试：未带 key / 错 key / 正确 key 的 POST 各一例；GET 仍公开；B0 的 API 快照只含 GET，不受影响。
- 注意：Vite 会把 `VITE_*` 变量编进 bundle，适用于本机单用户部署；README 中说明。

## 5b. 原决策选项（存档）

1. **`docs/audits/` 中未被代码引用的 502 个文件**（296 md + 186 json + 19 py）：
   - (推荐) A：删除 md 叙述性报告（296），**保留** json/py 证据（206），以满足 AGENTS.md"历史证据不可变"。
   - B：全部删除（tag 可恢复）。
   - C：全部保留。
2. **已知 bug 修复（B7）**：3 处缺 import 导致的 NameError、Dockerfile/脚本的 `sig-forge` 旧命令名。推荐修（只把崩溃变为可用）。
3. **约 70 个"只被测试引用"的模块**：推荐本次不删（属未接线的路线图能力），在报告中列为后续评估项。
4. **安全问题**：`/api/*` 写操作（kill-switch reset、issue/revoke D7）无鉴权。修复会改变外部行为（未带 key 的请求从 200 变 401，前端需要带 key）。推荐**本次不改**、单独开任务处理；如你希望本次修，我会加一个 B9：写操作要求 API key，前端从环境变量读 key。
5. **`/ui/react` 404**（React build 无法由后端托管）与前端 ↔ bridge 字段不匹配：属于功能 bug，推荐列入后续，不在本次重构范围。

---

## 6. 不做的事（及理由）

- 不改 Frozen Zone 任何文件（含其中的死变量、重复风控路径）。
- 不合并数值口径可能不同的重复实现（drawdown/Sharpe/sizing/regime），避免改变数值输出。
- 不删除 CLI 的约 80 个 admin 顶层别名（外部 CLI 表面）。
- 不重命名按 sprint/wave 命名的测试文件（纯 churn，且 CI 中有按路径引用的测试）。
- 不拆分超大文件（`factory.py`、`admin_alpha_commands.py`）：拆分只会把耦合换个位置，收益低于风险。
- 不引入 ESLint/Prettier 等新前端工具链（`tsc --noEmit` 作为前端 lint）。
