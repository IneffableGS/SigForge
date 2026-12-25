# SigForge 自主研究第二阶段实证报告：冻结门禁加固、真实 PIT 动态资产池建设与既有策略组合风险只读研究

> **报告日期**：`2026-12-26`  
> **研究阶段**：自主研究第二阶段（阶段 A–D 实证交付；**新增真实研究试次 `0`**，累计严格保持 **`15 / 30`**，剩余 `15` 次额度正式冻结）  
> **云端生产代码基线**：`3e86518b`（已签代码束零修改、`git status` 洁净、`sigforge-research.service` 与 `sigforge-observation.service` 均 `NRestarts=0`）  
> **核心保护边界**：严格零触碰 Frozen Zone、`FREEZE-2026-11-05`、`S1`/`S2`/`S4`、大背离、确认性 Holdout（`>= 2026-12-01`）与 `P5_FAIL_CLOSED`。

---

## 一、阶段 A：现有研究计划正式收口与代码级冻结门禁加固

### 1.1 15/30 三账一致性核验（`真实完成`）
在云端 `/data/sigforge/research/research/cs_mapt_workbench/` 与 `/data/sigforge/research/research/discovery/exploration_ledger.jsonl` 完成只读三账核对，**100% 字节一致**：
- **`audit.jsonl`**：`15` 条 `RESERVE` 记录，`SUM(trials_reserved) = 15`（跨 3 份授权：`2962f54c` 3 次、`cb4d69cc` 9 次、`ba783470` 3 次；覆盖 `MC-01..12`、`MI-01..02`、`ME-01`）。
- **`claims/*/claim.json`**：`15` 个一次性抗重放 claim 文件（3 个旧格式 + 12 个代码束隔离格式），无缺失、无重放。
- **`exploration_ledger.jsonl`**：`15` 行累计探索记录，末尾为 `MC-20261225-10 / 11 / 12`。
- **历史签署合同归档完整**：原 `9002c049` 合同与 `AMEND-01` 合同保留于 `historical_grants/` 只读目录，当前生效合同为 `CS-MAPT-WB-L2-20261225-CLOUD-01-AMEND-02`（`ACTIVE_OWNER_SIGNED`，到期日 `2027-01-24T16:03:10.736291+00:00` 未延期）。

### 1.2 真实安全缺口发现与代码级 `BUDGET_FROZEN` 修复（`真实完成 · 云端代码待本人决定是否部署`）
- **审计发现的真实绕过路径**：云端运行中的 `3e86518b` 版本仅在代码层实现了 `REVOKED`（吊销合同）与 `remaining_trials == 0`（30 次用尽），**未在代码层强制执行「累计 15 次无合格候选冻结剩余 15 次额度」**——若仅靠文档约定，运行态 `propose`/`approve` 仍显示 `remaining_trials = 15` 并放行第 16 次试次。
- **最小必要安全修复（[cs_mapt_workbench_auth.py](../../src/sigforge/application/cs_mapt_workbench_auth.py)）**：
  - 新增结构化冻结哨兵 `research/cs_mapt_workbench/BUDGET_FROZEN.json` 与 `inspect_budget_freeze()`（即使 JSON 损坏亦 fail-closed 视作已冻结）；
  - `inspect_workbench_grant()` 显式分离 **`contract_status = "ACTIVE"`**（合同有效、未吊销、未过期）与 **`status = "BUDGET_FROZEN"`** / `budget_frozen = True` / `remaining_trials = 15`（账面未改）/ **`effective_remaining_trials = 0`**（实际可执行额度归零）；
  - `verify_workbench_grant()` 与 `reserve_workbench_attempt()` 在 `propose`（含 `dry_run=True`）与 `approve`（含冻结前已创建的 `PROPOSED` 记录）全链路均 fail-closed 抛出 **`409 WORKBENCH_BUDGET_FROZEN`**；只读目录、结果查询与草案保存保持 `200 OK`。
- **零经济执行验证**：新增隔离单测 `test_b8_budget_frozen_gate_distinguishes_active_contract_and_blocks_propose_approve`（[test_cs_mapt_workbench_phase_b.py](../../tests/unit/test_cs_mapt_workbench_phase_b.py)），在临时目录通过 FastAPI `TestClient` 实证 `propose`/`dry_run`/`approve`/损坏哨兵四类路径全部返回 `409 WORKBENCH_BUDGET_FROZEN` 且累计试次维持 `15` 不变。
- **云端数据层先行落盘（不破坏已签 `3e86518b` 代码束）**：已在云端落地 `/data/sigforge/research/research/cs_mapt_workbench/BUDGET_FROZEN.json`（`640 root:sf`），未触碰 `/opt/sigforge` 代码与 `AMEND-02` 合同；待所有者批准部署新提交或使用运行态锁即可将代码级拦截同步至云端。
- **既有报告表述勘误已完成**：已同步修正 [2026-12-26-multiyear-f3-cross-regime-results.md](2026-12-26-multiyear-f3-cross-regime-results.md) 中四项表述——① 明确 `MC-11` 边际 95% HAC CI 系 15 次择优后的事后边际区间，不构成统计显著证明；② 明确 242 周历史验证段因 `fixed_20` 幸存者前视与行业先验，不构成独立 OOS；③ 限定 15% 永久熔断证伪范围至「未做波动缩放 1× 杠杆 `F3` + 单次永久硬停」；④ 补齐 L3 完整前提（PIT 池 + 17/17 外部交易所证据 + DSR ≥ 0.95 + 独立 L3 签署）。

---

## 二、阶段 B：真实 PIT 历史动态资产池重建与幸存者偏差定量实证

### 2.1 打破“免费源已穷尽”误区：Binance Vision S3 公共全宇宙实证发现（`真实完成`）
通过只读查询 Binance Data Vision 公开 AWS S3 `ListObjectsV2` 索引，联合实时 `/fapi/v1/exchangeInfo` 交叉核验，实证恢复了 **Binance USD-M 自 `2020-01-01` 至 `2026-11-30`（严格 `< 2026-12-01` Holdout 隔离）的全部历史合约归档**：
- **核心引擎**：[src/sigforge/layer0_universe/pit_um_futures.py](../../src/sigforge/layer0_universe/pit_um_futures.py)（含五级证据置信度枚举、`KNOWN_UM_MIGRATIONS` 18 项权威迁移/更名/崩盘退市映射表、`PitUmUniverseEngine` 严格 `mode=ro` 零未来泄漏查询引擎与迁移窗口去重）。
- **构建工具**：[scripts/research/build_pit_um_futures_dataset.py](../../scripts/research/build_pit_um_futures_dataset.py)（已部署于独立 `/opt/sigforge-tools/`，不触碰 `/opt/sigforge`）。
- **云端已落盘不可变快照**：`/data/sigforge/research/pit_um_futures/pit_um_futures_2020_202611.db`（权限 `440 root:sf`，清单 `pit_manifest.json`）：

| 维度 | 实测结果 | 证据置信等级 |
|---|---|---|
| 数据库大小与 SHA256 | `79.45 MB` (`79,450,112 B`) · `4c5da844dada5353daf4aa72cf769d2c5e52eb6dab276ad8be1d1540696a79fa` | `ARCHIVE_EVIDENCE_RECONSTRUCTED` |
| 覆盖时间与 Holdout 隔离 | `2020-01-01` → `2026-11-30`（`716,225` 条日度 OHLCV+成交额，零 `>= 2026-12-01` 记录） | `ARCHIVE_EVIDENCE_RECONSTRUCTED` |
| USDT 永续全宇宙规模 | **`935`** 个 USDT 永续（`930` 个 ASCII 标的 100% 零错误下载 `24,009` 月档；另 `5` 个 2025–2026 非 ASCII 中文名 Meme 币已识别为 URL 编码边界并在脚本中修复） + **`50`** 个交割合约独立编目 | `ARCHIVE_EVIDENCE_RECONSTRUCTED`（5 个暂标 `UNVERIFIABLE`） |
| 生命周期实证拆分 | `ACTIVE_TRADING`: **`764`** · `DELISTED_IN_EXCHANGEINFO`: **`138`** · `DELISTED_GONE_FROM_EXCHANGEINFO`: **`20`**（含 `LUNAUSDT`、`SRMUSDT`、`BTSUSDT`、`ANCUSDT`、`HNTUSDT`、`KEEPUSDT`、`YFIIUSDT` 等彻底从 `exchangeInfo` 抹除的合约）· `MIGRATED_OR_REBRANDED`: **`13`**（`LEND→AAVE`、`MATIC→POL`、`FTM→S`、`RNDR→RENDER`、`EOS→A`、`OCEAN/AGIX→FET`、`TOMO→VIC`、`COCOS→COMBO`、`FRONT→SLF`、`GAL→G`、`KLAY→KAIA`、`BTT→1000BTTC`、`MC→BEAMX`） | `ARCHIVE_EVIDENCE_RECONSTRUCTED` |
| 日档独有合约核查 | `12` 个（`ANDDUSDT`、`TSMCUSDT`、`NVDUSDT` 等 `2026-12` 后新上标的，位于 Holdout 之外） | `ARCHIVE_EVIDENCE_RECONSTRUCTED` |

### 2.2 291 周真实 PIT Top-20 vs `fixed_20` 幸存者偏差定量诊断（`2021-03-05 → 2026-09-25`）
使用 `PitUmUniverseEngine.schedule_pools(top_n=20, lookback_days=30, min_active_days=14)` 复现全部 291 个周五调仓日（严格仅读取调仓日前闭合的 30 天真实 `quote_volume`）：
- **全周期曾入围 PIT Top-20 的不同标的**：**`253` 个**（周均换手 `9.02%`）。
- **其中现已退市/下架/迁移的合约**：**`43` 个**（`AGIX`, `AI16Z`, `ALPACA`, `BAKE`, `BLZ`, `BNX`, `EOS`, `FLM`, `FRONT`, `FTM`, `FTT`, `FUN`, `GAL`, `HIFI`, `HIGH`, `HNT`, `IP`, `KLAY`, `LEVER`, `LINA`, `LOOM`, `LRC`, **`LUNA`**, **`MATIC`**, `MKR`, `NEIROETH`, `OCEAN`, `OMG`, `OM`, `PERP`, `PNUT`, `REEF`, `RNDR`, `STMX`, `STORJ`, `SXP`, `TOMO`, `TON`, `UNFI`, `UXLINK`, `VINE`, `VOXEL`, **`WAVES`**）。
- **`fixed_20` 幸存者偏差实证量化**：与真实 PIT Top-20 的平均重合度仅 **`48.95%`**（最低 `25.0%`，最高 `70.0%`）：

| 年份 | 周数 | 同期在市合格永续均数 | 与 `fixed_20` 平均重合度 | PIT Top-20 中最终退市/迁移币均数 |
|---|---:|---:|---:|---:|
| `2021` | `44` | `117.0` | **`47.7%`** | `2.77` |
| `2022` | `52` | `143.9` | **`42.5%`** | `3.06` |
| `2023` | `52` | `190.7` | **`46.6%`** | `3.08` |
| `2024` | `52` | `282.2` | **`48.0%`** | `1.04` |
| `2025` | `52` | `466.2` | `61.5%` | `0.94` |
| `2026` | `39` | `684.9` | **`46.5%`** | `0.10` |

- **零未来泄漏地标验证**：
  - `2022-05-01`（LUNA 崩盘前 11 天）：`LUNAUSDT` 真实位列第 5（`BTC, ETH, GMT, APE, LUNA, NEAR, DOGE, SOL, ZIL, WAVES`）；
  - `2022-05-20`（LUNA 5 月 12 日退市后 8 天）：`LUNAUSDT` 自动退出（`LUNA=False`）；
  - `2022-11-01`（FTX 危机前夕）：`MATICUSDT`、`1000LUNCUSDT` 真实在榜。
- **新发现的 2026 资产类别治理问题**：`2026-09-01` PIT Top-10 出现 `SNDKUSDT`, `XAUUSDT`（黄金）, `SKHYNIXUSDT`, `SPCXUSDT`, `SOXLUSDT` 等 Binance 2026 新上线的 TradFi/大宗商品/股指永续合约——未来构建纯 Crypto PIT 池时须引入显式 `asset_class` 过滤规则，避免跨资产混入。
- **PIT Top-20 全集（253 币）未来回测数据就绪评估**：
  - 免费官方归档覆盖率：**资金费 `253 / 253 (100%)`**、**标记价 `253 / 253 (100%)`**；总计 `10,799` 个币·月，全量构建 1h OHLCV + Funding + Causal 1h Mark 研究数据库预估仅 **`~972 MB`**（云端当前空余 `33.0 GB`），**无需任何商业采购即可完成 L2 无幸存者偏差 PIT 回测底座**！
  - **诚实记录免费源仍无法验证的 L3 商业缺口**：① 2026-12 之前历史逐日 `tickSize`/`stepSize`/`minNotional` 规则变更生效时点；② 历史分档保证金与 VIP 费率档变更；③ 盘中分钟级临时停牌与官方公告发布精确时间戳（253 币中有 39 币存在 `2–26` 天 1d 归档缺口，多为早期迁移或停盘）。

---

## 三、阶段 C：前向全市场 PIT 持续积累能力加固（`真实完成 · 云端已生效`）

针对 `scripts/research/sync_forward_aux.py` 原先仅抓取 20 币规则、丢失其余 960+ 合约且同日重跑 `INSERT OR REPLACE` 改写时间戳的真实缺口，完成最小加固并部署至独立工具路径 `/opt/sigforge-tools/sync_forward_aux.py`（已更新 `sigforge-forward-aux-sync.service` 并 `daemon-reload`，**零改动 `/opt/sigforge` 已签代码树**）：
- **全市场每日不可变名册**：新增 `_sync_full_pit_roster()`，每日冻结全量 `/fapi/v1/exchangeInfo` + `/fapi/v1/fundingInfo` + `/fapi/v1/ticker/24hr` 为 gzip 压缩快照 `pit_roster/roster-YYYY-MM-DD.json.gz`（明确标记 `AUTHORITATIVE_OBSERVED` 与 `holdout_isolated=true`），SQLite 索引表使用 `INSERT OR IGNORE` 严禁覆写历史记录。
- **上市/退市/规则变更不可变 diff 账本**：自动与上一日快照逐合约比对，向 `pit_roster/universe_events.ndjson` 追加 `CONTRACT_ADDED`、`CONTRACT_REMOVED_FROM_EXCHANGEINFO`、`STATUS_CHANGE` 与 `RULE_CHANGE`（追踪 `status`, `tickSize`, `stepSize`, `minNotional`, `fundingIntervalHours`, `contractType`）。
- **云端实网与幂等双跑实证（`2026-12-25T23:20Z`）**：
  - 首次运行：生成 `pit_roster/roster-2026-12-25.json.gz`（仅 **`41 KB`**，年增量 `< 15 MB`），捕获 `total_symbols = 983` / `trading_usdt_perpetuals = 517`，SHA256 `304759d0c3ae1587b2949034d996b0fdd98bc0ff717a356c5fcad68ab95b40ae`，`immutable_reused = false`；
  - 1 秒后二次重跑：`immutable_reused = true`，SHA256 100% 字节一致，`funding rows_inserted_attempted = 0`，`errors = []`。

---

## 四、阶段 D：既有策略组合风险只读研究（零新增试次、零重跑、严格 `< 2026-12-01`）

使用云端已落盘 `MC-20261225-11` (`F3 DD35 BASE`) 及 `MC-20261225-12` (`HIGH 10+7`) 周度净值，与本地已存在的 `data/research/incubation/*.json`、`LOWVOL-28D-1W.json`、`study-divrev-1m_result.json` 严格只读对齐（同时报告周度 `lag0` 4 天重叠、`lag+1` 3 天重叠与消除相位错位的自然月度复利相关）：

| 对照策略（证据资格） | 重叠窗口 (`n_wk` / `n_mo`) | 周 `r` (`lag0` / `lag+1`) | 周 Spearman `ρ` | **月度 `r`（零相位差）** | 26w 滚动 `r` 均值 [范围] | 下行 `r` (`F3<0`) | 最差 10% 尾部共现（独立=1.0%） | 双回撤 `>=5%` 重合 | `TREND_BEAR` 互补性 |
|---|---:|---:|---:|---:|---|---:|---:|---:|---|
| **`S1-EXITS-BASE`**（实盘孵化参考，探索性 `53` 币） | `186w` / `43m` (`2023-03..2026-09`) | `+0.118` / `+0.267` | `-0.078` | **`-0.091`** (`p=0.56`) | `+0.035` `[-0.61,+0.52]` | `+0.181` | `1.60%` (`3/187`) | `25.3%` | **强互补**：熊市 `r=+0.01`，`S1 +0.293 USD/w` vs `F3 -0.61%/w` |
| **`S2-TSMOM-VT-U100`**（模拟盘孵化，探索性全 5.7y） | `291w` / `67m` (`2021-03..2026-09`) | **`+0.214`** (`p=0.0002`) / `+0.126` | **`+0.263`** | `+0.064` (`p=0.61`) | `+0.272` `[-0.17,+0.71]` (`95.5%>0`) | **`+0.250`** | **`2.06%`** (`6/291`, **2×独立**) | `35.1%` | 熊市 `r=+0.01`，`S2 +0.025%/w` 略缓冲 |
| **`S2-TSMOM-VT-INDEX20`**（模拟盘孵化，探索性） | `196w` / `45m` (`2023-01..2026-09`) | **`+0.212`** (`p=0.0025`) / `+0.139` | **`+0.232`** | `+0.042` (`p=0.78`) | `+0.243` `[-0.23,+0.73]` (`86.5%>0`) | **`+0.301`** | **`2.04%`** (`4/196`, **2×独立**) | `37.2%` | **熊市同跌**：`r=+0.433`，双方均负 |
| **`S4-NEWPERP-FADE`**（实盘孵化，稀疏事件驱动） | `119` 事件 (`2023-12..2025-09`) | `exit_day +0.100` / `entry_day +0.063` | — | 不适用（稀疏事件） | — | — | `exit 0.00%` / `entry 2.52%` | 不适用 | **未验证**：119 笔事件 `0` 笔落于 `TREND_BEAR` |
| `S3-FUNDCARRY-1W`（`NOT_ENTERED` 历史参考） | `238w` / `55m` (`2021-03..2025-09`) | `+0.034` / `-0.045` | `+0.012` | `-0.074` (`p=0.59`) | `+0.063` `[-0.34,+0.55]` | `-0.101` | `1.26%` (`3/238`) | `50.8%` | 熊市 `r=-0.161`，`S3 +0.267%/w` |
| `LOWVOL-28D-1W`（已撤回因子参考） | `291w` / `67m` (`2021-03..2026-09`) | `+0.008` / `+0.057` | `+0.008` | `+0.026` (`p=0.84`) | `-0.014` `[-0.50,+0.45]` | `+0.192` | `1.72%` (`5/291`) | `65.6%` | 熊市均负（`-0.29%/w`） |
| `STUDY-DIVREV-1M`（大背离，`NOT_ENTERED`） | 无逐周序列（仅 2021–2026 年度汇总） | **不可计算** | — | — | — | — | — | — | 按零伪造原则不估算周相关性 |

- **稳健性复核**：将 `MC-11 (BASE)` 替换为 `MC-12 (HIGH 10+7)` 得到几乎完全一致的相关性（vs `S1 r = +0.1251`，vs `S2-U100 r = +0.2104`）。
- **核心组合风险结论**：
  1. `F3`（横截面动量）与 `S1`（低波做空+短腿条件退出）、`S4`（新币上市均值回归）在收益来源上具备**真实低相关性与分散潜力**（`S1` 在熊市提供正向对冲，`S4` 事件周与 `F3` 尾部近零共现，但 `S4` 缺乏熊市事件样本）；
  2. `F3` 与 `S2`（时间序列动量 `TSMOM`）**存在不可忽视的动量反转共尾风险**：尽管月度近零相关，但周度 `26w` 滚动相关 `95.5%` 为正（峰值 `+0.725`），下行条件相关跳升至 `+0.25–0.30`，最差 10% 尾部亏损共现率达独立期望的 **2 倍**——未来组合风险预算中必须将 `F3` 与 `S2` 归入同一「动量反转风险簇」管理，不得视作独立策略叠加。
