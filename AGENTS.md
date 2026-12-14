# AGENTS.md — Engineering Collaboration & Governance Rules

> **文档角色**：本文件定义 SigForge 的工程协作规范、保护边界、审批闸门与文档持续同步规则。
> **文档导航**：
> - **[docs/README.md](docs/README.md)**：全项目文档总索引、单一事实源（SSOT）矩阵与文档长效治理规范。
> - **[AGENTS.md](AGENTS.md)**（本文件）：工程协作、治理规则、保护边界、STOP 条件、测试与文档同步规范。
> - **[CLAUDE.md](CLAUDE.md)**：CLI 命令、运行环境（`.venv` / ARM64）、详细编码约定、API 鉴权细则与禁忌清单。
> - **[DESIGN.md](DESIGN.md)**：系统技术设计、真实架构、源码路径、调用链、数据/验证合同与已知技术债（含 Part II 前端视觉设计系统）。
> - **[PRODUCT.md](PRODUCT.md)**：产品定位、核心用户工作流与按状态分级的能力清单。
> - **[docs/ROADMAP.md](docs/ROADMAP.md)**：统一项目演进路线图、里程碑与遗留未决事项。
> - **[docs/governance/CHANGE-LEDGER.md](docs/governance/CHANGE-LEDGER.md)**：重要变更与 Human Gate 审计台账。
> - **[docs/adr/](docs/adr/)**、**[docs/system-knowledge/README.md](docs/system-knowledge/README.md)** 与 **[docs/history/](docs/history/)**：架构决策、领域知识库与结构化历史总结。

---

## 1. 项目定位与核心原则

SigForge 是本地单用户 Crypto Alpha OS（Python 包 `sigforge` + React 前端），包含两条严格隔离的主线：

- **Research 主线**：`data → replay → run → measurement → evidence → claim → qualification → certification`
- **Production 主线**：`authority → decision → intent → C06/C07/C08 → OMS → venue → truth`

**最高铁律**：
1. **研究永远不直接授权下单**。真实下单必须满足持久化 canonical `Decision` + 有效授权（D7）+ C06/C07/C08 + attempt + venue readiness + 人工批准（或处于有效期内、所有者签字的限时实验交易器范围例外 `docs/governance/2026-11-05-experimental-live-unattended-scope.json`）。
2. **四种 Truth 严格分离**：`Research Truth`、`Economic Truth`、`Execution Feasibility`、`Execution Truth` 互相独立，严禁混为一谈。`Signal ≠ Prediction ≠ StrategyDecision`；`UNKNOWN`、`INSUFFICIENT`、`NOT_RUN` 永不渲染或判定为 `PASS`；没有真实成交不做经济绑定；fixture 永远不能冒充真实数据。
3. **默认沟通语言**：简体中文；代码、标识符、路径、命令输出保持原文。

---

## 2. 开发、Git 与只读（READ-ONLY / ZERO-WRITE）协作规则

- **开工必查基线**：任何任务开始前必须先检查 `git status`、当前分支（默认 `integrated`）、HEAD commit、工作区改动与未跟踪文件。
- **保护用户 WIP**：禁止 `git reset`、`git restore`、`git clean`、`git stash`、`git add .` / `-A`、`git commit -a`，禁止删除或覆盖未跟踪文件、`data_runs/`、`artifacts/` 或其他用户 WIP。仅允许按显式路径 stage（`git add -- <paths>`）。
- **READ-ONLY / ZERO-WRITE 任务约束**：凡任务声明为只读/审计模式，严禁修改/创建/删除/格式化任何文件、数据库或缓存；读取 SQLite 必须使用 `mode=ro` URI；执行 Python 检查需带 `-B`（禁止生成 `__pycache__`）；不得运行可能写入缓存、报告或数据库的测试。
- **复用优先，拒绝造轮子**：复用既有 canonical 原语与合同，**不得新建第三套 Research Entry**，**不得新建 `UnifiedPortfolioBacktester` 或第三套统一回测框架**，**不得新建重复的 Cost Registry/Enum**。

---

## 3. 保护边界：Frozen Zone、Evidence Freeze 与历史合同

### 3.1 Frozen Zone（CI `BLOCK` 级零 diff 保护）
依据 `config/governance.yaml`，以下 6 条路径未经明确 Human Gate 授权**严禁任何改动**：
- `src/sigforge/layer5_execution/`
- `src/sigforge/core/config/binance_env.py`
- `src/sigforge/core/secrets/`
- `src/sigforge/application/live_preflight.py`
- `config/small_live/`
- `config/soak_demo/`

同时受 `config/governance.yaml` 强制约束：`import_cycle_ceiling.max_largest_scc_size <= 3`（`HG-BATCH-1026D`），不得新增反向架构依赖边；`contracts/` 严禁 import `layer*` 或 `application`。

### 3.2 Evidence Freeze（`FREEZE-2026-11-05`，有效期至 `2027-01-31`）
依据 `docs/governance/2026-11-05-evidence-freeze-decision.md`，以下模块**停止开发、不接入主线**（到期无正向证据统一移出；HAR-RV `layer2_forecast/volatility*.py` 与 `application/volatility_sizing.py` **不在**冻结范围内）：
- AI 决策管线：`layer3_research/`、`layer3_scenario/`、`layer4_decision/`、`layer6_memory/`、`intelligence/`、`research_advisory/`、`plugins/`、`layer2_graph/`、`application/{decision_pipeline,profile_router,factory_cognitive}.py`、`application/strategy_engine/`。
- 无资格预测模型：`layer2_forecast/models/{kronos,chronos2,timesfm_runtime,timegpt,ml_direction,event_market,macro}.py`，以及 `regime_router.py`、`regime_engine_v3.py`。
- 未评估自适应：`layer7_evolution/bandit/`、`layer7_evolution/online_governance.py`、`layer7_evolution/alpha/{optimizer_run,decision_service}.py`。
- `freqtrade/`。

### 3.3 禁止擅自改变的核心合同、策略身份与历史证据
- **策略身份与实盘授权**：保护当前生效的实验实盘策略——`S1`（`S1-COUNCIL-LOWVOL-1W`，已由 `CHG-2026-12-004`/`CHG-2026-12-005`/`UNIT-WITHDRAWAL-2026-12-03` 与已撤回的 `H-LOWVOL-1W` 正式脱钩）、`S2`（`S2-TSMOM-VT-1W`）、`S4`（`S4-NEWPERP-FADE`）。未经所有者批准，不得修改其参数、策略逻辑、运行入口、授权范围或历史证据。
- **Phase 2–5 已关闭合同**：不得修改或破坏 Phase 2（`phase2_single_contract` 研究时钟）、Phase 3（`simulation_ledger.py`）、Phase 4（`index20_fixed_trend.py`）、Phase 5（`index20_pit_trend.py`）的关闭合同、周度收益公式及 `1e-9` 锚点回归容差。
- **历史证据与锁文件不可变**：不得修改、移动或重生成预注册锁文件、`docs/research/` 与 `docs/audits/` 既有证据、`docs/registries/confirmatory_tests.json` 既有记录；不得放宽受保护门禁阈值（`22/50/200/35/3`）；`P5` 连续性链保持 `P5_FAIL_CLOSED`；`EXPERIMENT0_REAL_EXECUTION_ENABLED` 保持 `False`。

---

## 4. Human Gate 与 STOP 条件

遇到以下任一情况，**必须立即 STOP**，如实报告冲突及原因，等待人工明确决定，严禁自行绕过：
1. 修改需求触及 Frozen Zone、Evidence Freeze、受保护门禁阈值或历史证据锁文件。
2. 涉及生产执行授权、资金额度、实盘/模拟盘开关、新增实盘采集器或修改公共持久化数据库 Schema。
3. 目标文件与用户未提交 WIP 冲突，或需要破坏既有 Phase 2–5 合同。
4. 遇到权限不足、数据缺失、证据矛盾或任务范围扩张，无法仅靠当前授权安全推进。

---

## 5. 测试与验证要求

- 详细测试命令见 [CLAUDE.md](CLAUDE.md)。修改代码后必须运行对应定向测试、治理检查（`python -m sigforge.governance check`）及受影响的 characterization 测试。
- 改动外部接口（CLI 命令、HTTP 路由、GET 响应结构）必须同步更新 `tests/characterization/golden/`。
- **禁止以历史测试冒充当前验证**：汇报测试状态必须明确区分 `CURRENTLY_VERIFIED` / `HISTORICAL_ONLY` / `NOT_RUN` / `BLOCKED`；未在当前 HEAD 运行的测试不得宣称通过。
- 文档类任务以静态路径、调用链与一致性核验为主，不为纯文档修改盲目触发全量测试或有副作用的运行。
- 隔离测试基线执行约定：默认串行执行，使用 `.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider`，设置 `PYTHONDONTWRITEBYTECODE=1`、`CI=1` 及仓库外 `TEMP`/`TMP`；禁止访问真实研究数据库时须显式 `--deselect` 标为 `READ_ONLY_ONLY` 的本地库用例（详见 `docs/audits/2026-12-06-batch0-test-baseline.md`）。

---

## 6. Documentation Synchronization & Project Knowledge Integrity

文档是工程交付的一部分，不是开发完成后的可选工作。

### 规则一：变更与文档同步
任何涉及以下内容的代码或配置变更，都必须检查对应文档是否需要更新：
- 模块职责或源码路径变化
- 新增、删除或修改系统入口
- 调用链和数据流变化
- 数据模型、接口或合同变化
- 参数、默认值和配置语义变化
- 研究流程、验证流程或产品工作流变化
- 权限、治理、Gate 或保护边界变化
- 已知限制、技术债和能力状态变化

文档更新应在同一任务中完成，不应无故推迟到后续任务。

### 规则二：按职责更新（SSOT 优先，禁止碎片化）
- 全项目权威文档地图与维护规范见 [docs/README.md](docs/README.md)。
- 工程规则、保护边界和协作方式变化：更新 `AGENTS.md`（若涉及 CLI/运行细节，同步核对 `CLAUDE.md`）。
- 架构、模块、路径、调用链和技术合同变化：更新 `DESIGN.md`。
- 产品能力与用户工作流状态变化：更新 `PRODUCT.md`。
- 演进路线、里程碑与未决事项变化：统一更新 `docs/ROADMAP.md`（**严禁**新建独立的 Roadmap、OI 表或阶段性计划目录）。
- 历史决策：优先更新现有 `docs/adr/`。
- 重要变更记录：优先使用现有 `docs/governance/CHANGE-LEDGER.md`。
- 审计结论：保留在现有 `docs/audits/` 审计文档体系中；退出活跃期的过程性文档须提炼并入 `docs/history/`，不得在仓库根目录或 `docs/` 下无序堆叠碎片文件。

不应将同一内容无差别复制到多个文档。

### 规则三：事实准确性
必须明确区分以下五种状态：
- `IMPLEMENTED`：有实际源码实现和可验证调用路径。
- `PARTIALLY_IMPLEMENTED`：仅实现部分流程、未完整接入主线或存在明确限制。
- `PLANNED`：规划中，尚未实现。
- `DEPRECATED`：已废弃或已进入冻结待移除清单，不再推荐使用。
- `NOT_VERIFIED`：当前缺少充分源码或运行证据，无法确认。

不得把代码文件存在等同于能力已经可用，不得把历史测试结果等同于当前验证通过，不得把规划描述成当前实现。

### 规则四：路径和调用链可验证
涉及源码路径、函数、类、配置项和调用链时，必须以当前仓库实际状态为依据。如果路径、函数或行为已经发生变化，必须同步修正文档；对于无法确认的内容，明确标记 `NOT_VERIFIED`。

### 规则五：保持知识一致性
- 同一概念应有明确的主要定义位置；其他文档通过引用或导航说明，不重复维护完整定义。
- 不得删除仍然有效的历史决策，不得静默覆盖历史研究结果或证据。
- 不得将不同回测引擎的统计和经济语义描述成完全一致。
- 不得将 Research、Economic、Execution Feasibility 和 Execution 四种 Truth 混为一谈。

### 规则六：任务关闭检查
每次开发任务结束前，必须逐项检查：
1. 是否需要更新 `AGENTS.md`？
2. 是否需要更新 `DESIGN.md`？
3. 是否需要更新 `PRODUCT.md`？
4. 是否需要更新 ADR、`CHANGE-LEDGER.md` 或审计记录？
5. 文档是否与代码、配置及实际调用链一致？
6. 是否存在尚未解决的文档差异？

任务报告必须明确说明：检查了哪些文档、修改了哪些文档、哪些文档没有修改及其原因、是否存在未解决的差异。若文档更新受 Frozen Zone、Evidence Freeze 或 Human Gate 限制，必须 STOP，不得绕过。

## 7. 普通研发任务的连续实施

在用户给定目标与本文件既有权限内，默认自主完成分析、实现、验证和必要文档同步。大任务先记录基线、可观察验收标准、依赖和独立回滚单位，完成一包即验证，失败先定位原因再复验。已通过且前置条件齐备的工作可继续，无需逐阶段请示。仅在有明确并行授权时分派独立工作，并隔离文件写入与测试资源。

按第 4 节立即停止触碰闸门的工作，记录影响范围、待决定事项及恢复条件。仅当其他工作与阻断项无依赖且授权清晰时继续。不得以拆包规避审批、以模拟代替证据，或将研发授权解释为生产、策略、数据迁移、提交或推送许可。

交接时在相应项目记录中保留提交与工作树差异、输入版本、执行命令、结果、未验证事项和下一个可执行步骤。链接原始证据的版本与摘要，原始日志、密钥、模型和大型数据不入库。只读任务仍按第 2 节零写入，在回复中交接。

## 8. 限定批量研究

HG-RESEARCH-AUTHORING-1111 在所有者明确批准的 [RC-20261213-01](docs/governance/2026-12-13-research-campaign.json) 范围内允许同一计划逐项领取，无需伪造逐规格批准。仅适用于绑定来源、协议、快照、目录和时间窗的单进程探索。先占用试次，失败或中断也不得重试。撤销、缺合同或指纹变化即停止。已完成的计划禁止重放。其他研究保持既有审批规则，生产授权不变。
