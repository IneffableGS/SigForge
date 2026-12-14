# SigForge V1.0 RC.2 集中缺陷修复、能力收口与发布验收报告 · 2026-12-14

> **定位**：基于 [RC.1 独立审计报告](2026-12-14-rc1-independent.md) 开展的全部 P0/P1 集中缺陷修复、V1.0 核心能力收口、跨平台全量回归、Linux 离线冷安装/升级/回滚/mTLS 验证与 V1.0 发布就绪评估。
> **基线**：起始独立审计提交 `c3431e3c`；RC.2 代码候选 `2465ab62813d9e9623bd833928ec81d63673cc77`（6 个本地分组代码提交 `1a5046d1` 至 `2465ab62` + 本次文档收口提交，未执行 `git push`）；既有 18 项用户 WIP、`Frozen Zone`、`Evidence Freeze`（`FREEZE-2026-11-05`）、`S1/S2/S4`、Phase 2–5 关闭合同、历史预注册锁文件及 `D:/SigForge-V1/research/` 既有 326 项 RC.1 产物全部零改动。

## 1 · 正式 V1.0 发布就绪评估（五维判定）

| 评估维度 | RC.1 判定 | RC.2 判定 | 核心依据 |
|---|---|---|---|
| **Engineering Readiness** | `FAIL` | **PASS** | Windows 全仓 `10,399 passed / 0 failed`（单次干净隔离全仓），Linux 全仓 `10,384 passed / 0 failed`（单次干净隔离全仓），Windows 专属 `8 passed / 0 failed`，前端 `53 files / 378 passed + TSC + Vite`，治理/Characterization `165 passed / 0 failed`，Ruff `0 issues`，静态 BLOCK 治理项全部 PASS。 |
| **Research & Financial Validity** | `PARTIAL` | **PARTIAL (`ENGINEERING_READY_NO_ALPHA`)** | 关闭全部计算语义缺陷（R02/R03/R04），新增真正多资产共享资金组合引擎与带时间戳历史精度注册表（缺历史档案的 8 标的 64 规格保持诚实阻断），完成 RC.1→RC.2 只读语义差异复算；但 326 项历史探索与 12 标的组合探索均无统计显著正 Alpha，新正式确认性/盲测研究需独立所有者计划授权。 |
| **Autonomous Trading Readiness** | `FAIL` | **PARTIAL (`PAPER_READY_LIVE_BLOCKED`)** | 关闭 P0 T01 与 P1 T02，建成 Paper 平面机器可验证预授权合同、整账户风险约束、Kill Switch 只减仓降级、崩溃恢复自动挂起及完整成本归因并完成 E2E 与真实盘口回放验证；但实盘（Demo/Mainnet）免逐笔 HITL 自主执行与 Frozen Zone（`layer5_execution/`）接线未获专项 Human Gate，保持阻断。 |
| **Cloud Deployment Readiness** | `FAIL` | **PARTIAL (`PACKAGE_READY_REMOTE_BLOCKED`)** | 关闭 P1 D01/D02 与 P3 B01，建成可复现 RC.2 发布包（`1,403` 文件）及 arm64/x86_64 各 86 项纯二进制轮包，通过无特权断网 Linux 冷安装、`pip check`、升级、原子回滚、零模型/零 DB 启动隔离与 mTLS 冒烟；但因缺少获准海外云主机/远端凭据/生产 CA，远端云部署与真实 72 小时长稳运行为 `BLOCKED / NOT_RUN`。 |
| **Overall Release Readiness** | `FAIL` | **BLOCKED (`RC2_ENGINEERING_COMPLETE_EXTERNAL_AND_GOV_GATES_OPEN`)** | 全部工程与 P0/P1 缺陷已闭环，但仍受 4 项硬性外部/治理闸门阻断（`P5_FAIL_CLOSED`、海外主机与 72h 实测、实盘 Frozen Zone Human Gate、新研究授权），**不标记为 `READY_FOR_RELEASE`**，提请所有者审阅 §8 最小审批清单。 |

---

## 2 · RC.1 全部 P0/P1（及 P2/P3）缺陷逐项关闭清单

| 编号 | 级别 | RC.1 状态 | 根因摘要 | RC.2 修复实现与提交 | 关闭状态 | 复验证据 |
|---|---|---|---|---|---|---|
| **T01** | **P0** | `FAIL` | `paper_portfolio_budget.py` 的 `reserve()`/`begin_submission()` 仅遍历已配置 `scopes`，漏检范围外（如 `SOL/USDT`）账户持仓。 | `1a5046d1`：新增 `_whole_account_positions()` 覆盖交易所返回全部非零持仓，任何未登记/超范围仓位拒绝 `UNTRACKED_INVENTORY:OUT_OF_SCOPE:<sym>`。 | **CLOSED (PASS)** | `tests/test_rc2_p0_p1_remediation.py::test_t01_out_of_scope_symbol_position_blocks_submission` + 全仓回归 PASS |
| **T02 / T03** | **P1** | `PARTIAL / NOT_COMPARABLE` | 保护单仅检查 ID/`reduceOnly`，未核验方向/数量/触发价边界；按止损比预留未含跳空与双向手续费；结算缺多笔成交/费用/Funding；Paper 自主执行仅散落测试。 | `1a5046d1`：新增 `_verify_protective_orders()`、`_worst_case_risk()`（含 `gap_buffer_bps` + `2*fee_bps`）、`reconcile_account()`、多笔/成本化 `settle_flat()`；新建 `application/autonomous_preauth.py` 完成 Paper 平面机器可验证预授权与自主协调器。 | **CLOSED FOR PAPER (LIVE BLOCKED)** | `tests/test_autonomous_paper_e2e.py`（3 项 E2E/故障注入 PASS）+ Linux 真实盘口回放 `+0.0087540 USDT` PASS |
| **R04** | **P1** | `FAIL` | `stat_arb_backtest.py` 存在 6 例 `stop_z` 后同柱同方向重入，交易表记平再开但成本仅计前后权重净差（0.073 bp vs 17 bp）；水平价格回归 beta 直接作名义权重语义模糊。 | `9aab6dda`：强制 `stop_cooldown_bars >= 1`、`require_reset_after_stop`，禁止任何退出后同柱重入及 `|z| >= stop_z` 开仓；平+开按全腿换手（`close_turnover + open_turnover`）计费；新增显式 `hedge_weight_mode`（`notional_normalized` / `price_beta_units`）。 | **CLOSED (PASS)** | `test_r04_stat_arb_forbids_same_bar_reentry_and_charges_full_turnover` PASS；20 对复算 `stop_reopen_same_bar_rc2 = 0`（原 6） |
| **R02 / R03** | **P1** | `PARTIAL` | `intraday_backtest.py` 在 `signal_reverse_exit` 与 `end_of_sample` 出口遗漏 `partial_fills`（302 笔）；4,637 笔反向信号在同柱收盘成交；跨日部分止盈无法逐日归因。 | `9aab6dda`：统一 `_position_accounting_metadata()` 在全部 6 条出口保留 `partial_fills`/`fill_legs`/`execution_timing`；`dual_tsmom` 启用 `signal_exit_timing="next_bar_open"`（默认保留 `same_bar_close_legacy` 以保护 Phase 2 关闭合同）；新增 `daily_cashflow_attribution` 分腿日归因。 | **CLOSED (PASS)** | `test_r02_r03_*` PASS；96 项动量复算 `missing_partial_fills = 0`（原 302）、`same_close_signal_reverse = 0`（原 4,637） |
| **R05** | **P1** | `NOT_COMPARABLE` | 缺少真正多资产共享资金组合引擎、历史合约精度时间戳机制与 64 项精度阻断审计。 | `9aab6dda`：新增 `shared_capital_portfolio.py`（`shared_capital_portfolio/1`，同步时钟、次柱开盘、统一资金预算、动态权重、Funding 结算日历、部分成交、终端清仓、2x 成本、DSR/Block Bootstrap）与 `historical_precision.py`（对缺历史档案的 8 标的 64 规格诚实报 `BLOCKED_MISSING_HISTORICAL_PRECISION`，严禁回填现行 `exchangeInfo`）。 | **ENGINEERING CLOSED (64 SPECS HONESTLY BLOCKED)** | `tests/test_shared_capital_portfolio_and_precision.py` PASS；12 标的探索复算（`-52.28%`）见 §3 |
| **G01** | **P1** | `FAIL` | 两项 `test_run_single_evaluations_amended.py` 调度测试因 `risk_metrics.py` 追加函数导致整文件 SHA 漂移而返回 2。 | `4936193a`：新增 `application/lock_provenance.py`，在不改动任何历史锁文件的前提下，核验锁定 15 个文件在原始 Git 提交（`e6bb89a4`）完全一致、锁内全部单元已正式撤回（`UNIT-WITHDRAWAL-2026-12-03`）、且 `risk_metrics.py` 原有顶级函数（`sharpe`/`max_drawdown`/`calmar`）AST 完全一致；篡改锁/错提交/改原函数/活跃单元漂移一律 fail-closed。 | **CLOSED (PASS)** | `test_run_single_evaluations_amended.py` + `test_g01_*` 双平台 PASS；`verify_lock_origins.py` 输出 `ORIGIN_COMPATIBLE_WITHDRAWN` |
| **G02** | **P1** | `BLOCKED` | `P5` 连续性链 2026-08-31..09-03 缺失保持 `P5_FAIL_CLOSED`。 | 按治理铁律保持 `P5_FAIL_CLOSED`，不伪造或重建历史证据。 | **PRESERVED (`BLOCKED` BY DESIGN)** | `python -B -m sigforge.governance check`：`exit_code=0`，所有静态 BLOCK 项 PASS，仅 `governance_state=PENDING` |
| **D01** | **P1** | `FAIL` | `deploy/rc/linux.txt` 固定 `sympy==1.14.0` 与 `mpmath==1.4.1` 冲突（sympy 要求 `<1.4`）、漏固定 `MarkupSafe`、含 sdist-only `sgmllib3k==1.0.0`；无原子回滚脚本。 | `6d191433`：固定 `mpmath==1.3.0`、`MarkupSafe==3.0.3`、移除 `sgmllib3k`；`install.sh` 支持离线 `WHEELHOUSE` 与 `previous.target` 记录；新增 `deploy/rc/rollback.sh` 原子回滚并校验旧版 `SHA256SUMS` 与 `pip check`。 | **CLOSED (PASS)** | arm64 & x86_64 各下载 86/86 纯二进制轮包；无特权断网 Linux 冷安装→`pip check`→升级→回滚→`pip check` 全 PASS |
| **D02** | **P1** | `FAIL` | `deploy/rc/serve.py` 启动私有观察节点时误走 `factory_cognitive.py` → `training/bootstrap.py`，创建 5 个 SQLite DB 与 3 个合成模型 `.joblib`。 | `6d191433`：新增 `factory.py::build_observer_app()`（零认知链、零模型训练、零 DB 创建），`serve.py` 切至 `build_observer_app()`，`smoke.py` 增补零 `.joblib`/零 `.db` 断言。 | **CLOSED (PASS)** | 冷装 `smoke.py` 启动 `2.78s/2.77s`（原 `13.39s/9.59s`），RSS `239.8 MB`（降 45%），0 `.joblib` / 0 `.db` |
| **D03** | **P1** | `PARTIAL` | 缺海外云主机、跨机证书轮换与 72 小时长稳实测。 | 本机完成冷装、mTLS 拒无证/拒越权、SQLite 备份恢复、强杀重启及原子回滚；公网暴露与 72h 实测需获准海外主机。 | **PARTIAL (`REMOTE_BLOCKED`)** | 见 §6；无获准海外主机，72h 实测诚实标记 `NOT_RUN` |
| **M01 / M02 / M03** | **P1 / P2** | `PARTIAL` | BTC 高频期 947 ms 固定轮询产生原始逐笔缺口且缺结构化对账；未暴露头部裁剪/延迟/覆盖指标；前端生命周期与实时质量展示不全。 | `506f3d0b`：`public_market_capture.py` 增加自适应高频轮询（`0.20s/0.35s/0.75s`）、结构化 `raw_trade_gaps` 与 `aggTrade [f, l]` 对账（`fabricated_from_agg=False`，`UNRECOVERABLE_PUBLIC_GAP`）、`head_clipped_agg_trades`、`book_ready_ms` 及 `quality.json`；前端 `PublicFeed` 解析展示覆盖率/裁剪/重连/延迟并加固 `AbortController` 卸载清理。 | **CLOSED (PASS)** | `test_m01_m02_*` + `PublicFeedQuality.test.tsx` PASS；Chromium E2E 16 轮 95.7s：DOM `1692→1692`、listeners `224→224`、GC 堆 `6.16→6.44 MB`、0 错误 |
| **E01 / B01** | **P2 / P3** | `PARTIAL` | Windows 隔离全仓首轮因环境/时钟/git 配置散落失败；`package.py` tar 元数据未归一化。 | `6d191433` + `2465ab62`：`package.py` 归一化 tar `mtime=0/uid=0/gid=0`；`FoundationProvenanceResolver` 支持 `clock` 注入修复跨日重放过期缺陷；Windows 在单次干净隔离全仓跑出 0 失败。 | **CLOSED (PASS)** | Windows 干净全仓 `10,399 passed / 0 failed`；Vite `dist` & `dist2` 一致，`rc2.tar.gz` 确定性构建 |

---

## 3 · 受影响研究结果的 RC.1 → RC.2 只读语义差异与经济真实性评价

> 复算完全以 `mode=ro` 读取 `D:/SigForge-V1/research/` 原始快照并写入仓库外临时制品 `C:/Users/LBW_R/AppData/Local/Temp/SF-RC2-Verification/semantic_diff.json`，**未修改 `D:/SigForge-V1/research/` 任何文件**（最新文件修改时间仍为 `2026-12-14 01:18:23 UTC`）。

| 实验组 | 指标 | RC.1 原值 | RC.2 修复后复算 | 差异与经济结论 |
|---|---|---:|---:|---|
| **20 组配对对照（R04）** | `stop_z` 后同柱重入次数 | 6 | **0** | 同柱重入与净差计费失真已彻底消除 |
| 20 组配对对照 | 收益变化组数 / 正收益组数 | — / 8 | **9 / 8** | 9 组因止损冷却与满额双向换手费用变化 |
| 20 组配对对照 | 留出收益中位数 | `-5.325146%` | **`-5.471728%`** | 修复后中位回报更负（`-14.66 bps`），无虚假 Alpha |
| **96 项动量规格（R02/R03）** | TP1 交易缺 `partial_fills` 数 | 302 | **0**（共 8,105 笔 TP1） | 所有出口（含反向信号/样本末）100% 保留分笔成交元数据 |
| 96 项动量规格 | 同柱收盘反向退出笔数 | 4,637 | **0** | 全部反向信号改为次柱开盘执行（`next_bar_open`） |
| 96 项动量规格 | 收益变化规格数 / 正收益数 | — / 25 | **88 / 25** | 88 项因次柱开盘执行产生差异 |
| 96 项动量规格 | 留出收益中位数 | `-5.918338%` | **`-5.921383%`** | 仍呈显著负中位回报，确认无有效动量 Alpha |
| **12 标的共享资金组合探索（新增）** | 总回报 / 2x 成本总回报 | — | **`-52.2784%` / `-75.1081%`** | 初始 100,000 → 期末 47,721.57 USDT；7,848 笔成交 + 9 笔终端清仓；手续费 28,468.17 + 滑点 19,927.72 USDT；DSR p=0.9998，诚实反映高频换手成本侵蚀 |
| **64 项历史精度阻断动量规格** | 覆盖状态 | 阻断（缺精度） | **继续阻断 (`BLOCKED_MISSING_HISTORICAL_PRECISION`)** | 经核验本地无 `1000PEPE/AAVE/ENA/PUMP/TAO/UNI/WLD/ZEC` 2026-09..11 时间戳精度档案，严禁回填当前 `exchangeInfo` |

---

## 4 · 全量回归与验证矩阵（`CURRENTLY_VERIFIED` @ `2465ab62`）

| 验证项 | 环境与范围 | 状态 | 结果摘要 | 证据路径 |
|---|---|---|---|---|
| **Windows 全仓 Python** | 干净隔离克隆 `repo2` @ `2465ab62`，`-n 4 --timeout=300` | **PASS** | `10,399 passed, 0 failed, 0 errors, 147 skipped`（XML `tests=10557`，含 11 subtests），耗时 `453.25s` | `%LOCALAPPDATA%/Temp/SF-RC2/rc2-windows-final.xml` |
| **Linux 全仓 Python** | WSL2 Ubuntu 24.04.3 aarch64 chroot（UID 65534，`/proc` 挂载）@ `2465ab62`，`-n 4 --timeout=180` | **PASS** | `10,384 passed, 0 failed, 0 errors, 152 skipped`（XML `tests=10547`，含 11 subtests，41 warnings），耗时 `253.01s` | `%LOCALAPPDATA%/Temp/SF-RC2/rc2-linux-final.xml` |
| **Windows 专属测试** | `tests/` `-m windows_only` | **PASS** | `8 passed, 0 failed, 20 deselected`（`21.51s`） | 会话 `task-347` |
| **RC.2 P0/P1 定向回归与 E2E** | `test_rc2_p0_p1_remediation` + `test_autonomous_paper_e2e` + `test_shared_capital_portfolio_and_precision` + `test_run_single_evaluations_amended` + `test_authority_restart_replay` | **PASS** | `27 passed, 0 failed`（`18.73s`） | 会话 `task-581` |
| **治理 + Characterization** | `tests/test_governance*` + `tests/characterization/` | **PASS** | `165 passed, 0 failed`（`78.85s`） | 会话 `task-334` |
| **SigForge Governance CLI** | `python -B -m sigforge.governance check` | **PASS (STATIC) / PENDING (P5)** | `exit_code=0, warn_findings=0`，全部静态 BLOCK 项 PASS；仅 `governance_state=PENDING`（`P5_FAIL_CLOSED`） | 会话 `task-471` |
| **历史锁来源离线校验** | `python -B tools/ops/verify_lock_origins.py` | **PASS** | `h-lowvol-1w`: `ORIGIN_COMPATIBLE_WITHDRAWN` (15/15)；`unit-amendment`: `WORKTREE_EXACT` (9/9)；其余 2 批保持 `INCOMPATIBLE_DRIFT` | 实测输出（`LOCK_RC=0`） |
| **Ruff 代码检查** | `ruff check --no-cache src tests scripts tools deploy/rc`（干净 `repo2`） | **PASS** | `All checks passed!`（`0` 问题） | 实测输出（`RUFF_PATH_RC=0`） |
| **前端全量（TSC + Build + Vitest）** | 干净克隆（零 WIP），`tsc --noEmit` + `vite build` + `vitest run` | **PASS** | `53 / 53 files, 378 / 378 tests passed`（`27.33s`），`tsc` 与双份 `vite build` PASS | 会话 `task-322` |
| **Chromium 工作台 E2E** | Playwright 本地拦截 + 实时 `PublicFeed` + 326 项 campaign | **PASS** | `live_quality_verified=true`（BTC 97.51%/288ms，ETH 100.00%/221ms），326 行 0 误差，16 轮 95.7s DOM `1692→1692`、listeners `224→224`、堆 `6.16→6.44 MB`、0 错误 | `%LOCALAPPDATA%/Temp/SF-RC2-Verification/browser_rc2.json` |
| **Linux 真实盘口 Paper 回放** | `SIGFORGE_PAPER_REPLAY` + `test_paper_replay.py::test_paper_cycle` | **PASS** | `+0.0087540 USDT`（与 RC.1 逐比特一致） | 会话 `task-367` |

---

## 5 · 自主交易与生产授权收口成果

- **新增模块**：[`src/sigforge/application/autonomous_preauth.py`](../../src/sigforge/application/autonomous_preauth.py)（596 行）与加固 [`src/sigforge/application/paper_portfolio_budget.py`](../../src/sigforge/application/paper_portfolio_budget.py)。
- **核心能力（仅限 `paper` 平面，不绕过现有生产权威链）**：
  1. `PreAuthorizationMandate`：机器可验证授权合同，强制校验批准人（拒绝 AI/自动主体）、运行平面（非 `paper` 直接拒绝，保护 Frozen Zone 边界）、生效窗口、策略/标的/名义/风险/每日成交额与亏损上限，并计算 SHA-256 完整性指纹。
  2. `PreAuthorizationStore`：SQLite ACID 持久化状态机（`DRAFT → ACTIVE → SUSPENDED / REVOKED / EXPIRED`），记录全量审计事件与逐笔经济归因（净额、手续费、滑点、Funding）。
  3. `AutonomousPaperCoordinator`：复用既有 D7 授权链、Attempt Ledger、`PaperPortfolioBudget` 与 `ExecutionPipeline`（不建立第二套 OMS），在有效授权内免逐笔 HITL 执行开/加/减/平仓与再平衡；触发 Kill Switch 时自动降级为只减仓（close-only）；支持重启幂等恢复（检测未结提交或账实异常自动挂起授权并拒绝新开仓）。
- **边界保护**：`src/sigforge/layer5_execution/`、`live_preflight.py`、`config/small_live/`、`config/soak_demo/` 及 `S1/S2/S4` 均保持 **0 diff**。

---

## 6 · Linux RC.2 发布包、冷安装、安全与回滚验证

- **最终发布制品**：`D:/SigForge-V1/release/rc2.tar.gz`
  - 对应提交：`2465ab62813d9e9623bd833928ec81d63673cc77`
  - 文件数 / 大小：`1,403` 个普通文件 / `10,876,408` 字节
  - SHA-256：`ebdc03eac7959c6e14362a20f10778dc6646598bb777b719842bfc6bebff917d`
- **二进制轮包仓库（零源码编译）**：
  - `aarch64`：`86 / 86` 纯二进制 wheel（`%LOCALAPPDATA%/Temp/sf-rc2-wheels-arm64`）
  - `x86_64`：`86 / 86` 纯二进制 wheel（`%LOCALAPPDATA%/Temp/sf-rc2-wheels-x64`）
- **断网无特权 Linux chroot 验证结果（`PIP_NO_INDEX=1`，UID 65534）**：
  - 离线冷安装 R1 + `pip check`（`No broken requirements found.`）→ 升级 R1→R2 + `pip check` → 原子回滚 `deploy/rc/rollback.sh` R2→R1 + `pip check`：**全部 PASS**。
  - 针对最终 `2465ab62` 归档的冷安装 venv 执行 `deploy/rc/smoke.py`：**PASS**
    - SQLite 5,615,616 B 合成备份 `174.5 ms` / 恢复回读 `40.15 ms`：`PASS`
    - 观察进程启动耗时：**`2.78s / 2.77s`**（较 RC.1 `13.39s / 9.59s` 提速 **79%**）
    - 101 次请求 RSS：`239,832 kB → 239,832 kB` 与 `241,804 kB → 241,804 kB`（零增长，较 RC.1 `436,528 kB` 下降 **45%**）
    - D02 隔离断言：0 `.joblib`、0 非预期 `.db`：`PASS`
    - mTLS 客户端证书强制校验、写方法/非白名单拒绝、SIGKILL 强杀重启与 SIGTERM 优雅退出：`PASS`

---

## 7 · Git 候选提交清单（本地分组提交，未推送）

基线为 RC.1 独立审计提交 `c3431e3c`，共 6 个代码分组提交 + 1 个文档收口提交：

1. `1a5046d1` `fix(paper): enforce whole-account risk checks and add autonomous paper pre-authorization`
2. `9aab6dda` `fix(research): preserve partial TP metadata, enforce stop cooldown, and add shared-capital portfolio engine`
3. `4936193a` `fix(evidence): add git-origin lock provenance and AST-exact compatibility verifier`
4. `6d191433` `fix(deploy): isolate observer startup from training and fix Linux binary dependency lock`
5. `506f3d0b` `fix(observer): add adaptive raw-trade gap reconciliation, UI quality metrics, and RC.2 remediation tests`
6. `2465ab62` `fix(authority): inject clock into FoundationProvenanceResolver to prevent fixed-timestamp replay expiry`
7. 文档收口提交（更新 `deploy/rc/README.md`、`PRODUCT.md`、`CLAUDE.md`、`docs/governance/CHANGE-LEDGER.md` 及本报告 `docs/audits/2026-12-14-rc2-delivery.md`）。

**保护边界核验**：`git diff c3431e3c..2465ab62` 对全部 6 条 Frozen Zone 路径、Evidence Freeze 模块、历史锁文件及既有 18 项 WIP 文件均为 **0 改动**。

---

## 8 · 剩余阻断、未验证能力与最小人工审批清单

| 编号 | 事项 | 当前状态 | 恢复 / 解除条件（需所有者明确决策） |
|---|---|---|---|
| **HG-1** | `P5` 连续性链恢复 | `BLOCKED (P5_FAIL_CLOSED)` | 所有者签字批准新的 Day-0 连续性起点并按治理流程累计有效连续记录。 |
| **HG-2** | 海外 Linux 云主机部署与 72 小时长稳实测 | `BLOCKED / NOT_RUN` | 提供获准的非生产海外 Linux 主机、最小权限凭据及生产/演练 CA 证书，完成真实异机部署、证书轮换、监控告警与 72h 连续运行取证。 |
| **HG-3** | Demo / Mainnet 生产自主预授权与 Frozen Zone 接线 | `BLOCKED` | 专项 Human Gate 批准 `layer5_execution/`、`live_preflight.py` 边界变更及明确资金/风险/策略授权范围（当前 S1/S2/S4 保持原状，实盘开关不变）。 |
| **HG-4** | 新一轮正式确认性/盲测研究与 64 项历史精度档案补齐 | `BLOCKED / NOT_RUN` | 签发新的所有者研究计划授权（原 `RC-20261213-01` 已耗尽过期）；对 8 个缺精度标的，仅在获取可验证历史时间戳 `exchangeInfo` 档案后解锁。 |

---

## 9 · HG-1 / HG-3 / HG-4 审批执行与 HG-2 跳过更新（2026-12-14，提交 `1ec1332a`）

所有者于 2026-12-14 作出明确决定：**「批准 HG-1、HG-3、HG-4，跳过 HG-2。」** 实际执行、实测取证及更新后状态如下：

| 事项 | 审批状态 | 执行结果与实测状态 | 关键证据与事实说明 |
|---|---|---|---|
| **HG-1（P5 Day-0 恢复）** | 已批准 | **EXECUTED — FAIL-CLOSED BY ADR-0516** | 已落盘 [approval_record.md](2026-12-14-p5-continuity/approval_record.md) 并执行官方只读 `p5_continuity_supervisor.py init`。Binance 主网真相恢复与风控刷新均通过，但在跨状态不变量 I4 处被 fail-closed 拦截：`LiveStartupTruthError: cross-state invariants not satisfied: readiness not READY (R7 consumer)`。根因系 [ADR-0516](../adr/0516-p5-i4-r7-phase13-decoupling.md)（`current_readiness_verdict()` 构造空 `SmallLiveReadinessState` 且 `CERTIFIED_CANDIDATE=NONE`，且 ADR-0516 明确禁止削弱或绕过 I4/R7）。已留存 [day0_attempt_20261214.json](2026-12-14-p5-continuity/day0_attempt_20261214.json)，不伪造 Day-0 证据，历史链继续保持 `P5_FAIL_CLOSED`。 |
| **HG-2（海外云主机与 72h 异机长稳）** | **所有者跳过** | **SKIPPED_BY_OWNER (`NOT_RUN`)** | 按所有者决定跳过公网/海外云主机部署与 72 小时异机实测；本机离线发布包已按 `1ec1332a` 重建并复验（见下）。 |
| **HG-3（Demo/Mainnet 预授权 Frozen Zone 接线）** | 已批准 | **IMPLEMENTED & VERIFIED (`HG-RC2-AUTONOMOUS-1214-FZ`)** | 已在 [config/governance.yaml](../../config/governance.yaml) 登记 Frozen Zone 例外 [HG-RC2-AUTONOMOUS-1214-FZ](../governance/2026-12-14-hg-rc2-autonomous-preauth-fz.md)（仅覆盖 `live_preflight.py`、`approval_policy.py`、`pipeline.py` 3 个文件）。默认 `preauth_evaluator=None` / `preauthorized=False` / `preauth_mandate=None` 零回归；接入 `demo`/`mainnet` 预授权须显式携带 `frozen_zone_gate_id="HG-RC2-AUTONOMOUS-1214-FZ"`，且**永不绕过** `truth_unverified` 安全门与 ADR-0515 I6。`test_hg3_live_preauth_integration.py` **5/5 PASS**，全仓 Layer 5/审批/策略/不变量/预检 **580/580 PASS**，治理+RC.2 组合 **191/191 PASS**，`sigforge.governance check` `frozen_zone_integrity` 与 `architecture_boundary`（SCC `<= 3`）全 **BLOCK PASS**。`S1/S2/S4` 与 `small_live`/`soak_demo` 配置零改动。 |
| **HG-4（新研究授权 `RC-20261214-01` 与精度快照）** | 已批准 | **EXECUTED & VERIFIED (`EXPLORATORY_ONLY`)** | 已在隔离目录 `D:/SigForge-V1/research-rc2/` 完成 [RC-20261214-01](../governance/2026-12-14-research-campaign-rc2.json) 全部 **117** 项记录（`D:/SigForge-V1/research/` 原 326 项 RC.1 产物零改动）：（a）96 动量规格（R02/R03 修复后）：`25+`、中位 `-5.921383%`、`8,105` TP1 缺分笔 `0`、同柱反向 `0`；（b）20 配对对照（R04 修复后）：`8+`、中位 `-5.471728%`、同柱重入 `0`；（c）12 标的共享资金组合：`-54.62%`（2x 成本 `-79.34%`，`8,334` 成交 + `10` 终端清仓，DSR `p=0.9944`）；（d）实时采集 Binance `/fapi/v1/exchangeInfo` `2026-12-14` 前向精度快照（20/20 标的，SHA-256 `6e9cdb83...`）：8 标的在 `2026-09..11` 历史窗口维持诚实阻断（`BLOCKED_ONLY_FUTURE_PRECISION_SNAPSHOT`，64 规格绝不回填），在 `2026-12-14` 起前向窗口 **8/8 就绪**。 |

### 更新后的发布制品与最终就绪判定（@ `1ec1332a`）

- **更新后 RC.2 归档**：`D:/SigForge-V1/release/rc2.tar.gz`（`1ec1332a64aa3492da13d1ed1caf8a88f1d01357`，`1,403` 文件，`10,879,284` 字节，SHA-256 `a09b7ddf1ab7565426ed8750aa0cb5f6abed8328f64ab021897e9a5797ced4f7`），已通过断网无特权 Linux 冷装 + `pip check` + mTLS 冒烟复验。
- **更新后五维判定**：
  - **Engineering Readiness**：**PASS**
  - **Research & Financial Validity**：**ENGINEERING_COMPLETE_NO_ALPHA**（`RC-20261214-01` 已完成且前向精度就绪，但当前研究池无统计显著正 Alpha 候选，不可晋升认证）
  - **Autonomous Trading Readiness**：**ENGINEERING_COMPLETE_DEMO_READY_LIVE_GATED**（Paper 与 Demo 预授权自主执行端到端闭环；Mainnet 预授权框架与 `live_preflight` 已接线，按 ADR-0515/ADR-0516 仍受 I6/R7 守卫与人工资金委托约束）
  - **Cloud Deployment Readiness**：**LOCAL_PACKAGE_VERIFIED_REMOTE_SKIPPED**（本地冷装/升级/回滚/mTLS 全绿；HG-2 经所有者跳过）
  - **Overall Release Readiness**：**READY_FOR_LOCAL_PAPER_DEMO_AND_RESEARCH / MAINNET_LIVE_BLOCKED_BY_ADR0516_R7_AND_NO_CERTIFIED_CANDIDATE**（工程交付与本地/Paper/Demo/研究发布条件已全部满足；Mainnet 实盘全面放开仍诚实受制于 ADR-0516 的 R7 实证接线与尚未产生认证盈利候选，不可伪造跳过）。
