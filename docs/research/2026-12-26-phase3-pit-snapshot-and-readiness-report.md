# SigForge 自主研究第三阶段总验收报告：云端硬冻结门禁、纯 Crypto PIT 全周期数据底座与下一代研究就绪

> **验收日期**：`2026-12-26`  
> **云端运行版本**：`7055bec92740174b48693ef8add60e1031ee11dc`（`sigforge-research.service` 已升级，`sigforge-observation.service` PID `1753439` 全程零重启）  
> **累计研究试次**：**`15 / 30`**（本轮新增 **`0`** 次，剩余 `15` 次额度已在云端运行态与代码层双重硬冻结）  
> **绝对保护边界**：Frozen Zone（72/72 PASS）、`FREEZE-2026-11-05`、`S1`/`S2`/`S4`、大背离、确认性 Holdout（`>= 2026-12-01`）、历史锁文件与 `P5_FAIL_CLOSED` 全部零改动。

---

## 一、P0：云端双层研究冻结硬门禁部署与运行态验收（`真实完成`）

- **双层防绕过机制（[cs_mapt_workbench_auth.py](../../src/sigforge/application/cs_mapt_workbench_auth.py) & [cs_mapt_workbench_service.py](../../src/sigforge/application/cs_mapt_workbench_service.py)）**：
  1. **宿主机 + 工作区双只读哨兵**：`/etc/sigforge-governance/research_budget_frozen.json`（独立零密钥目录 `0o750 root:sf`、文件 `0o440 root:sf`，既保持 `/etc/sigforge` 严格 `0o700 root:root` 保护 `research.env`，又确保 `sf` 可遍历读取但无权删改）与 `/data/sigforge/research/research/cs_mapt_workbench/BUDGET_FROZEN.json`（`0o440 root:sf`），哨兵损坏或不可读均 fail-closed 拦截。
  2. **内在 15 次账本硬门禁（抗哨兵删除）**：即使所有哨兵文件均被删除，只要累计试次 `cumulative_used_trials >= 15` 且经所有者 HMAC 验真的授权未显式签署 `freeze_override_approved: true`，仍强制 fail-closed 返回 `409 WORKBENCH_BUDGET_FROZEN`（`reason_code = INTRINSIC_15_TRIAL_FREEZE_GATE_ACTIVE`）。
  3. **全入口纵深拦截**：覆盖 `propose`（含 `dry_run=True`）、`approve`（含冻结前遗留待批记录）、`reserve` 以及子进程直接执行入口 `execute_workbench_record()`。
  4. **回滚防放开保护**：已于 `/data/sigforge/backups/rollback-3e86518b-20261226/` 完整备份旧版 `3e86518b` 资产并附 `ROLLBACK_SAFETY_GUARD.txt`（要求回滚旧版前必须置入 `REVOKED` 哨兵，防止回滚重新放开预算）。
- **云端实网无副作用验证收据（`7055bec9` 运行态）**：
  - `GET /health`：`status=ok, rev=7055bec9`；
  - `GET /api/research/cs-mapt/workbench/catalog`：`budget_frozen=True`、`cumulative_used_trials=15`、`remaining_trials=15`（账面保留）、**`effective_remaining_trials=0`**；
  - `POST /api/research/cs-mapt/runs/propose`（`dry_run=True` 与 `dry_run=False`）：**先于指纹检查直接返回 `HTTP 409 WORKBENCH_BUDGET_FROZEN`**（不依赖偶然指纹不匹配）；
  - `GET /api/research/cs-mapt/runs?limit=50`：`HTTP 200`，全部 `15` 条历史实验（`MC-01..12`、`MI-01..02`、`ME-01`）100% 完好可读；
  - 权限校验：`sf` 服务用户对宿主机及工作区双哨兵均无写权限（`SF_CANNOT_MODIFY_*=OK`）。

---

## 二、P1：PIT 历史合约全集、口径精确对账与资产类别/代码复用治理（`真实完成`）

### 2.1 彻底查明 `764` vs `517` 口径差异
第二阶段报告中 `ACTIVE_TRADING = 764` 与前向快照 `trading_usdt_perpetuals = 517` 之间的精确差值 **`247`** 已逐合约对账至零误差：
- **`515`** 个 `PERPETUAL (COIN)` + **`2`** 个 `PERPETUAL (INDEX: BTCDOMUSDT, ALLUSDT)` = **`517`**（与前向快照 `517` 精确一致！）；
- 其余 **`247`** 个为 Binance 2026 上线的 **`TRADIFI_PERPETUAL`**（`EQUITY=208`、`HK_EQUITY=17`、`COMMODITY=8`、`KR_EQUITY=8`、`PREMARKET=3`、`CN_EQUITY=2`、`FX=1`）。

### 2.2 全宇宙 `935 / 935` 零错误补齐与 3 项代码复用冲突自动识别
云端不可变快照 `/data/sigforge/research/pit_um_futures/pit_um_futures_2020_202611.db`（`79.61 MB`，`440 root:sf`，SHA256 `161d415d04e1debbcc7261aad6dfea289db04c5b8715df9085b5cf3c9f39c853`）：
- **补齐全部 5 个非 ASCII 中文名 Meme 合约**：下载错误降至 **`0 / 24,050`**，`935 / 935` USDT 永续完整覆盖 `2020-01-01 → 2026-11-30`（`717,390` 日线行，严格 `< 2026-12-01` Holdout 隔离），另编目 `50` 个交割合约与 `12` 个 `2026-12` 后日档独有合约。
- **资产类别精确拆分（`935` USDT 永续）**：`CRYPTO_PERPETUAL = 676`、`TRADFI_EQUITY_PERP = 235`、`TRADFI_COMMODITY_PERP = 8`、`TRADFI_FX_OR_PREMARKET_PERP = 5`、`CRYPTO_INDEX_PERP = 6`（`DEFI`, `BTCDOM`, `ALL`, `BLUEBIRD`, `FOOTBALL`, `DOTECO`）、`STABLECOIN_OR_WRAPPED = 3`、`LEVERAGED_TOKEN = 2`。
- **自动捕获 3 项历史加密合约退市 → 2026 年被 TradFi 股票永续复用同名代码冲突（`TICKER_REUSED_CRYPTO_TO_TRADFI`）**：
  - `ANTUSDT`（`2021-12-27 .. 2024-06-01` Aragon DAO 加密永续 → 2026 TradFi 股票永续）
  - `MDTUSDT`（`2023-06-30 .. 2026-10-16` Measurable Data Token 加密永续 → 2026 TradFi 股票永续）
  - `NUUSDT`（`2021-10-21 .. 2024-06-29` NuCypher 加密永续 → 2026 TradFi 股票永续）
  - `PitUmUniverseEngine` 按 `ticker_reuse_split_ts_ms` 因果切分：切分前保留历史 Crypto 资格、切分后按 TradFi 排除，避免 2026 标签污染历史。

---

## 三、P2：多年期纯 Crypto PIT 完整不可变研究数据快照（`真实完成`）

由 [build_pit_crypto_research_snapshot.py](../../scripts/research/build_pit_crypto_research_snapshot.py) 在云端 `/data/sigforge/research/pit_um_crypto_snapshot/` 构建并锁定只读（`440 root:sf`，总大小 **`262.51 MB`**，耗时 `127.09s`，**`0` 下载错误**，零付费，严格 `< 2026-12-01` Holdout 隔离）：

| 快照文件 | 大小 / 记录数 | 覆盖与复用明细 | SHA256 |
|---|---:|---|---|
| `pit_crypto_klines_1h.db` | `216.97 MB` / `3,014,130` 行 | **`267 / 267`** 纯 Crypto PIT Top-20 标的（含 **`43` 个退市/迁移币**），`309` 个周五日程（`2021-01-01 → 2026-11-27`），`max_ts = 2026-11-30T23:00:00Z`；复用 `active_klines` **`2,032`** 币·月 + 官方验真下载 **`2,160`** 币·月（`0` 404、`0` 错） | `5ed7dca490e16d32efed0c4403d2a15c082989a54bd5321fdd2dd4802171c776` |
| `pit_crypto_funding_mark.db` | `45.54 MB` / `500,848` 行 | **`266 / 267`** 标的逐事件资金费，`max_ts = 2026-11-30T20:00:00Z`；复用 `cs_mapt_multiyear` **`116,972`** 条 + 下载 `3,099` 资金费月档 & `3,122` 1h 标记价月档（`0` 错）；三层标记价严格分离：`OBSERVED_SETTLEMENT_MARK = 25,527`（`5.10%`）、`MARK_KLINE_1H_CAUSAL_PROXY = 472,422`（`94.32%`）、`UNRESOLVED = 2,899`（`0.58%`） | `56732fa6bad54954a683b0e0d907b1c519720a484f25725726a0c87adfda6889` |
| `pit_crypto_snapshot_manifest.json` | 完整清单 | 绑定规则指纹 `c2b42c58c1de921aba254a63b3bdd2140c01cb43545ef5d96eb8b2c165091ce4` 与底层 PIT DB 指纹 `161d415d...` | `e3e6c63457ef1560...` |

- **纯 Crypto PIT Top-20 特征（剔除全部 248 个 TradFi 后）**：`309` 周涉及 `267` 个纯 Crypto 标的（`43` 个退市/迁移币），周均换手 `9.33%`，与 `fixed_20` 平均重合度 **`51.42%`**（`35.0%–85.0%`）。
- **零收益覆盖、完整输入依赖与精确缺口实测（终审复核）**：
  - **1h 行情与 F3 真实预热覆盖（`309` 周，`6,180` 成员槽位）**：精确调仓时刻 `t_dec` 闭合 bar 到位率 **`6,172 / 6,180 (99.87%)`**（缺失的 8 个槽位全部系 `2022-04-01T00:00Z` 币安 Vision 官方 48h 山寨归档缺口，非退市）；严格满足 `F3 (336h)` 实际闭合根数要求 **`6,139 / 6,180 (99.34%)`**（余 41 槽位系新上市首日非整点上市导致实际小时数略少于 336 根，由引擎可交易门禁自然过滤）。
  - **持仓周资金费覆盖与 `404` 真实影响**：持仓周 `(t_dec, t_next]` 存在真实观测资金费 **`6,164 / 6,180 (99.74%)`**，仅 **`16` 个成员·周 (`0.26%`)** 无观测资金费（`ICPUSDT: 11w`、`BNXUSDT: 3w`、`TLMUSDT: 2w`，对应全部 `32` 个 `fundingRate:ARCHIVE_404` 中仅 **`5`** 个落入活跃持仓月：`BNXUSDT 2022-12`、`ICPUSDT 2021-07/08/09`、`TLMUSDT 2021-08`）。
  - **2,899 个 `UNRESOLVED` 标记价分布**：占 `500,848` 总资金费事件的 `0.58%`，其中 `1,638` 条（`56.5%`）集中于 2 个 2026 中文 Meme 币（`币安人生USDT: 1,085`、`龙虾USDT: 553`，因 `2026-04/05` `markPriceKlines` 官方 404），其余 `~1,261` 条分散为各合约上市首结算小时边界。
  - **周内缺失 `t_next` 槽位精拆（共 `29` 槽位，`0` 个零后续 bar）**：① `20` 个为 `2026-11-27 → 2026-11-30T23:00Z`（Holdout 硬截断边界，正常）；② **`1` 个为真实盘中崩盘退市**（`2022-05-13 LUNAUSDT`，于 `06:00Z` 停牌退市，后续 162h 无成交）；③ **`8` 个为 `2022-03-25 → 2022-04-01` 官方 48h 归档缺口**（`SOL`/`XRP`/`NEAR`/`SAND`/`MANA`/`FTM`/`WAVES`/`LUNA` 在 `2022-04-03` 均正常恢复）——**引擎已修复误判**：短归档缺口（`<=72h` 且下期仍在因果 PIT 池内）走 `ARCHIVE_GAP_MTM_LAST_OBSERVED_BAR_NO_DELIST_PENALTY` 结转，绝不误施退市惩罚；仅真实退市/长停牌走 `EX_POST_LAST_OBSERVED_BAR_PROXY_NOT_EXECUTABLE_FILL`（`L2_ARCHIVE_PROXY`）。
  - **绝不将行情覆盖率等同于经济执行完整**：上述 `16` 个缺资金费周、`2,899` 条未解决标记价、`8` 个官方归档缺口与退市事后末根代理均明确影响 L2/L3 资格边界。
  - **完整性与读取性能**：`PRAGMA quick_check` 两库均为 `ok`；全 309 周审计耗时 `1.42 s`、峰值 RSS `25.5 MiB`。
  - **尚未验证事项（诚实标注 `NOT_VERIFIED`）**：72 小时连续长稳压测、云端 systemd 定时任务自然跨日触发记录、以及整机冷重启自动恢复演练均尚未产生真实实证证据，标为 `NOT_VERIFIED`。

---

## 四、P3–P5：PIT 研究引擎适配、下一代风险假设合成验证与研究资格完善

### 4.1 权威 CS 引擎 PIT 与退市迁移适配（[cs_mapt_cs_runner.py](../../src/sigforge/layer7_evolution/research/cs_mapt_cs_runner.py)）
- **向后兼容**：默认 `fixed_20` / 多年期路径保持 `cs_mapt_cs_runner/v1.2_multiyear` 与既有行为 100% 一致；启用 PIT 或风控假设参数时版本显式切换为 `cs_mapt_cs_runner/v1.3_pit_ready`。
- **成员资格与可交易资格严格分离**：每期 `t_dec` 独立记录 `mean_pit_members`（PIT 名单）与 `mean_tradable_members`（当前闭合 bar + 预热 + 有效因子），离池标的禁止留在 `retain_quantile` 保留带中。
- **修复原循环退市静默跳过与短归档缺口误判漏洞（严格因果状态机）**：当持仓标的在 `(t_dec, t_next)` 内缺失 `t_next` 闭合 bar 时，绝不偷看未来退市时间提前平仓，且严格区分两类场景：① **短归档缺口**（如 `2022-04-01/02` 48h 币安归档缺口，`gap_hours <= 72h` 且下期仍在因果 PIT 池内）：记入 `carried_gap_state` 以末根闭合价 MTM 结转（`ARCHIVE_GAP_MTM_LAST_OBSERVED_BAR_NO_DELIST_PENALTY`），下期若 `t_dec` 仍无 bar 则冻结仓位不发 `px=0` 幽灵成交，待恢复后按原 `signed_qty` 无缝衔接收益与资金费；若下期仍无任何新 bar 出现（累计断档 `>72h`），则自动因果转结为真实退市；② **真实退市/长停牌**（`>72h` 或退出因果 PIT 池）：按末根闭合 bar 强平并精确截止资金费至 `t_last_obs`，显式标记 `execution_semantics = EX_POST_LAST_OBSERVED_BAR_PROXY_NOT_EXECUTABLE_FILL`、`settlement_evidence_tier = L2_ARCHIVE_PROXY`（零后续 bar 记 `UNRECOVERABLE_HALT_ZERO_BARS` 与 `UNRECOVERABLE_ZERO_BARS_CARRY_ENTRY_PRICE_ASSUMPTION`），可选 `delist_exit_penalty_bps` 显式标注为 **`CANDIDATE_STRESS_ASSUMPTION_NOT_OBSERVED_EXECUTION`**（不冒充真实历史退市结算价）。

### 4.2 P4 下一代风险假设与科学定位修正
- **严禁事后条件归因误判**：明确将 **`0.5×` 恒定低杠杆** 定位为「**待验证独立假设**」，严禁依据此前 `MC-11` 半仓阶段的条件 Sharpe (`1.89`) 直接宣称恒定低杠杆具有收益优势。
- **单主动变化因素对照原则**：若未来 PIT 首测同时改变资产池（`fixed_20 → PIT Top-20`）、杠杆与退市规则，必须明确声明其属于「**整体新配置验证**」，不得宣称已独立识别单个机制的因果贡献；单因素因果识别须采用同 PIT 池、同窗口、同退市假设下的受控对照（如 `1.0× HWM` vs `0.5× 恒定`、`1.0×` vs `TREND_BEAR 0.5×`）。
- **合成边界验证（`CURRENTLY_VERIFIED` · 零真实试次）**：[test_pit_um_futures.py](../../tests/unit/test_pit_um_futures.py) 实证验证 `DELISTUSDT` 盘中崩盘退市强制按末根闭合 bar 结算并精确实现亏损、现金守恒误差 `< 0.1 USDT`、`0.5×` 恒定杠杆最大总敞口 `<= 0.50`、外生 BTC 熊市 `BEAR_SCALED` 因果触发，以及 `ANTUSDT` 2024 加密 / 2026 TradFi 因果切分。

## 五、Git 事实核对、治理口径与阶段封存清单

- **Git 提交与分支治理核验**：
  - 修正前序中间回调日志中 `4f2ef995` 与实际提交 `4ab85155` 的哈希差异：本地与远端 `origin/main` 权威历史链为 `3e86518b → 707dfc81 → ea1ae7e0 → db6f0660 → 7055bec9 → 4ab85155`（本轮最终收口修复再形成独立收口提交）。
  - `sigforge.governance check` 语义区分：`exit_code=0` 仅表示无 `BLOCK FAIL` 违规且 Frozen Zone（72/72）与架构边界全部通过；`verdict=PENDING` 系 `governance_state` 有意保留 `P5_FAIL_CLOSED`（缺 2026-08-31..09-03 连续链），绝不绕过。
  - 主分支 PR 保护记录：GitHub `main` 启用了 PR 规则，此前管理员直接推送触发 `Bypassed rule violations` 记录；不修改分支保护规则、不重写历史，后续代码变更严格遵守仓库既有分支与 PR 流程。
- **本阶段正式封存资产索引（进入稳定运行、前向证据积累与研究待命态）**：
  1. **15 次真实研究实验与归因档案**：`MC-01..12`、`MI-01..02`、`ME-01`（详见 `docs/research/2026-12-26-{batch1,batch2,batch3,multiyear-f3-cross-regime-results,phase2-pit-universe-and-portfolio-risk-audit}.md`）；
  2. **双层不可变历史快照**：`cs_mapt_multiyear`（`fixed_20`, `122 MB`）、`pit_um_futures`（`935` 永续+`50` 交割, `79.61 MB`, SHA256 `161d415d...`）、`pit_um_crypto_snapshot`（`267` 纯 Crypto 币 1h+Funding+Mark, `262.51 MB`, SHA256 `5ed7dca4...` / `56732fa6...`）；
  3. **不可变治理与授权账本**：`AMEND-02` 及历史合同、`audit.jsonl`（15 条 `RESERVE`）、`claims/`（15 文件）、`exploration_ledger.jsonl`（15 行）、`/etc/sigforge-governance/research_budget_frozen.json`（`440 root:sf`, `sf` 可读不可删改）与工作区 `BUDGET_FROZEN.json`；
  4. **已升级统一备份覆盖**：`scripts/ops/backup_sigforge_cloud.py` 已纳入 `forward_aux/pit_roster/`、三份 PIT/多年期数据清单及宿主机冻结哨兵；
  5. **下一代待批协议与 L3 缺口**：见 [2026-12-26-nextgen-risk-model-and-pit-research-protocol.md](2026-12-26-nextgen-risk-model-and-pit-research-protocol.md)（17/17 外部 L3 证据缺口明确保留，剩余 15 次额度保持冻结）。
