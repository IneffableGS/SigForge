# Alpha Source Landscape Audit — 2026-08-29（只读）

* 模式：read-only；未下载任何数据；未修改 Frozen Zone / Gate / evaluator /
  evidence semantics；未创建 prereg；未执行 Discovery/OOS；未交易；P5 完全隔离。
* 方法：逐项核对现有 evidence（prereg / discovery_results / verifier /
  certification / closure / R2 manifest），并只读探测 Binance 官方 archive
  的 dataset 存在性与覆盖起点；不依据代码推测“已测试”。

## 1. 已实际测试并 CLOSED / REJECTED 的 Alpha Family（evidence 逐项核对）

| family | evidence | 结论 |
|---|---|---|
| R3（RSI 均值回归×regime×direction，27 cells） | `docs/research/2026-08-27-alpha-discovery-landscape.md` | 全部未过（样本不足/CI<22/净负）→ 伪证 |
| R4（MOM/RGMOM/VOLB 动量，9 cells） | 同上 | 全部净负 → 伪证 |
| wave2c（无条件 funding carry） | 同上 | SOL+panel OOS 净负 → 伪证 |
| SOL/USDT 6h（OHLCV-only 6 families / funding-aug 30 / BTC-ETH 24） | `docs/audits/2026-08-18-alpha-recovery-result.md` | `NO_CERTIFIED_CANDIDATE` |
| H-XSEC-4H（k24-h24，r3_window 1458 bars） | `docs/audits/2026-08-27-h-xsec-official-evidence/certification_decision.json` | NOT CERTIFIED（robustness FAIL：short 腿显著为负、IS/OOS 方向不一致、multiplicity 未建立、CASE F） |
| H-XSEC-4H-CHD-2026-08-R1（9 cells） | `docs/audits/2026-08-28-h-xsec-chd-r1-closure/final_closure.json` | `R1_NOT_CERTIFIED_CLOSED`，certification_eligible=NONE |
| H-FUNDREV-CHD-2026-08-R1（3 cells） | `docs/audits/2026-08-28-h-fundrev-discovery/discovery_results.json` | `HONESTLY_REJECTED_CLOSED`，eligible=[] |
| H-VOLX-CHD-2026-08-R1（3 cells） | `docs/audits/2026-08-28-h-volx-discovery/discovery_results.json` | `HONESTLY_REJECTED_CLOSED`，eligible=[] |
| H-LIQX-CHD-2026-08-R1（3 cells） | `docs/audits/2026-08-28-h-liqx-discovery/discovery_results.json` | `HONESTLY_REJECTED_CLOSED`，eligible=[] |
| H-OFLOW-CHD-2026-08-R1（3 cells） | `docs/audits/2026-08-29-h-oflow-cryptohftdata-discovery/discovery_results.json` | `HONESTLY_REJECTED_CLOSED`，eligible=[]（primary h12 net −27.26、CI-low −66.98） |

`TESTED_AND_VALIDATED = []`（仓库不存在任何 CERTIFIED_CANDIDATE）。

## 2. Alpha Source 分类

| source | 分类 |
|---|---|
| 价格/OHLCV 派生（MR、动量、波动率、成交量水平、横截面强弱） | TESTED_AND_FAILED |
| Funding（无条件 carry、funding 水平） | TESTED_AND_FAILED |
| aggTrades 订单流不平衡（trade aggressor） | TESTED_AND_FAILED（OFLOW） |
| BTC lead-lag → alt 篮子（H-LEADLAG-BTC） | NOT_TESTED（未注册；SOL 级 BTC/ETH 仅单标尺） |
| 极端 funding×regime 条件反转（H-FUNDXREG） | NOT_TESTED / OVERLAPPING（同 funding 源，构造不同） |
| BBO/报价侧微观结构（spread/报价不平衡） | NOT_TESTED |
| OI / 持仓（官方 daily metrics） | NOT_TESTED |
| Basis（premium/mark/index klines） | NOT_TESTED（与 funding 经济驱动部分重叠） |
| Liquidation | DATA_MISSING（无官方历史 archive） |
| Cross-venue | DATA_MISSING（仅实时 fetch） |
| News/Social/Onchain（santiment/coinglass/cryptoquant/defillama/fred/etf） | DATA_INSUFFICIENT（外部 API，无确定性 archive，先前 landscape 已暂缓） |

## 3. 数据能力矩阵（实测/只读探测）

| 数据 | 真实可得 | 历史覆盖 | 确定性 archive | 仓库能力 | 已落地 |
|---|---|---|---|---|---|
| OHLCV 4h | ✅ | r3_window 2023-06..2024-03（1458×4h×19）；cryptohftdata 2026-04..08（746×4h×19）；SOL 1h 6y | ✅ 官方 klines | ✅ canonical 数据集 | 完整（对应窗口） |
| Funding | ✅ | 同上 + SOL 6y + OFLOW 2023-06/07 monthly | ✅ 官方 fundingRate | ✅ canonical + orderflow provider | 完整 |
| aggTrades | ✅ | 2023-06-01..07-31 ×19（61 天/366 bar/299.6M rows） | ✅ | ✅ orderflow.py 全链路 | 完整（61 天） |
| raw trades | ✅ | 官方 daily trades 2019-09+ | ✅ | ❌ 无专门 provider | 无 |
| bookTicker/BBO | ✅ | 官方 daily bookTicker 2023-05-16+；R2 窗口 2023-06-01..2024-03-29 19 symbols 完整 | ✅ | ✅ BinanceOfficialBookTickerProvider + l1_acquisition + MicrostructureStore spread | R2 probe-only 57 天/137M rows（storage-constrained），全窗口未采 |
| bookDepth/orderbook | ✅ | 官方 daily bookDepth 2023-01-01+ | ✅ | 仅 forward WS（timeseries 空） | 无 |
| OI | ✅ | 官方 daily metrics 2020-09+（日频）；API hist 仅近 30 天 | ✅ | 仅 API 近窗 fetch；feature_store 空 | SOL ~20 天 |
| long/short、taker ratio | ✅ | 官方 daily metrics 2020-09+ | ✅ | ❌ | 无 |
| basis（premium/mark/index klines） | ✅ | 官方 archive 2019-12+ | ✅ | ❌ | 无 |
| Liquidation | ❌ | 无官方 archive | ❌ | forward WS rollup + xoomar 市场级 24h + 付费 API client | 空 |
| Cross-venue | ❌ | 无确定性历史 | ❌ | ccxt（okx/bybit）实时 + coingecko fallback | 无 |

> 重要修正：2026-08-18 recovery 与 2026-08-27 landscape 中“OI 历史仅 ~30 天/不可得”
> 指的是当时**已采集数据**；官方 archive 的 `futures/um/daily/metrics/` 自 2020-09 起
> 存在确定性日频 metrics（含 OI/多空比值类字段），本审计已只读探测确认文件存在。

## 4. 未测试 source 的可研究性（真实可得/覆盖/确定性/独立假设/值得 prereg）

1. **BBO/报价侧微观结构（bookTicker）**：✅archive 真实（2023-05-16+，R2 窗口完整）；
   ✅确定性（daily zip+CHECKSUM）；✅经济独立（报价侧 spread/报价不平衡，区别于已失败的
   trade-flow OFLOW）；✅仓库能力已存在（官方 provider + spread store + acquisition 管线）；
   → **值得 prereg**（唯一四要素全部已成立）。
2. **OI/持仓（metrics）**：✅archive 真实（2020-09+）；✅确定性；✅假设独立（持仓变化 vs 价格）；
   但为日频 → 4h 面板样本受限；schema 需采集前验证；仓库缺 archive provider（新工程）；
   → 中优先级。
3. **Basis（premium/mark/index）**：✅archive 真实（2019-12+）；✅确定性；
   经济驱动与 funding/carry 部分重叠（注意避免伪独立）；仓库缺 provider；
   → 中优先级。
4. **Depth/OFI（bookDepth）**：✅archive 真实（2023-01+）；✅确定性；✅独立假设；
   但文件量大、仓库仅 forward 能力（历史采集+解析需新工程）→ 中高实现成本。
5. **Liquidation**：❌无官方历史 archive（forceOrder 流不归档）；xoomar 仅市场级 24h；
   付费 API（coinglass/coinalyze）无确定性 archive → **DATA_MISSING**（仅 forward）。
6. **Cross-venue**：❌无确定性历史 archive（ccxt 仅实时）→ **DATA_MISSING**。
7. **News/Social/Onchain**：外部 API、无确定性 archive、复杂度高 → **DATA_INSUFFICIENT**（延续 08-27 暂缓结论）。

## 5. 结论

### A. 已耗尽的研究空间

OHLCV 单标尺时序（MR/动量/波动/成交量水平/横截面强弱）、无条件 funding carry、
aggTrades trade-flow 不平衡（61 天窗口）。共 10 个 family/单元全部 CLOSED/REJECTED，
`TESTED_AND_VALIDATED = []`。

### B. 真正独立且数据可行的下一批 alpha source

1. **BBO/报价侧微观结构（bookTicker spread/报价不平衡）** — 能力+数据+确定性+独立性全部已成立；
2. **OI/持仓（官方 daily metrics）** — 可用确定性，日频，需新 provider；
3. **Basis dislocation（premium/mark/index klines）** — 可用确定性，注意与 funding 驱动重叠。

### C. 数据不可得/覆盖不足的 source

Liquidation（无官方历史）、Cross-venue（无确定性历史）、Depth 全历史（archive 在但缺能力+体量大）、
OI 4h 频（archive 日频；API 近窗）、News/Social/Onchain（无确定性 archive）。

### D. 是否值得继续 Research

**值得**。OFLOW（trade-flow）失败并未证伪报价侧微观结构（不同信息集/可观测物）；
且官方 archive 提供了此前被误判为“不可得”的 OI/basis/BBO 确定性历史。

### E. 唯一优先级最高的下一数据能力方向

**bookTicker/BBO 报价侧微观结构**（官方 daily bookTicker archive，对齐 R2 窗口
2023-06-01..2024-03-29）：复用既有 `BinanceOfficialBookTickerProvider` +
`l1_acquisition` + `MicrostructureStore`，从 probe-only（57 天）扩展到完整 R2 窗口，
形成真实、确定性、可指纹的历史 BBO 数据集，再进入新的独立 prereg。

## 6. 约束

* 本审计只读；未修改任何 Frozen Zone / Gate / evaluator / evidence semantics；
  P5 保持 `P5_IN_PROGRESS`（day-0 2026-08-28T14:43:25Z，qualifying [08-28,08-29]），零触碰。
* 任何下一 Research Unit 必须先由人工批准新的 preregistration；本审计不构成任何授权。
