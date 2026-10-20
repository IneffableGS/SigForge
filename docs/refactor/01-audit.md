# SigForge 重构审计（阶段 1：只读梳理）

- 基线：`pre-refactor-baseline` tag = `a65fcc0`（本地 `master`，它包含 `integrated` 全部提交，另有 10 个更新的前端/API 提交）
- 工作分支：`refactor/cleanup`
- 日期：2026-10-20
- 方法：5 个并行 Explore 子代理（后端核心、后端 layer、前端、治理文件、测试/脚本/依赖）+ 本地 AST import 图 + 实际运行 build/test/服务冒烟

> 说明：任务描述要求从 `integrated` 开分支、基线 tag 为 `pre-refactor-baseline`。实际情况是该 tag 不存在，且 `integrated` 是 `master` 的祖先（落后 10 个提交，含 Data Layers 视图、UniverseScanner 移植等前端功能）。为保留全部前端功能，分支从 `master` 切出，并在该点补打 `pre-refactor-baseline`。

---

## 1. 技术栈

| 层 | 技术 |
|---|---|
| 后端 | Python ≥3.11（CI 用 3.11/3.12），包 `sigforge`（`src/` 布局，hatchling 构建），pydantic v2、ccxt、pandas、httpx/websockets、FastAPI + uvicorn（`api` extra）、SQLite |
| 可选重依赖 | torch / timesfm / chronos / Kronos（外部 checkout）、lightgbm / sklearn、chromadb / sentence-transformers、gplearn、nixtla、stable-baselines3、textual、google-genai、cryptohftdata、freqtrade（18 个 optional groups，35 个包） |
| 前端 | React 19 + TypeScript 5.7 + Vite 6 + Tailwind 4，无路由库、无测试、无 lint |
| 旧前端 | `src/sigforge/ui/static`（原生 JS，挂在 `/ui`） |
| 运维 | Windows NSSM 服务 + PowerShell 脚本（`scripts/ops`）、Docker/compose、systemd（`deploy/`）、Freqtrade（`freqtrade/`） |
| 治理即代码 | `python -m sigforge.governance check`（Frozen Zone、架构边界、阈值不变量、coverage 等 10 项检查），CI 两个 workflow |

## 2. 规模（基线）

| 指标 | 数值 |
|---|---|
| tracked 文件 | 4032 |
| `src` / `tests` / `scripts` / `tools` / `docs` / `frontend` / `config` | 1057 / 1079 / 156 / 12 / **1564** / 39 / 44 |
| 根目录文件 | 43（其中 18 个 md 共 6977 行） |
| LOC：src py / tests py / scripts+tools / frontend ts(x) | 180,325 / 172,509 / 31,441 / 12,789 |
| md 文件 | 1259 |
| Python 依赖 | core 11 + 18 个 optional group（35 个包） |
| npm 依赖（frontend） | 6 + 7 dev |

## 3. 目录结构与模块职责

```
src/sigforge/
  application/      228 文件 53.7k 行  组合根（factory.py）+ 所有用例服务；研究→证据→认证链；生产授权链；测量平面
  core/             配置、event bus、ccxt 工厂、secrets、observability、canonical_json
  contracts/        74 个 pydantic/dataclass 领域合同
  persistence/      SQLite repository、event/signal store、decision ledger、replay
  layer0_universe/  交易对 universe 与过滤
  layer1_data/      数据 hub 与各数据源（Binance WS、coinglass、santiment、ETF、FRED…）
  layer2_forecast/  预测模型（heuristic/TimesFM/Chronos/Kronos/ML）、训练、regime、ensemble 治理
  layer2_factor/    因子引擎、IC、排名、组合回测、GP 挖掘
  layer2_graph/     相关性图特征
  layer3_research/  研究/认知插件；layer3_scenario 场景模拟
  layer4_decision/  多 agent 议会、orchestrator、sizing、指标
  layer5_execution/ OMS、执行 pipeline、交易所适配、风控、safety、truth、Freqtrade bridge   ← Frozen Zone
  layer6_memory/    记忆/RAG/embedding
  layer7_evolution/ 194 文件 35.4k 行：评估账本、promotion、alpha 研究与认证（alpha/ 108 个模块）、bandit、RL、shadow
  cli/              argparse 前端，117 个顶层命令（约 80 个是 admin 命令的重复别名）
  api/              FastAPI app（app.py 1409 行）+ /api/* 前端 bridge（frontend_bridge.py）+ API-key 中间件
  governance/       治理即代码检查（CLI/CI 专用）
  experiments/ pilot/ research_data/ research_advisory/ intelligence/ plugins/ notifications/ workflow/ runtime/ tui/ ui/ audit/ observability/
frontend/src/       App.tsx + 17 个组件 + SigForgeContext.tsx（1685 行）+ server/contracts（纯类型）
tests/              1039 个平铺 test_*.py + governance/ (23) + integration/ (15)
scripts/            156：ops ps1/py、p0_* 测试网运维、按研究战役命名的一次性脚本、exit-gate 脚本
tools/ops/          scripts/ops 共享库
config/             sigforge*.yaml、profiles（pilot/small_live/soak_demo/research）、governance.yaml、agents、workflows
docs/               1564 文件（详见 §8）
```

### 3.1 包级依赖（AST，全部 import，含函数内 lazy import）

```mermaid
graph TD
  cli --> application
  cli --> layer7_evolution
  api --> application
  api --> layer2_factor
  tui --> application
  workflow --> application
  governance --> application
  application --> contracts
  application --> layer7_evolution
  application --> core
  application --> layer1_data
  application --> layer5_execution
  application --> layer2_forecast
  application --> persistence
  application --> layer4_decision
  application -. "3 处" .-> cli
  layer7_evolution --> layer2_forecast
  layer7_evolution --> layer1_data
  layer7_evolution --> persistence
  layer7_evolution -. 反向 .-> application
  layer7_evolution --> layer5_execution
  layer5_execution --> contracts
  layer5_execution -. 反向 .-> application
  layer5_execution -. 反向 .-> layer7_evolution
  layer4_decision --> layer2_forecast
  layer4_decision --> layer3_research
  layer4_decision -. 反向 .-> layer7_evolution
  layer3_research -. 反向 .-> layer4_decision
  layer2_forecast --> layer1_data
  layer2_forecast -. 反向 .-> layer7_evolution
  layer2_forecast -. 反向 .-> layer4_decision
  layer2_factor -. 反向 .-> application
  layer1_data -. 反向 .-> layer7_evolution
  layer1_data -. 反向 .-> layer2_forecast
  contracts -. "违规(BLOCK)" .-> layer7_evolution
  core -. 反向 .-> persistence
  persistence --> core
  persistence --> contracts
```

虚线 = 低层依赖高层（分层倒置）。

## 4. 入口、构建、测试、启动命令（实测）

| 命令 | 用途 | 实测结果 |
|---|---|---|
| `pip install -e ".[dev,api,news,prediction]"` | CI 安装组合 | ⚠️ Windows ARM64 上 ccxt 新版依赖 `zlib-ng` 无 wheel，编译失败；`.venv`（3.11.9）已有完整依赖可用；`.venv312ci` 缺 `pyarrow`/`cryptography`（同样 ARM64 编译失败） |
| `sf --help` / `python -m sigforge.cli.main --help` | CLI | ✅；后者打印 `RuntimeWarning`（`sigforge.cli` ↔ `sigforge.cli.main` 循环导入） |
| `sf serve` (Windows) | 经 `scripts/sf.ps1` 转发 | ⚠️ 透传自定义参数时失败（exit 1）；直接 `python -m sigforge.cli.main serve --port 8765 --no-watch` ✅ 3 秒就绪 |
| API 冒烟（44 个 GET 端点） | 行为快照 | ✅ 可复现：21×200、13×401（需 API key）、9×501、1×405；`/api/data-layers`、`/api/binance/klines` 依赖外网，本机超时 |
| `/ui/react` | 后端托管 React build | ❌ 404（`/ui` 旧静态挂载先于 `/ui/react` 匹配；且 build 引用 `/assets/*` 无人提供） |
| `cd frontend && npm run build` | tsc + vite build | ✅（主 chunk 606 kB，有体积警告） |
| `pytest -q -m "not windows_only and not embedding_integration" --ignore=tests/test_tsfm_kronos_inference.py` | CI 主测试 | 见 §4.1 |
| `python -m sigforge.governance check --format json` | 治理检查 | ❌ FAIL：`architecture_boundary` 新违规 `contracts → layer7_evolution`（`contracts/economic_scenario.py:45`，来自 `6bf077a`）；`governance_state` PENDING（P5 连续性链缺 4 天，需人工批准新 day-0 链，非代码问题）；其余 8 项 PASS |
| lint | — | ❌ 仓库无任何 lint 配置，CI 不跑 lint。`ruff --select E,F` 对 src：2941 条（E501 2633、F401 189、**F821 53**、E402 28、F841 12、F811 11） |
| 前端 lint/test | — | 无（`.vitest/` 为未跟踪残留） |

### 4.1 pytest 基线

环境：`.venv`（Python 3.11.9），`pytest -n 8 --dist loadfile`（pytest-xdist），8303 个收集、11 个 deselected。

| 结果 | 数量 |
|---|---|
| passed | 8197 |
| skipped | 21 |
| **failed** | **76**（耗时 14m46s） |

76 个失败的分类（串行复跑 + 在 `core.autocrlf=false` 的临时 worktree 中复跑）：

| 类别 | 数量 | 说明 |
|---|---|---|
| 并发干扰 | 1 | 串行通过 |
| **Windows CRLF 检出** | ~29 | 系统级 `core.autocrlf=true` 且仓库无 `.gitattributes`，`docs/research` 中 151 个证据文件被转成 CRLF，按字节 hash 的身份/指纹校验失败（`test_measurement_qualification.py` 22、`test_futures_t4_remediation_binding.py` 5 等）。LF 检出下全部通过；Linux CI 不受影响 |
| 本机 `.env` 泄入测试 | 2 | `test_binance_env.py`、`test_small_live_config.py` 读到本机真实环境变量 |
| **既有真实失败**（LF 检出下仍失败） | 44 | `build_canonical_research_run()` 签名新增 2 个必填参数而测试未更新（12）；`DECISION_ID_TAMPERED`（6）；`AUTHORITY_EVIDENCE_BINDING_MISSING`（5）；`test_l2_reference_immutability`/`test_l2_canonical_entry`（14）；experiment0 CLI（5）；P5 日期相关（1）等 |

另：约 12 个测试单个耗时 90–140 秒（`analyze` 路径在离线环境中等待外部网络超时），占总时长的大头。

基线失败清单作为"允许失败集合"冻结；每个重构批次后失败集合必须是它的子集。

## 5. 问题清单

### 5.1 真实 bug（运行时会抛错）

| 位置 | 问题 |
|---|---|
| `cli/factor.py:322` | `run_portfolio_backtest` 未 import → `sf factor portfolio-backtest` 必 NameError |
| `contracts/pnl_record.py:31`、`contracts/balance.py` | `timezone` 未 import → 不传 `computed_at` 时 default_factory NameError |
| `Dockerfile` CMD | 仍调用 `sig-forge`（已于 `8480a8c` 改名为 `sf`），不带 compose override 时镜像无法启动 |
| 7 个脚本（`daily_factor_pipeline.ps1`、`p0_daily_check.ps1`、`p0_init.ps1`、`p0_ensure_single_ft.ps1`、`p0_fix_ft_network.ps1`、`install_deep_forecast.ps1`、`ops/install_service.ps1`） | 同上，仍调用 `sig-forge` |
| `api/app.py:1399-1401` | `/ui` 先挂载，`/ui/react` 永远 404 |
| 前端 ↔ bridge 字段不匹配 | `BinanceFundingRateWidget` 读 `fundingRates`（后端给 `rates`）；`ExecutionPanel` 读 `futuresStatus`（后端给 `{connected, latencyMs}`）；context 把 `tickers` 当 object（后端给 list）；`GET /api/models/experiments` 只有 POST → 405；`/api/decision/pipeline/analyze`、`/api/models/benchmark/*` 不存在 |
| `/scan` | 需 API key 但前端不发 key，Vite 也不代理 `/scan` |

### 5.2 安全问题（需人工决策）

- `api/auth.py` 将 `/api` 整个前缀列为 public，因此 **bridge 上的写操作全部无鉴权**：`POST /api/governance/kill-switch`、`/kill-switch/reset`、`/issue-d7`、`/revoke-d7`。默认只绑 127.0.0.1，但 docker-compose 场景会暴露。
- `/api/governance/status` 硬编码 `kill_switch_active: False`，与真实 `/api/governance/kill-switch/status` 矛盾。

### 5.3 死代码 / 只被测试引用

AST 结果：src 内 98 个模块无 importer，按外部引用分类：

- **完全无引用（5）**：`application/production_simulation/chain.py`（431 行）、`application/foundation_provenance_resolver.py`；3 个 `__main__.py`（入口，保留）。
- **只被测试引用（74 个，约 11.1k 行）**：生产路径不可达的"实现了、测了、但没接线"代码。主要集中在 `application/`（`economic_producer_gate`、`research_evaluation_identity`、`h03_event_claim`、`measurement_qualification_*`、`strategy_decision_coordinator`、`hourly_research_cycle`、`walk_forward_spine`、`legacy_alpha_evidence_adapter` …）、`layer7_evolution/alpha/`（`research_pipeline`、`validation_pipeline`、`strategy_registry` …）、`layer7_evolution/research/`、`layer4_decision/runtime/`、`pilot/enablement` 等。完整清单：附录 A。
- **只被 scripts 引用（9）**：`application/{attempt_enumeration,attempt_ledger,futures_declaration_measurement,futures_measurement_order_client,p0_demo_e2e,watchdog}`、`persistence/{db_truth,storage_lifecycle}` —— 运维脚本依赖，保留。
- **未接入 `sf` 的独立入口**：`cli/experiment0.py`、`cli/research_advisory.py`。
- **前端**：`App.tsx` 中的 legacy tab ID 归一化（60-75 行）、未用 import；`frontend/src/server/contracts/*` 大部分导出无人使用（纯类型，不进 bundle）；`MarketRadar.news` 无 setter 永远为空。
- **前端未用依赖**：`clsx`、`tailwind-merge`、`decimal.js`。

> 注：AGENTS.md 的项目合同把"研究 / 认证 / 生产授权"链条作为分阶段建设目标，很多"只被测试引用"的模块是**尚未接线的下一阶段能力**，而非废弃代码。是否删除需要按模块逐一判断，见 02-plan。

### 5.4 重复实现

- **通知出口两套**：`notifications/feishu.py:FeishuNotifier`（5 处直接使用）vs `notifications/dispatcher.py`（自称"唯一出口"，只有 `alerts/watch_service.py` 使用）。
- **数学原语多份**：max drawdown 6 份、Sharpe 3 份、Pearson 2 份、RSI 3 份、position sizing ≥6 处。
- **Regime 检测**：`regime_engine_v2`（标 LEGACY/FROZEN 仍有 4 个 importer）、`regime_engine_v3`、`regime_router`、`regime_shadow`、`regime_governance`、`alpha/regime_label`。
- **回测家族**：`backtest_service`、`backtest_spine`、`replay_backtest`、`full_replay_backtest`、`pnl_backtest`、`execution_backtest`；`walk_forward` / `walk_forward_spine` / `walk_windows`。
- **风控**：layer5 `risk/rules.py` 与 `risk/risk_rules.py` 两套，`risk/engine.py` 内 legacy/split 双路径（Frozen Zone）。
- **Gate / readiness / shadow / evaluator / leaderboard**：各 4~9 个同类模块。
- **两个 observability 包**（`core/observability/` 与顶层 `observability/`），两个 Prometheus 模块。
- **两个 UI**：React `frontend/` 与 `ui/static`（旧原生 JS，使用另一套根路径 API）。
- **前端内部**：子 tab 切换块复制 3 次；价格精度逻辑 4 份且规则不一致；`replace('/', '')` 12 处；卡片 class 串 13 个文件重复。

### 5.5 过时 / 兼容层

- 纯 re-export 门面：`application/execution_admin.py`、`application/factory.py`（D020 拆分后 re-export 私有名）、`cli/admin.py`（D021）、`cli/main.py`、`application/freqtrade_worker.py`。
- compat/legacy 适配器：`economic_qualification_adapter`、`execution_feasibility_adapter`、`legacy_alpha_evidence_adapter`、`strategy_engine/legacy_adapter`、`core/event_bus/compat.py`、`layer2_forecast/registry_legacy.py`、`layer3_research/plugin_registry_legacy.py`。
- 显式 DEPRECATED：`layer3_research/hypothesis.generate_factor_hypothesis`、`alpha/measured_edge.py`、`alpha/measure.measure_ic_series`、`alpha/governance.py`（legacy direction-blind gate）。
- CLI：约 80 个 admin 命令的顶层重复别名（`register_admin_parsers(legacy=True)`）。
- `docker-compose.yaml` 自标 DEPRECATED，但与 `docker-compose.yml` 并存，导致 `docker compose` 需显式 `-f`。
- 根目录 `package-lock.json`：早期 Express/Gemini Node 应用残留（无 `package.json`，`bin/sf.js` 不存在）。
- `.venv/Scripts/sig-forge.exe` 为旧安装残留（未跟踪，不处理）。

### 5.6 无用依赖

| 类型 | 项 |
|---|---|
| 声明但从未 import | `anyio`（core）、`transformers`/`huggingface_hub`/`safetensors`（forecast）、`gymnasium`（finrl）、`freqtrade`（仅 2 个脚本 import）；`dev` 重复声明 `chromadb`、`openai` |
| import 但未声明 | `anthropic`（`intelligence/llm_client.py`，lazy）、`numpy`（19 个 src 文件顶层 import，仅 `timesfm` extra 声明，靠 pandas 传递）、`apscheduler`（`scripts/ops/run_scheduler.py`）、`cryptography`（9 个测试收集需要）、`starlette`（随 fastapi） |
| 未守护的可选 import | `research_data/orderbook_bbo.py` 顶层 import `pyarrow`/`zstandard`，但它们只在 `dev` extra |
| 前端 | `clsx`、`tailwind-merge`、`decimal.js` |

### 5.7 循环依赖

- **模块级真循环**（只算模块顶层 import）：仅 1 个 —— `sigforge.cli` ↔ `sigforge.cli.main`，导致 `python -m sigforge.cli.main` 的 RuntimeWarning。
- **包级双向依赖**（模块顶层 import）：14 对 —— `application↔layer2_factor`、`application↔layer2_forecast`、`application↔layer7_evolution`、`core↔persistence`、`intelligence↔layer2_forecast`、`intelligence↔layer4_decision`、`layer1_data↔layer2_forecast`、`layer1_data↔layer7_evolution`、`layer2_factor↔layer2_forecast`、`layer2_factor↔layer7_evolution`、`layer2_forecast↔layer4_decision`、`layer2_forecast↔layer7_evolution`、`layer3_research↔layer4_decision`、`layer5_execution↔layer7_evolution`。
- 治理检查口径（含 lazy import）：26 个包构成**一个**强连通分量，即 "layer" 编号已不反映真实依赖方向。
- 当前唯一被治理规则判为 BLOCK 的违规：`contracts → layer7_evolution`。

### 5.8 风格不一致

- 14 个 Python 文件带 UTF-8 BOM（`application/{emergency_gate,phase6_gate,walk_forward}.py`、`contracts/{backtest_disclosure,trading_context}.py`、`layer4_decision/portfolio_advisor.py`、`layer7_evolution/alpha/{__init__,canonical,execution_quality,lifecycle,orderbook_alpha,policy,sample_quality,spec}.py`）。
- `walk_forward.py` / `walk_forward_spine.py`、`contracts/economic_scenario.py` 等使用分号串联、超长单行。
- 同名模块散布多层：`bootstrap_measurement.py`×4、`futures_measurement.py`×3、`engine.py`×4、`feishu.py`×2、`metrics.py`×2。
- docstring 标签体系混杂（WP-xx、HG-xx、C0x/D8、M0x、VS-0x、EVQ-x、P0–P4、T1/T3）；测试文件按 sprint/wave/phase 命名（`test_wave2a`、`test_phase4_5_roadmap`、`test_sprint_improvements` …）。
- CLI help 文本中英混杂；前端 25 处 `: any`、9 处 `as any`，错误处理不一致。
- 版本号：pyproject 0.6.0，bridge `/api/health` 硬编码 `"1.0.0"`。

### 5.9 超大文件（>1000 行）

`cli/admin_alpha_commands.py` 2922、`application/factory.py` 2000、`cli/alpha.py` 1759、`cli/admin.py` 1560、`layer5_execution/pipeline.py` 1470（Frozen）、`frontend/src/components/ExecutionPanel.tsx` 1467、`frontend/src/context/SigForgeContext.tsx` 1685、`api/app.py` 1409、`application/futures_declaration_measurement.py` 1171、`application/lifecycle_consumption.py` 1107、`layer5_execution/oms.py` 1105（Frozen）、`cli/experiment0.py` 1079、`application/trade_service.py` 1041、`core/config/settings.py` 1011。

## 6. 约束（来自 AGENTS.md 与 config/governance.yaml，重构必须遵守）

1. **Frozen Zone 零 diff**（CI 强制）：`src/sigforge/layer5_execution/`、`core/config/binance_env.py`、`core/secrets/`、`application/live_preflight.py`、`config/small_live/`、`config/soak_demo/`。
2. **承重 docs 不可移动/删除**（被 src/tests/scripts/config 按路径读取）：见 §8.1。
3. 历史证据不可变（preregistration、lock、研究证据）；不得改阈值（22/50/200/35/3）来让测试通过。
4. Git：只按显式路径 stage，禁止 `git add .` / `-A` / `commit -a`；不 push；不 reset/stash/clean；保留未归属的 WIP、`data_runs/`、`artifacts/`。
5. 研究不授权生产；truth 分离；UNKNOWN/INSUFFICIENT 永不变成 PASS。

## 7. 行为基线（重构前能正常工作的功能 + 验证方法）

| # | 功能 | 验证方法 |
|---|---|---|
| B1 | Python 测试套件 | `pytest -q -n 8 --dist loadfile -m "not windows_only and not embedding_integration" --ignore=tests/test_tsfm_kronos_inference.py -o addopts=""`，失败集合 ⊆ §4.1 的 76 个基线失败 |
| B2 | 治理测试 | `pytest -q tests/governance` |
| B3 | 治理检查 | `python -m sigforge.governance check --format json`：除已知的 `architecture_boundary`（计划修复）与 `governance_state` PENDING 外，其余检查 PASS，Frozen Zone 零 diff |
| B4 | Live MVP hard gate | CI `live-mvp-hard-gate` job 中列出的 golden-chain / pew 测试 |
| B5 | CLI 表面 | `sf --help` 顶层命令集合（117 个）不变；`python -m sigforge.cli.main <cmd> --help` 可用 |
| B6 | API 表面 | 启动 `python -m sigforge.cli.main serve --port 8765 --no-watch`，44 个 GET 端点状态码 + JSON 结构快照与基线逐字节一致（脚本：`api_snapshot.py`，见 02-plan） |
| B7 | 前端 | `cd frontend && npm run build` 通过；6 个主 tab（trading/research/models/governance/data-layers/settings）及子 tab 组件全部保留；`/api` 代理配置不变 |
| B8 | 旧 UI | `GET /ui/` 200 |
| B9 | 包安装 | `pip install -e .` 后 `sf` 入口可用；`src/sigforge/ui/static` 打包进 wheel |

## 8. 治理 / 文档文件清单

### 8.1 承重 docs（被代码/测试/脚本按路径读取，**保留**）

机械扫描 src/tests/scripts/tools/config/CI 中所有 `docs/...` 路径字面量、`ROOT / "docs" / ...` 拼接与 glob（目录级读取替换为实际 glob），共 **406 个文件被引用**：

| 路径 | 读取方 |
|---|---|
| `docs/research/**`（183，全部） | runtime（`futures_research_identity`、`futures_preflight`、`decision_artifact_builder` …）+ 测试 |
| `docs/governance/**`（71，全部） | 4 个 governance 测试按目录读取 + 多个测试读具体文件 |
| `docs/registries/hypothesis_mappings.jsonl` | runtime `research_registry_store.DEFAULT_REGISTRY_ROOT` |
| `docs/audits/` 中 38 个文件（h-xsec-official-evidence、p5-continuity、post-p5 readiness audit、2026-09-26 qualification 三目录、c1-flag-census、amb-001、hg1 incident record 等） | runtime（`governance.yaml` inputs、`decision_store`、`qualification_result_store`、`measurement_qualification_store`）+ 测试 + 脚本 |
| `docs/hardening/` 中 29 个 `Phase*` / `Safety_Control_Plane_Verification*` | `application/phase6_gate.py`、`sf live-gate` glob |
| `docs/system-reconstruction/18-22bps-statistical-decision/`、`13-a2-directional-claim/`（22） | 测试 |
| `docs/audit/**`（52） | exit-gate 脚本读 `parity_baseline/*.json`、写 `B*_exit_gate_report.md` |
| `docs/ops/`（4）、`docs/spikes/`（2）、`docs/freqtrade/setup.md`、`docs/implementation/Live_MVP_WP_Checklist.md`、`docs/A2_Alpha_Research_Infrastructure.md`、`docs/superpowers/` 1 个 spec | config 注释链接 / 脚本 / docstring |

### 8.2 治理与过程文件处置

| 路径 | 数量 | 处置 | 理由 |
|---|---|---|---|
| `AGENTS.md` | 1 | **保留（重写）** | 唯一真正的项目合同；去掉 RTK 样板，精简后与 CLAUDE.md 共享内容 |
| `CLAUDE.md` | 1 | **保留（重写）** | 现为纯 RTK 样板，且示例 `git add .` 与 AGENTS.md 禁令冲突 |
| `.claude/CLAUDE.md` | 1 | 合并 → CLAUDE.md 后删除 | CodeGraph 工具提示 |
| `.cursorrules` | 1 | 删除 | RTK 样板，重复 |
| `.cursor/mcp.json` | 1 | 删除 | 编辑器私有配置；`.mcp.json` 已有同等配置 |
| `.rtk/filters.toml` | 1 | 删除 | 全是注释的模板 |
| `.superpowers/sdd*/` | 39 | 删除 | 历史 SDD briefs/reports，无引用 |
| `.codex/`、`.vscode/`、`.vitest/`、`node_modules/`、`frontend/node_modules/` | 未跟踪 | 加入 `.gitignore` | 本地工具/依赖目录 |
| `CONTEXT.md` | 1 | 合并 → `docs/glossary.md`（与 `docs/architecture/ubiquitous-language.md` 合并） | 领域术语表，有 docstring 引用 |
| `CHANGELOG.md` | 1 | 保留 | 版本记录 |
| `README.md` | 1 | 保留（更新） | pyproject readme |
| `ARCHITECTURE_DISCOVERY_REPORT.md`、`ARCHITECTURE_SIMPLIFICATION_DECISION.md` | 2 | 删除 | 2026-08 阶段报告 |
| `SigForge_{Architecture_Audit,Architecture_Blueprint,Evolution_Roadmap,Gap_Analysis}.md` | 4 | 删除 | 2026-07 报告，已被替代 |
| `NautilusTrader-architecture{,-zh}.md`、`TradingAgents-zh.md` | 3 | 删除 | 外部项目学习笔记，与本仓库代码无关 |
| `HANDOFF-native-soak.md`、`_PUSH_INSTRUCTIONS_3C.md` | 2 | 删除 | 会话交接残留 |
| `global-packages.txt` | 1 | 删除 | UTF-16 pip freeze 环境快照 |
| `vulture_whitelist.py` | 1 | 保留 | governance dead-code 检查读取 |
| `package-lock.json`（根） | 1 | 删除 | 无 package.json 的旧 Node 应用残留 |
| `docker-compose.yaml` | 1 | 删除 | 自标 DEPRECATED，与 `.yml` 冲突 |
| `docs/system-knowledge/` | 22 | 保留 | AGENTS.md 指定的知识库 |
| `docs/adr/` | 45 | 保留 | 82 处代码注释引用 ADR 编号 |
| `docs/ops/` | 34 | 保留 runbook，删除 soak/incident 日志 | runbook 有用，日志是历史 |
| `docs/forecast/`、`cli-command-manual.md`、`platform-arm.md`、`binance-451.md`、`l7-retrain.md`、`freqtrade/` | 9 | 保留 | 使用说明 |
| `docs/planning/` | 172 | 删除 | 10 月 review pack，过程产物 |
| `docs/superpowers/` | 159 | 删除（保留被引用/被 README 链接的 3 个 spec） | 插件生成的计划 |
| `docs/implementation/` | 64 | 删除（保留 `Live_MVP_WP_Checklist.md`） | 执行日志 |
| `docs/architecture/` | 40 | 保留约 5 个现行规格，其余删除 | 多为 7 月计划 |
| `docs/audits/` 未被引用部分 | 502（296 md、186 json、19 py、1 txt） | **待决策**（见 02-plan） | 历史审计/证据记录；AGENTS.md 要求历史证据不可变 |
| `docs/system-reconstruction/` 未被引用部分 | 99 | 删除 | 过程文档 |
| `docs/hardening/` 未被引用部分 | 15 | 删除 | 过程文档 |
| `docs/roadmap`、`plans`、`plugins`、`B_Autonomous_*.md` | 4 | 删除 | 愿景/计划 |

所有删除的文件都可从 `pre-refactor-baseline` tag 恢复。

---

## 附录 A：只被测试引用的模块（74）

见 `deadcand` 扫描输出，按行数降序前 30：`application.economic_producer_gate`(492)、`application.research_evaluation_identity`(459)、`application.h03_event_claim`(406)、`application.measurement_qualification_producer`(351)、`layer7_evolution.alpha.research_pipeline`(347)、`application.strategy_decision_coordinator`(345)、`pilot.enablement`(341)、`application.hourly_research_cycle`(321)、`application.economic_feedback_store`(320)、`layer2_forecast.decision_artifact_builder`(295)、`application.event_qualification_producer`(286)、`application.claim_plane_adapter`(266)、`application.first_strategy_round_trip`(254)、`layer7_evolution.research.paper_shadow`(250)、`layer7_evolution.alpha.validation_pipeline`(239)、`layer7_evolution.research.clean_day`(237)、`layer7_evolution.alpha.combination_comparison`(213)、`experiments.strategy_chain`(207)、`application.production_simulation.verify`(207)、`application.a2_closure`(203)、`application.backtest_spine`(199)、`layer7_evolution.alpha.strategy_registry`(197)、`cli.research_advisory`(191)、`application.research_evidence_builder`(187)、`layer7_evolution.alpha.lifecycle_advice`(184)、`layer7_evolution.research.exploration_accounting`(180)、`layer7_evolution.research.discovery_observation`(160)、`layer7_evolution.controlled_pipeline`(155)、`layer4_decision.runtime.negative_paths`(148)、`layer7_evolution.shadow_trading`(138)。

## 附录 B：基线失败清单（76，`[R]` = LF 检出下仍失败的既有真实失败）

```
[R] tests/test_alpha_evaluation.py::test_window_filtering
[R] tests/test_alpha_validation_pipeline.py::test_outcome_records_feed_alpha_decision_and_bandit
    tests/test_binance_env.py::test_mainnet_provider_supports_legacy_source
    tests/test_bootstrap_measurement_materialization.py::test_t4_declaration_bytes_reproduce_the_frozen_dataset_identity
[R] tests/test_core_convergence_remediation.py::test_offline_foundation_chain_resolves_back_to_research
[R] tests/test_decision_ledger.py::test_trade_decision_projection_links_prediction_intent_and_order
[R] tests/test_experiment0_cli.py::test_proposal_and_real_execution_are_distinct_gates
[R] tests/test_experiment0_cli.py::test_real_execution_commands_fail_closed
[R] tests/test_experiment0_cli.py::test_real_execution_gate_is_off
[R] tests/test_experiment0_cli.py::test_real_gate_blocks_real_commands_without_enablement
[R] tests/test_experiment0_generic_confirm_block.py::test_generic_confirm_still_proceeds_when_no_intent_is_resolvable
    tests/test_futures_preflight.py::test_offline_preflight_is_fail_closed_everywhere
    tests/test_futures_t4_remediation_binding.py::test_binding_verifies_and_links_the_whole_chain
    tests/test_futures_t4_remediation_binding.py::test_dataset_identity_is_byte_level_and_never_conflated
    tests/test_futures_t4_remediation_binding.py::test_declaration_is_canonical_and_carries_the_governance_window
    tests/test_futures_t4_remediation_binding.py::test_resolver_alpha_resolves_the_byte_level_dataset_identity
    tests/test_futures_t4_remediation_binding.py::test_run_result_and_evidence_reproduce_the_recorded_measurement
[R] tests/test_hourly_research_cycle.py::test_certified_version_produces_decision_and_intent
[R] tests/test_hourly_research_cycle.py::test_certified_version_without_evidence_fails_closed
[R] tests/test_hourly_research_cycle.py::test_cycle_agrees_with_sanctioned_resolver
[R] tests/test_hourly_research_cycle.py::test_recertification_is_definitional_not_hourly
[R] tests/test_hourly_research_cycle.py::test_stale_or_gapped_window_fails_closed_without_intent
[R] tests/test_hourly_research_cycle.py::test_uncertified_or_mismatched_bindings_are_refused
[R] tests/test_l2_canonical_entry.py::test_a_different_requirement_is_refused
[R] tests/test_l2_canonical_entry.py::test_a_path_cannot_substitute_for_an_admission
[R] tests/test_l2_canonical_entry.py::test_an_ineligible_admission_is_refused
[R] tests/test_l2_canonical_entry.py::test_byte_identity_is_verified_before_persistence
[R] tests/test_l2_canonical_entry.py::test_canonical_entry_requires_an_admission
[R] tests/test_l2_canonical_entry.py::test_canonical_run_carries_the_bundle_and_keeps_its_identity
[R] tests/test_l2_canonical_entry.py::test_dataset_identity_mismatch_is_refused_and_leaves_no_artifact
[R] tests/test_l2_reference_immutability.py::test_canonical_run_classification_and_verification
[R] tests/test_l2_reference_immutability.py::test_dataset_identity_conflict_is_detected
[R] tests/test_l2_reference_immutability.py::test_legacy_run_is_unbound_and_never_canonical_consumable
[R] tests/test_l2_reference_immutability.py::test_requirement_drift_on_the_admission_is_detected
[R] tests/test_l2_reference_immutability.py::test_requirement_drift_on_the_unit_requirement_is_detected
[R] tests/test_l2_reference_immutability.py::test_unresolved_admission_fails_closed
[R] tests/test_l2_reference_immutability.py::test_verification_is_read_only
[R] tests/test_live_startup_truth_risk.py::test_cmd_trade_live_ensure_before_trade
[R] tests/test_m06_production_strategy_authority.py::test_m06_expired_authority_cannot_authorize
[R] tests/test_m06_production_strategy_authority.py::test_m06_revoked_authority_cannot_authorize
[R] tests/test_m06_production_strategy_authority.py::test_m06_valid_authority_grant
[R] tests/test_m06_production_strategy_authority.py::test_m06_valid_path_b_end_to_end
[R] tests/test_m06_production_strategy_authority.py::test_m18a_full_pass_allows_authority
    tests/test_measurement_qualification.py::test_aggregate_is_order_independent
    tests/test_measurement_qualification.py::test_aggregate_measurement_contract_binding_is_enforced
    tests/test_measurement_qualification.py::test_authorized_threshold_evaluates_the_real_measurement_as_not_qualified
    tests/test_measurement_qualification.py::test_claim_plane_criteria_stay_not_applicable_at_campaign_scale
    tests/test_measurement_qualification.py::test_different_sample_sets_never_share_a_canonical_identity
    tests/test_measurement_qualification.py::test_fifty_sample_campaign_reaches_qualified_through_the_canonical_chain
    tests/test_measurement_qualification.py::test_forty_nine_new_samples_plus_the_historical_one_equal_fifty
    tests/test_measurement_qualification.py::test_gate_q1_claim_plane_is_isolated
    tests/test_measurement_qualification.py::test_gate_q2_candidate_boundary_rejects_measurement_qualification
    tests/test_measurement_qualification.py::test_multi_sample_aggregate_drives_the_economic_edge_criterion
    tests/test_measurement_qualification.py::test_multi_sample_negative_aggregate_fails_the_criterion
    tests/test_measurement_qualification.py::test_multi_sample_research_result_carries_authorized_aggregate
    tests/test_measurement_qualification.py::test_multi_sample_without_aggregate_artifact_is_fail_closed
    tests/test_measurement_qualification.py::test_producer_is_fail_closed_without_an_authorized_threshold
    tests/test_measurement_qualification.py::test_producer_rejects_a_tampered_dataset_binding
    tests/test_measurement_qualification.py::test_producer_rejects_unknown_evidence
    tests/test_measurement_qualification.py::test_producer_requires_a_measurement_only_claim_boundary
    tests/test_measurement_qualification.py::test_qualified_is_reachable_only_through_an_authorized_threshold
    tests/test_measurement_qualification.py::test_reference_verification_binds_upstream
    tests/test_measurement_qualification.py::test_store_is_append_only
    tests/test_measurement_qualification.py::test_threshold_fingerprint_is_provenance_only
    tests/test_measurement_qualification.py::test_threshold_measurement_contract_binding_is_enforced
[R] tests/test_p5_continuity.py::test_init_anchors_chain_on_real_evidence
[R] tests/test_phase13_accumulate.py::test_e2e_excludes_unfinished_bar
[R] tests/test_production_evidence_wiring.py::test_provider_feeds_certified_first_order_candidate
[R] tests/test_production_evidence_wiring.py::test_provider_low_ci_returns_uncertified
[R] tests/test_production_evidence_wiring.py::test_provider_returns_certified_evidence
    tests/test_small_live_config.py::test_build_live_app_uses_tmp_data_dir_only
[R] tests/test_vs02b_real_research_foundation.py::test_n5_tampered_artifact_fails
[R] tests/test_vs02b_real_research_foundation.py::test_t2_replay_and_run_from_real_data
[R] tests/test_vs02b_real_research_foundation.py::test_t8_qualification_insufficient_honest
[R] tests/test_vs02c_claim_plane.py::test_t4_verdict_to_qualification
    tests/test_wave2a.py::test_load_panel_bars_real
```
