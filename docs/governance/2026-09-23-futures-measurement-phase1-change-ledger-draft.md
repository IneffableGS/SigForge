# CHG DRAFT - Futures Measurement Phase 1 (Frozen Zone 外 measurement infrastructure)

- 日期：2026-09-23
- 状态：`DRAFT`（尚未写入 `docs/governance/CHANGE-LEDGER.md`；写入需 Human Gate / 提交授权）
- Baseline：`HEAD=e458222b53bb6f26913bd720153457ba437afb7e`，branch `master`，ahead origin/master 3
- 前置事实基线：`docs/audits/2026-09-23-futures-measurement-model-handoff.md`

## 1. 本变更做了什么

仅在 Frozen Zone 外补齐 Futures measurement 的 Phase 1 基础设施，全部保持
fail-closed，且不产生任何真实 measurement：

| 能力 | 模块 | 语义 |
| --- | --- | --- |
| account-scope resolver | `application/futures_account_scope.py` | 观测 facts + 可选 canonical binding；`CANONICAL_ACCOUNT_SCOPE_APPROVED=False` 时恒为 `UNPROVEN`；UNKNOWN 不写 0；`AccountSnapshot` 遇到未知余额/权限直接抛错 |
| fee provenance | `application/futures_provenance.py` | 仅真实 fill 的 commission amount/asset/trade id 可为 `OBSERVED`；传入 declared maker/taker rate 直接拒绝；无 fill 保持 UNKNOWN |
| funding provenance | `application/futures_provenance.py` | 复用 HG12-A `funding_income_adapter` 归因；仅当 adapter 声明 realized income 为账户账单证据时才产出 `REALIZED`/`NONE_OBSERVED`；fixture/行情类来源、覆盖不完整、funding rate 一律 UNKNOWN |
| HEDGE flat verifier | `application/futures_provenance.py` | 只读 position reader；`positionAmt == 0` 才是 FLAT，读不到即 UNKNOWN，绝不产生 flat proof |
| lifecycle 接线 | `application/futures_measurement_lifecycle.py` | identity + authorization(BM-AUTH-2) + account scope + fee/funding/flat/BBO → `EconomicSample` → `CanonicalSequence`；`FUTURES_MEASUREMENT_AUTHORIZATION_APPROVED=False` 时恒 BLOCKED |
| arrival-BBO 部署包 | `application/futures_bbo_deployment.py` | plan / dry-run / health / 有界 runner（`run_bounded_capture` 复用既有 B3 capture loop，跑完即停）；`BBO_CAPTURE_AUTHORIZED=False` 时 `require_capture_authorized()` 拒绝；只读 health 不创建缺失的 store |
| CLI | `cli/futures_measurement.py` | `status` / `account-scope` / `bbo-plan` / `bbo-dry-run` / `bbo-health` / `identity-requirements`，全部只读 |
| identity 离线 builder | `application/futures_research_identity.py` | 生成 Futures unit identity **草案**（canonical scope + economic-edge payload fingerprint）；拒绝复用 Spot/RG-05 行；`FINAL_IDENTITY_APPROVED=False` 时不产出最终 identity |
| governance check | `governance/checks/futures_measurement.py` | BLOCK 级：门禁常量必须关闭、禁止 layer5/strategy/candidate/certification 导入、禁止调度/无限循环、禁止引用 immutable Spot 行 |
| 契约常量化 | `contracts/futures_measurement.py` | 新增 `GOVERNED_MIN_NOTIONAL`（BTC 50 / ETH 20）供 `VenueFilter` 与 identity builder 共用，行为不变 |

## 2. 明确未触碰

```text
Frozen Zone（layer5_execution 等）        = 0 diff
binance_env / secrets / live_preflight   = 未修改
config/small_live, config/soak_demo      = 未修改
Production Authority / StrategyDecision / TradeIntent = 未触碰
C07 / C08 / layer5_execution             = 未触碰
BM-EDGE-ROUNDTRIP-1 identity / lock / dataset fingerprint = 未修改、未复用
ResearchRun / ResearchResult / ResearchEvidence / Candidate / Certification = 未创建
REAL_MEASUREMENT_AUTHORIZED              = FALSE（未改）
REAL_TRADING_ELIGIBLE                    = FALSE（未改，且本 plane 不引用）
MAINNET ORDERS / FUNDS MOVEMENT          = NONE
BBO continuous collector                 = 未启动
```

## 3. 仍然关闭的门（本变更不解锁任何一项）

```text
FUTURES_MEASUREMENT_AUTHORIZATION_APPROVED = False   (BM-AUTH-2 Human Gate)
CANONICAL_ACCOUNT_SCOPE_APPROVED           = False   (account scope Human Gate)
FINAL_IDENTITY_APPROVED                    = False   (Futures research-unit Human Gate)
BBO_CAPTURE_AUTHORIZED                     = False   (continuous capture Human Gate)
REAL_MEASUREMENT_AUTHORIZED                = False   (final measurement Human Gate)
```

## 4. 验证（本变更实测）

```text
pytest tests/test_futures_measurement_provenance.py             = 33 passed
pytest tests/test_futures_measurement_lifecycle.py              = 18 passed
pytest tests/test_futures_bbo_deployment.py                     = 9 passed
pytest tests/test_futures_research_identity.py                  = 10 passed
pytest tests/test_futures_measurement_cli.py                    = 4 passed
pytest tests/governance/test_futures_measurement_governance.py  = 5 passed
futures + governance focused run (含既有 runtime 契约测试)       = 224 passed
handoff-focused regression (bootstrap / HG12 / BBO / M2 系列)    = 264 passed
compileall = PASS
git diff --check = PASS
Frozen Zone diff = 0
data/orderbook_timeseries.db arrival_bbo_observations = 0 rows（未新增观测，文件 mtime 未变）
```

## 5. 回滚

删除本行对应的新增文件即可回到 Phase 1 之前的状态：全部为新增的 Frozen Zone 外
模块/测试/文档，唯一对既有文件的改动是 `contracts/futures_measurement.py` 的
`GOVERNED_MIN_NOTIONAL` 常量化（行为不变）与 `cli/main.py`、`governance/checks/__init__.py`
的注册行，以及 `application/futures_measurement_runtime.py` 中 `reconcile_fee`
改为复用 `futures_fee_provenance`（对外错误码仍为 `FEE_PROVENANCE_MISSING`）。
没有 store、数据库、配置或研究产物被写入，因此回滚不需要迁移或清理。

## 6. 下一步（不在本变更范围）

1. Human Gate：Futures research-unit identity + BM-AUTH-2 scope + account scope 定义。
2. Human Gate：arrival-BBO continuous capture 起点与窗口。
3. Human Gate：`REAL_MEASUREMENT_AUTHORIZED`（最后单独一票）。
