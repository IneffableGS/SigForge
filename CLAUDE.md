# SigForge 运行约定

变更遵守 [AGENTS.md](AGENTS.md) 的保护范围、只读限制、人工审批和验证要求。默认简体中文，代码与命令保留原文。

研究结论**永远不直接授权下单**。执行前提是：持久化的 canonical Decision + 有效 D7 + C06/C07/C08 + attempt + venue readiness + 人工批准（见 `docs/system-knowledge/41-research-to-production-boundary.md`）。

## 当前方向与证据冻结（所有者 2026-11-05）

- **方向 A"组合孵化"**（依据 `docs/research/2026-11-05-system-review.md`）：
  - 主线收窄为：数据（Data Vision 为主要历史来源）→ 因子研究（含机器学习因子，每个模型配置计入探索记账）→ 组合 → 签字风险包络下的执行 → 监控。
  - "验证"改为分阶段资金的持续验证。资金阶梯已由所有者批准（2026-11-05，CHG-2026-11-028；`docs/governance/2026-11-05-staged-capital-proposal.md`）：各策略的级别、权益、敞口上限和停止线写在生效的范围文件 `docs/governance/2026-11-05-experimental-live-unattended-scope.json` 里；进级由系统出报告、所有者转入资金并确认，AI 不能放开额度。有效期至 2027-01-31（CHG-2026-11-048），到期前复核续签。
- 冻结清单与例外见 AGENTS.md §3.2 及冻结决议。LLM 组件在 2026-11-25 试验结束后按证据判定，日期本身不授权解冻。
- 单笔方向的生产链路只维护、不扩建。新增实时采集器，必须有已预注册的假设需要它，并且公开归档里确实没有这类数据。

## 架构

```
接口层   cli/ (sf, argparse)   api/ (FastAPI + /api bridge)   tui/   workflow/
             │                       │  ▲ HTTP /api/* (Vite 代理 :3000 → :8000)
             ▼                       ▼  │
组合根   application/  ── factory.py 构建 SigForgeApp；用例服务、研究证据链、生产授权链
             ▼
领域层   layer0_universe → layer1_data → layer2_{forecast,factor,graph} → layer3_{research,scenario}
         → layer4_decision → layer5_execution 🔒 → layer6_memory → layer7_evolution（alpha/认证/promotion）
         另：experiments/ pilot/ research_data/ research_advisory/ intelligence/ plugins/ notifications/
             ▼
基础层   contracts/（pydantic 领域合同）  core/（配置、event bus、ccxt、secrets）  persistence/（SQLite）
治理     governance/（`python -m sigforge.governance check`，CI 执行）
前端     frontend/（React 19 + Vite 6 + Tailwind 4；状态集中在 src/context/SigForgeContext.tsx）
```

- 依赖方向：接口 → application → 领域 → 基础。现有代码里仍有少量受 Frozen Zone 约束的反向边（详见 `docs/history/refactor-and-open-issues-summary.md`）；**不要新增**。`contracts` 不得 import 任何 `layer*`/`application`（governance `architecture_boundary` 为 BLOCK）。
- `api/app.py` 中的根路径路由需要 API key。`/api` bridge 由 `api/frontend_bridge.py` 的 `mount_frontend` 挂载，按领域拆成多个路由模块：`bridge_pipeline`（决策管线）、`bridge_governance`、`bridge_lifecycle`、`bridge_research`、`bridge_research_catalog`（研究主线、因子库、策略与模型实验，只读）、`bridge_factor_proposals`（因子提案与停筛：读公开，提交、批准、拒绝、撤回、停筛都需要 key）、`bridge_research_authoring`（假设记录、策略规格与探索回测、模型实验、挖掘运行：读公开，写都需要 key；批准后在子进程里只运行一次，`application/research_runs`）、`bridge_notifications`；行情与只读账户在 `frontend_bridge.py` + `binance_market_contracts.py` / `binance_account_readonly.py`。
- 鉴权（`api/auth.py`）：`/api` 的 GET 默认公开，写操作都需要 key；`/api/binance/account`、`/api/binance/test-connection`、`/api/decision/pipeline`、`/api/notifications`、`/api/copilot`、`/api/attribution`、`/api/experimental`、`/api/audit` 即使是 GET 也需要 key。`POST /api/binance/order` 永远 403，真实下单只走 `POST /trade`（Frozen Zone + HITL）。唯一的限时例外：`application/experimental_live.py`（实验交易器，所有者签字的范围文件有效期内；代码使用 `docs/governance/2026-11-05-experimental-live-unattended-scope.json`，它取代了 2026-11-04 的 `.json` / `.md`），不得扩展到其他文件或用途。它服从后端 Kill Switch：只读交易运行时 `data/soak_demo/sigforge.db` 的安全快照，状态不是正常或读不到时停开新仓，平仓照常，恢复只经 Kill Switch 本身（`docs/governance/2026-11-10-experimental-kill-switch-proposal.md`）。OMS 页的平仓按钮经它执行（`POST /api/experimental/{env}/positions/{symbol}/close` 与 `/flatten`，只减仓、只平交易器自己的持仓、需重新输入确认，见 `docs/governance/2026-11-10-oms-close-positions-decision.md`）；浏览器仍不能开仓或加仓。
- bridge 的响应契约以本仓库 `frontend/` 读取的字段为准（字段名沿用最初 master 前端的命名；`origin/master` 已是 `integrated` 的旧祖先，不再有独立调用方）；种子数据或启发式算出的值，这里一律返回 null 并带 `source`，前端显示 "--"。新增或修改 bridge 字段时同步更新前端读取处和 golden。
- 前端通过 `frontend/src/utils/api.ts` 的 `apiFetch()` 调用后端，key 取自 `frontend/.env.local` 的 `VITE_SIGFORGE_API_KEY`（Vite 会把它编进包里，只适合本机单用户）。生产构建以 `/ui/react/` 为 base，由后端托管；旧的原生 JS UI 在 `src/sigforge/ui/static`，挂在 `/ui`。
- 决策管线分析依赖已训练的模型（先跑 `sf forecast-train`）；没有模型时按 fail-closed 返回错误，不会编造结果。
- **`docs/` 里有承重数据**：`docs/research/`、`docs/governance/`、`docs/registries/`，以及部分 `docs/audits/`、`docs/hardening/`、`docs/system-reconstruction/` 会被运行时代码和测试按路径读取并按字节哈希。`tests/characterization/test_docs_references.py` 负责守护这些引用。
- 文档总索引与 SSOT 规范见 `docs/README.md`，统一演进路线图见 `docs/ROADMAP.md`，领域知识库见 `docs/system-knowledge/README.md`（按任务读对应层文档，只验证与任务相关的事实）。ADR 在 `docs/adr/`，术语在 `docs/glossary.md`。

## 命令

```bash
pip install -e ".[dev,api,news,prediction]"        # 与 CI 相同的依赖组合
sf --help                                           # 或 python -m sigforge.cli.main --help
python -m sigforge.cli.main serve --port 8000       # API + /ui；Windows 上 `sf serve` 经 scripts/sf.ps1 转发
sf serve-trading --env demo                         # 交易运行时；mainnet 需 --env mainnet --confirm-live

# 测试（testpaths=tests，默认排除 embedding_integration）
pytest -q tests/test_x.py::test_name                # 单个测试
pytest -q -n 8 --dist load --timeout=900 -m "not windows_only and not embedding_integration" \
       --ignore=tests/test_tsfm_kronos_inference.py # 全量（约 8300 个，并行约 15 分钟）
pytest -q tests/governance                          # 治理测试
pytest -q tests/characterization                    # CLI 命令集、路由表、离线 GET 快照
python scripts/dev/regen_characterization_golden.py # 仅在有意改变外部接口时重生成并审查 diff

python -m sigforge.governance check --format json   # 治理检查（governance_state 依赖人工闸门，可能为 PENDING）
ruff check src tests scripts                        # lint（pyflakes 基线；scripts/ 历史脚本按文件豁免，配置在 pyproject.toml）
npm ci                                              # 仓库根目录，安装 Node API 的锁定依赖
npm run dev:api                                     # 回环 :3101，公开行情与探索研究
npm --prefix frontend ci                            # 安装 React 客户端的锁定依赖
npm --prefix frontend run dev                       # 回环 :3000，按路由分流至 Python :8000 和 Node :3101
npm run check:api                                   # Node/TypeScript 类型检查
npm run test:api                                    # Node 全套单测与研究契约测试（observationRoutes + server/__tests__）
python -m sigforge.cli.main serve --port 8001 --no-watch  # 分析后端（config/ + data/；ml-direction 在研究阶段准入）
cd frontend && npm run dev:research                 # :3001，/api 代理到 :8001（研究界面，页头显示"后端[分析配置]"）
cd frontend && npm run build                        # tsc --noEmit + vite build
cd frontend && npm test                             # vitest 单测
```

Node API 在根目录启动。`SIGFORGE_NODE_PORT` 可调整监听端口，Vite 端使用同一端口配置。探索写操作及策略构建器的会话、草案和回测接口验证与 Python 相同的 `SIGFORGE_API_KEY`，可由进程环境或根目录 `.env` 提供。`VITE_SIGFORGE_API_KEY` 仍由前端本机配置提供。Windows 运行 Node 测试时，可用 `SIGFORGE_PYTHON` 指定 `.venv\Scripts\python.exe` 以执行数值对照测试。

本机是 Windows ARM64：`.venv-arm64` 里装不上 `chromadb` / `pyarrow`（没有 ARM64 wheel），相关测试用 `pytest.importorskip` 显式跳过；完整基线用 x64 的 `.venv`（`.venv\Scripts\python.exe -m pytest ...`，后端服务也跑在它上面），CI 也会全部执行。

全量测试应当全绿。依赖本地 git-ignored 运行数据（`data/`、`data_runs/` 下的研究产物、universe 合同）的测试用 `tests/conftest.py` 的 `requires_local_data(...)` 标注，缺数据时显式 skip 并写明缺哪个路径；访问 `api.binance.com` 的测试加 `@pytest.mark.network`，设置了 `CI` 环境变量时跳过（CI 机房会被 Binance 451），本机照常运行、网络抖动时可能失败。xdist 下偶发的 worker crash 要串行复跑确认后再判定为回归。测试里不要读取真实 `.env`、当前日期或实时增长的本地库：注入 tmp 路径、`dotenv_path`、固定时钟。

## 约定

- Git：默认分支是 `integrated`（GitHub 默认分支；`origin/master` 是早期前端 TS 线，已完整包含在 `integrated` 中，不再开发）。只按显式路径 stage（`git add -- <paths>`）；commit 用英文 conventional commits；不 push、不 amend、不 rebase、不 reset/stash/clean，除非用户明确要求。保留未归属的 WIP、`data_runs/`、`artifacts/`。
- 改动外部接口（CLI 命令、HTTP 路由、GET 响应结构）时必须同步更新 `tests/characterization/golden/`，并在说明里写明。
- Truth 分离：Research / Economic / Execution truth 互相独立；Signal ≠ Prediction ≠ StrategyDecision；UNKNOWN、INSUFFICIENT、NOT_RUN 永远不会变成 PASS；没有成交就不做经济绑定；fixture 永远不能冒充真实数据。
- Fail-closed：没有默认交易环境；demo 不读 `BINANCE_API_KEY`；classic testnet 已退役（rc=3）。
- 命名：遵循 `docs/architecture/naming-conventions.md`。名称表达职责，不使用 Phase/Wave/Stage/P0–P5/L0–L7 等过程标签或层号；ADR/HG 等 ID 只作为括注引用；拒绝码、持久化 ID 等稳定技术码不改。新概念先在该文 §3 登记名称再使用。
- 复用现有 canonical 原语与合同，不另造第二套 identity/pipeline/框架；外部模型（Kronos、TimesFM 等）只是评估候选，不得绕过 qualification/certification/authority/risk。
- 汇报时区分 FACT、推断和 UNKNOWN；没跑的测试不能说通过。
- `rtk` 只是可选的输出过滤器；需要完整 diff、诊断或安全证据时用原生命令。
- `docs/` 中已删除的历史过程文档可在 tag `pre-refactor-baseline` 找到；历史文档里指向它们的链接不要改。

## 禁忌

- **Frozen Zone 零 diff**（CI 强制，除非任务明确授权具体路径）：`src/sigforge/layer5_execution/`、`src/sigforge/core/config/binance_env.py`、`src/sigforge/core/secrets/`、`src/sigforge/application/live_preflight.py`、`config/small_live/`、`config/soak_demo/`。
- 不改阈值或门禁来让测试通过（22/50/200/35/3 等受保护阈值的变更需要 Human Gate 加 `docs/governance/CHANGE-LEDGER.md` 记录）；`PRODUCTION_MIN_EDGE_BPS` 必须留在 `layer7_evolution/alpha/production_contract.py`（`config_invariant` 按字面量读取）。
- 不修改、不移动、不重新生成历史证据（preregistration、lock、`docs/research`、`docs/audits` 证据）；不重跑 H03；不改写 git 历史。
- 研究代码不下单；AI 不能替代必需的人工批准（D7 `approved_by`、grant `granted_by`）。
- `cli/experiment_operator.py`（旧入口 `cli/experiment0.py` 是别名）的 `EXPERIMENT0_REAL_EXECUTION_ENABLED` 保持 `False`；只有在 `docs/governance/` 里有记录在案的 Human Gate 决定后才能打开。
- P5 连续性链已经 `P5_FAIL_CLOSED`，不得补录、重建或自动重开；新链必须先有人工批准记录，再执行 `scripts/p5_continuity_supervisor.py init`。
- 不要 `git add .` / `git add -A` / `git commit -a`。
- 不要删除或搬动被代码引用的 `docs/` 文件，除非同步修改读取它的代码。

## 离线恢复与部署预检

仓库根目录下使用虚拟环境 Python。将临时目录设在仓库外，运行 `python -I -B tools/ops/sqlite_snapshot.py self-test` 仅演练合成 SQLite 恢复。`python -B tools/ops/remote_preflight.py` 只测匿名请求在中间件的分流，附加 `--bundle <隔离构建目录>` 可扫描静态资产。预检固定阻断远程发布，退出码 2 不得替换为成功。详见[运维说明](docs/ops/offline-recovery.md)。跨阶段实施、停手和交接见 [AGENTS 第 7 节](AGENTS.md)。

### 隔离公共观察

仅在有效采集授权内用 .venv 的 Python 3.11+ 执行 `python -I -X utf8 -B tools/ops/public_market_capture.py <全新仓库外目录> --seconds 60`。限 BTCUSDT、ETHUSDT，无需账户或环境密钥。单次 1–900 秒，上限 128 MiB，所有运行共享授权时长和存储上限，运行前复核已有用量。浏览器安全上下文选择 live.json，停止后可回放按合约生成的 JSONL 摘录。原始文件不得入库。异常退出以最后接收时刻和进程状态核验，不凭 RUNNING 字段判活。

### V1 候选运行入口

已耗用的计划勿重跑。读取完成制品用 `sigforge.application.campaign_report.observation(Path(root))`。离线检查历史锁来源与加性 AST 兼容性用 `python -B tools/ops/verify_lock_origins.py`（底层模块 `application/lock_provenance.py`，不修改任何历史锁文件）。仅在新获准的隔离目录运行 `python -IB tools/ops/public_market_capture.py <directory> --seconds 120 --rolling`，不得加载账户环境。多资产共享资金探索引擎位于 `layer7_evolution/research/shared_capital_portfolio.py`，时间戳历史合约精度注册表位于 `layer7_evolution/research/historical_precision.py`（禁止用当前 `exchangeInfo` 回填历史窗口；HG-4 已在 `D:/SigForge-V1/research-rc2/` 落地 `RC-20261214-01` 与 `2026-12-14` 前向精度快照，原始 RC.1 产物保留于 `D:/SigForge-V1/research/`）。机器可验证预授权与自主执行协调位于 `application/autonomous_preauth.py`（`paper` 平面开箱可用；`demo`/`mainnet` 平面须携带已批准的 `frozen_zone_gate_id="HG-RC2-AUTONOMOUS-1214-FZ"` 并经 `live_preflight`、`PreAuthExecutionEvaluator`、执行真相与 ADR-0515 I6 校验，默认 `None/False` 不改变 S1/S2/S4 或既有 `small_live`/`soak_demo` 配置）。私有观察节点通过 `application/factory.py::build_observer_app` 与 `deploy/rc/serve.py` 启动（零模型训练、零冻结认知链），离线冷安装与回滚见 [部署说明](deploy/rc/README.md)，RC.2 验证记录见 [RC.2 交付记录](docs/audits/2026-12-14-rc2-delivery.md)。

### 截面多尺度研究的离线复核

从隔离候选根运行。用权威解释器、候选 `src`、外部临时目录和单线程数值库。[输入恢复记录](docs/audits/2026-12-20-cs-mapt-data.md)列出已授权数据与复核环境。下列检查仅读入固定摘要、已恢复文件或构造样本。第二条需在该宿主保留完整外部版本，不访问网络或运行策略。

```powershell
$python = 'D:\SigForge\.venv\Scripts\python.exe'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
$env:CI = '1'
$env:TEMP = 'D:\SigForge-cs-mapt-recovery-20261220'
$env:TMP = $env:TEMP
$env:OPENBLAS_NUM_THREADS = $env:MKL_NUM_THREADS = $env:OMP_NUM_THREADS = '1'
& $python -B -X utf8 -m pytest -p no:cacheprovider -q tests/test_mapt_readiness.py tests/test_mapt_pair_proposal.py tests/test_mapt_baseline_pair.py tests/test_mapt_pair_intervals.py
if ($LASTEXITCODE) { throw 'research checks failed' }
& $python -B -X utf8 -c "import os, pathlib, collections, scripts.research.assess_mapt_readiness as q; a=q.assess(pathlib.Path(os.environ['TEMP'])); print(a['verification'],collections.Counter(x['data'] for r in a['models'].values() for x in r.values()))"
```

核对 [实验草案](config/research/cs_mapt_first_pair.json) 的文件和规范 JSON 两种指纹。没有具体批准与有效输入时不调用审批、运行或重试接口。全量测试需另用隔离空数据副本与外置测试目录，阻断非本机网络。部分未标网络的用例会尝试真实行情请求，仅设置 `CI=1` 无法保证离线。

### 隔离市场观察和研究草案

在隔离研究树根目录执行 `npm ci` 和 `npm run dev:api`。Node 默认监听 `127.0.0.1:3101`，可在该进程配置 `SIGFORGE_NODE_PORT`。仅在隔离 Python 服务进程把 `SIGFORGE_OBSERVATION_PORT` 设为相同端口。两个进程使用相同的 `SIGFORGE_API_KEY`。草案持久化可通过 Node 的 `SIGFORGE_STRATEGY_BUILDER_DIR` 指向隔离目录。输入和日志不得纳入生产目录。Python 端未配置观察端口时返回 503，上游失联时返回 502。配对状态读取由 Python 直接提供。

Node 的定向命令为 `npm run check:api` 和 `npm run test:api`。两者只覆盖环回路由、兼容登记及本地草案，无收益试次。
