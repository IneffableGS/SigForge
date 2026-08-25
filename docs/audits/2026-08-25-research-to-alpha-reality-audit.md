# Research-to-Alpha Reality Audit

- 日期：2026-08-25（Asia/Shanghai）
- 基线：`master` @ `2dfe056`（生产代码 0 diff，Frozen Zone 0 diff）
- 性质：只读。从 Data Acquisition 到 Alpha Execution 逐节点反向追踪真实
  caller / 数据源 / 时间语义 / 数据血缘 / 计算 / 测试 / production wiring。

## 0. 结论先行（五级判定）

```text
DATA_REALITY     = REAL      （Binance 真实 klines+funding，snapshot sha256，venue-verified L1）
RESEARCH_REALITY = SOUND     （purged OOS + embargo，entry t+1 open / exit t+1+horizon close）
FACTOR_REALITY   = SOUND     （backward-looking 特征，donchian shift(1)，causal regime）
EVIDENCE_REALITY = SOUND     （measurement_source="measured" 门 + 真实市场 provenance + WORM）
ALPHA_REALITY    = HONEST    （无 candidate，链 fail-closed，无证据伪闭环）
```

未发现 look-ahead / data leakage / future data / synthetic 混入 / timestamp 错位 /
成本语义错误 / OOS 污染 / selection bias 导致的假性完成。无 MUST_FIX。

## 1. Data Acquisition → Data Integrity

| 节点 | 真实 caller | 数据源 | 证据 |
| --- | --- | --- | --- |
| R3 klines | scripts/r3_window_research_data.py | Binance USDS-M futures monthly archives（data.binance.vision） | fetch_klines |
| funding | 同上 | Binance FAPI fundingRate | fetch_binance_funding |
| R2 L1 book ticker | scripts/r2_official_acquisition.py | Binance official bookTicker（venue） | S:/sigforge/r2_l1/r2_l1.db |
| 完整性 | snapshot.py create_snapshot/load_snapshot_manifest | sha256 逐文件 + snapshot 指纹 | fail-closed on mismatch |

结论：真实数据，非 mock/synthetic；指纹校验 fail-closed。

## 2. Feature / Factor（look-ahead 检查）

- `features.py::build_causal_frame`：`pct_change`、`rolling`、`donchian_*.shift(1)`，
  全部 backward-looking。
- `signal_columns`：MOM/MR/VOLB/RGMOM/FUND 均由因果 frame 派生。
- `regime_columns`：由 `volatility_20` + `momentum_20`（backward）派生，causal。

结论：无 look-ahead、无 future data。FACTOR_REALITY=SOUND。

## 3. Backtest → OOS/Purged Validation

- `evaluator.py::evaluate_signal_array`：signal 取 `signals[t]`（t 及以前），
  entry=`bars[t+1].open`，exit=`bars[t+1+horizon].close`，`last_sample=n-horizon-2`。
- `wave2a.py::_window_bounds`：OOS start = 0.6n + purge(horizon) + embargo(max(horizon,1%n))，
  IS/OOS 之间有 horizon 长度 purge+embargo，无重叠泄漏。
- `wave2d.py::time_block_bootstrap_mean_ci`：按决策时间戳聚类重采样，避免截面相关
  高估显著性。

结论：无 OOS 污染、无 look-ahead。RESEARCH_REALITY=SOUND。

## 4. Cost / 成交语义

- `base_round_trip_cost_bps()` = 18.1bps（taker 5/leg + spread 2/leg + slippage 2/leg
  ×2 + precision 0.1），不含 funding。
- `funding_bps_per_bar()`：按 holding 占比计 funding；`_net_bps` 按 long/short 符号
  应用；UNKNOWN funding → None（fail-closed，不当零）。
- R3 认证路径用 `StoreSpreadProvider`（R2 L1 venue-verified spread），非 2bps 假设。

结论：成本语义正确，venue-verified。RESEARCH_REALITY 进一步确认。

## 5. Evidence → Candidate → Certification（synthetic / 伪闭环检查）

- `evidence_validation.validate_alpha_evidence`：要求 `measurement_source=="measured"`
  （拒绝 injected）、`window_returns_source` 非空、样本≥阈值、horizon 匹配、
  时间新鲜、指纹存在；任一不满足 → None（fail-closed）。
- `validation_runner.py:386`：`measurement_source="injected" if injected else "measured"`，
  只有真实 OOS 回测才标记 measured。
- `claim_evidence.load_claim_evidence`：REAL-PROV 校验（trace 可解、universe 指纹、
  panel 覆盖、factor/sample 匹配），拒绝注入证据。
- `certify_candidate`：22bps + 50 samples + positive net，fail-closed。

结论：synthetic/mock 数据在 evidence 层被拒绝，无证据伪闭环。EVIDENCE_REALITY=SOUND。

## 6. Alpha Execution（真实 caller 追踪）

- candidate → StrategyEngine → strategy_decision_to_intent（entry 已修复为 market）→
  HITL → OMS → venue → protection → exit → reconciliation → outcome，链已接线。
- 当前 `CERTIFIED_CANDIDATE=NONE`，整条链 fail-closed，无真实 alpha outcome。

结论：ALPHA_REALITY=HONEST（无伪造 candidate、无假性完成）。

## 7. 唯一治理级观察（非 blocker）

1. multiplicity / family-wise 校正：Wave 2A 的 27 cell 各自 `tests_conducted=1`，
  跨 cell 的 family-wise error rate 未显式校正；但当前无一 cell 通过，故无 false
  positive 风险（selection bias 控制可加强，非 MUST_FIX）。
2. R4 momentum 脚本（本会话研究产物，非认证路径）用 2bps spread 假设而非 venue
  spread；因全部信号为负净边缘，结论不变，且该脚本不入 certification 路径。

## 8. 最终判定

```text
REAL_TRADING_BLOCKER = NONE
MUST_FIX             = NONE
NOT_BLOCKING         = multiplicity family-wise 校正（治理）、candidate 外部条件

「如果明天出现 certified candidate，前面的 Research→Evidence 是否真的可信？」
答：可信。特征/信号 backward-looking 无 look-ahead；OOS purge+embargo 无污染；
cost venue-verified；evidence 要求 measured 且 fail-closed；candidate 认证 22bps+50
不放松。前提是未来产生 candidate 的研究沿用同样的 leak-free 纪律。
```

完成审计后停止，不创建 Wave/Sprint/backlog，不扩展研究。
