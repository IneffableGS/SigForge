# PHASE 10B/10C — Final Research Closure & Adversarial Synthesis

Date: 2026-08-21
Baseline HEAD: 8f3532f (Wave 2D closed)

## FINAL GATE

```
PROFITABILITY = NOT_PROVEN
CERTIFIED_CANDIDATE = NONE
REAL_TRADING = NO
PAPER/SHADOW = BLOCKED
RESEARCH_STATUS = CLOSED_OR_PAUSED
```

**唯一判定：不存在 certified candidate。** 22 bps net-CI-lower Certification
contract 在本研究空间内完全未被满足。

## 1. Research Evidence Matrix

全部为 purged/非重叠 OOS + canonical cost（funding 真实；spread/slippage 为
HYPOTHETICAL 假设，venue 未验证 -> 所有含 spread 的 cell fail-closed）。

| hypothesis family | dataset | symbols | horizon | direction | gross bps | cost bps | net bps | CI lower | samples | turnover | stability | certification | failure reason |
|---|---|---|---|---|---|---|---:|---:|---:|---:|---:|---|---|---|
| ml-direction (PHASE 10) | BTC/ETH 1h WF | 2 | h6/h12/h24 | both | n/a | 17-20 | -148.9..+0.6 | -280.1..-91.7 | 100s | n/a | none | NO | net CI lower << 22 |
| MOM-1 momentum (10B) | SOL 1h | 1 | h6/h12/h24 | both | -6.9..-0.3 | 18.9-21.1 | -28.0..-19.3 | -57.8..-27.5 | 731-2938 | 0.07-0.15 | negative IS/OOS/degraded | NO | negative net, CI < 22 |
| MR-1 mean reversion (10B) | SOL 1h | 1 | h6/h12/h24 | both | +1.4..+30.0 | 18.9-21.1 | -17.5..+8.9 | -54.3..-30.9 | 207-846 | 0.02 | fragile | NO | CI lower << 22 |
| FUND-1 funding contrarian (10B) | SOL 1h | 1 | h6/h12/h24 | both | -106..+92.5 | 18.9-21.1 | -127.5..+72.9 | -419..-74.7 | 7-19 | <0.001 | unstable | NO | samples 7-19 < 50, CI wide |
| W2A regime-MR (2A, post-fix) | SOL 1h + 19x4h | 20 | h6/h12/h24 | both/long/short | -57..+101 | 18.1+funding | -53.5..+53.3 | -127.0..-8.2 | 0-185 | 0.001-0.10 | mixed; not symbol-stable | NO | best CI lower -8.2 < 22 |
| W2B spread sensitivity (2B) | SOL 1h + 19x4h | 20 | h6/h12/h24 | both/long/short | same | 15.1-30.1 | -63..+48.5 | -125..+48.5 | 0-74 | low | same cells | NO | venue spread UNKNOWN -> fail-closed; best CI lower +48.5 has n=16<50 |
| W2C funding-rank carry (2C) | 19x4h | 19 | h6/h12/h24 | long/short/LS | -33.8..-25.4 (LS) | 18.1+funding | -53.4..-25.4 | -164..-43.1 | 11-50 | 0.24-0.98 | negative OOS | NO | negative net edge; carry +3..+11 bps cannot cover cost |
| W2D IS-calibrated regime (2D) | SOL 1h + 19x4h | 20 | h6/h12/h24 | both/long/short | -174..+460 | 18.1+funding | -173..+460 | -290..+56 | 0-671 | low | calibration reshuffles, not stable | NO | venue cost unverified; CI-low>22 cells have n<50; multiplicity/overfit |

Best single cell across the whole program: panel h24 RANG-S (2B, spread 0.5)
CI lower +48.5, but n=16 < 50 and venue spread unverified -> rejected.

## 2. Global audit

### 2.1 Multiplicity

Evaluated cells: PHASE 10 (6) + 10B (15) + 2A (54) + 2B (90) + 2C (3 portfolio)
+ 2D (54 model-cells) = **222 pre-registered cells**. None certified; no
multiplicity correction is needed for the verdict (all fail the base gate).
If a future cell approaches the gate, Bonferroni (0.05 / total-tested) applies.

### 2.2 Stability

- No cell is positive in IS, OOS, degraded-OOS, and cost-stressed OOS.
- Long/short legs always reported; the best panel cells are short-leg or
  both-leg effects with mixed per-symbol signs (e.g., TREND-L h6 panel:
  AVAX +233, SUI +228 vs ADA -25, ARB -104).
- W2D calibration improves some cells and worsens others (SOL RANG worse, panel
  TREND worse) -> no reliable regime-calibration improvement.

### 2.3 Cost completeness

- fee/slippage/precision: explicit documented assumptions (not UNKNOWN->0).
- funding: DATA_VERIFIED (Binance FAPI, 0% missing on the panel).
- spread: UNKNOWN (orderbook/trade tables empty) -> all cells with spread are
  `venue_cost_verified=False`; certification blocked by construction.
- impact: 0 only at small notional (documented assumption).

### 2.4 Leakage

- No lookahead: features/regime/funding backward-only; entry open[t+1].
- Fixed during Wave 2D: fast-path regime used 24-bar momentum while slow path
  used 20-bar. Canonical 20-bar definition now enforced with a regression test.
  The fix removed a false "SOL RANG h12 +29.5 bps" artifact (post-fix -53.5).
- No label leakage; no survivorship correction possible (survivor universe) -
  P1 disclosed throughout.

## 3. Answers

1. 是否存在 certified strategy？ **否。**
2. 值得继续的方向？ 只有两个挂起候选：(a) venue spread 数据到位后的
   ranging/short MR 敏感性复核；(b) 更长跨度的 funding-rank（需要更久的面板
   历史以满足 >= 50 独立 rebalance）。
3. 正式关闭的方向：ml-direction（无正 net alpha）；momentum/breakout 家族
   （全负）；funding-rank carry（OOS 净收益为负，carry 无法覆盖成本）。
4. DATA_INSUFFICIENT 暂停：任何依赖 venue spread 的方向（2B/2C/2D 的
   certification leg）；19-symbol 面板上的 h12/h24 独立样本数。
5. Survivorship/data-quality blocker：**是**。4h 面板是当前上市大盘宇宙
   （delisted 缺失）；venue spread 与历史盘口数据为空。这是当前研究空间
   无法产生 certified candidate 的主要数据约束。
6. 22 bps 是否完全未被满足？ **是**。没有任何 cell 达到
   `net CI lower >= 22 bps + >= 50 samples + venue-verified complete cost`。
7. PHASE 11 资格？ **不具备。** PHASE 11 保持 BLOCKED。

## 4. Verdict

```
CANDIDATE / NO-CANDIDATE = NO-CANDIDATE
```

不制造新假设、不修改任何 gate、不进入 PHASE 11、不下 Mainnet。后续研究
（若批准）应聚焦数据补全（历史 L1/盘口、更久的面板 funding 历史）而非新
参数搜索。

