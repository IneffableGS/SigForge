# Alpha Discovery Landscape（2026-08-27）

- 基线：`origin/master` @ `cffe889`
- 性质：研究设计与数据现状审计。不实现 production 功能，不改 Gate，不改 Frozen
  Zone，不执行真实交易，不创建 Wave/Sprint/backlog。
- 目标：回答「在当前真实数据与验证协议下，什么方向有机会成为 CERTIFIED_CANDIDATE」。

## 0. 数据现实（先于一切，实测确认）

| 数据 | 现状 | 证据 |
| --- | --- | --- |
| OHLCV | ✅ REAL | r3_window 19-symbol 4h（2023-06..2024-03）、SOL 1h 6 年、phase13 4h（2026-04..08） |
| Funding | ✅ REAL | 19 symbols 同窗口 + SOL 6 年（phase10c/r3_window/production_alpha） |
| OI | ⚠️ PARTIAL | 仅 SOL 1h，~500 行（2026-07-26..08-15，约 20 天）→ **历史研究 DATA_GAP** |
| L1 bookTicker | ⚠️ 稀疏 | S:/sigforge/r2_l1/r2_l1.db 137M 行，但**每 symbol 仅 3 个分散日**（acquisition_manifest 实测）→ 够成本验证，**不够历史 spread 信号** |
| Orderbook depth | ❌ EMPTY | orderbook_timeseries.db 0 行 |
| Liquidation | ❌ EMPTY | liquidation_rollup.db 0 行 |
| aggTrade/trades | ❌ EMPTY | trades_timeseries.db 1 字节占位 |

结论：**当前真正可用于历史研究的只有 OHLCV + Funding**（在 R2 窗口 / SOL 6 年 /
phase13 面板三个数据集上）。任何需要 OI / 深度盘口 / 成交流 / 清算 的 Alpha family
在历史上都是 DATA_GAP，只能作为 forward-collection 方向，不能现在设计假研究。

## 1. 已测试假设盘点（真实结果）

| 家族 | 测试 | 结果 | 分类 |
| --- | --- | --- | --- |
| RSI 均值回归 × regime × direction（R3） | 27 cells | 全未过：样本不足或 CI<22 或净边缘为负 | **证伪**（该信号空间） |
| 动量族 MOM/RGMOM/VOLB（R4） | 9 cells | 全负净边缘 | **证伪** |
| Funding carry（wave2c） | SOL+panel | OOS 净边缘为负 | **证伪**（无条件 carry） |

「证伪」只适用于**已测的构造与窗口**，不是「市场没有 Alpha」。

## 2. 研究空间空白（不堆传统指标）

- 单标的时序信号已基本耗尽（MR/动量/突破/funding 均负）。
- 真正未测的空白（且当前数据可支撑）：
  1. **横截面相对强弱**（19-symbol 面板内做多强/做空弱）——与 R3 单标的构造不同。
  2. **BTC 领先 → 山寨补涨/补跌（lead-lag）**——市场结构驱动。
  3. **极端 funding × regime 的条件反转**——在无条件 carry 失败基础上做条件化。
- 数据 GAP 方向（只能 forward-collection，不能现在研究）：order flow、清算级联、
  OI 持仓、深度盘口失衡、历史 spread 信号。

## 3. 候选方向详析

### D1 横截面相对强弱（19-symbol 4h，OHLCV）

- Economic hypothesis：加密 alt 在短中期存在横截面动量/反转的持续性差异（相对
  BTC 的 dispersion）。
- Required data：OHLCV（✅ 已有）；无需 funding。
- Feature：trailing k-bar 相对收益排名（k=6/12/24 bars）。
- Signal：long top-3 / short bottom-3（等权），持有 h=6/12/24 bars。
- 为什么可能 >22bps：横截面多空对冲掉 beta，暴露纯 dispersion；19-symbol 的
  dispersion 在 4h 上真实存在。
- Failure modes：19 币高度相关（同期涨跌），时间聚类后有效 n 小；流动性/滑点被
  低估；单边集中风险。
- Look-ahead 风险：排名必须用 t 及以前收益，t+1 open 入场（复用 evaluator）。
- Multiple-testing：k、h、top-N 组合需**预注册** + multiplicity 记账。
- OOS：R2 窗口 300 天 / 4h，purged OOS（60/40），时间块 bootstrap CI。

### D2 BTC lead-lag → alt（OHLCV）

- Economic hypothesis：BTC 是市场主导，alt 的反应滞后 1–2 个 4h bar；BTC 强趋势
  后 alt 补涨/补跌。
- Data：OHLCV（✅）。
- Feature：BTC 过去 k-bar 收益方向/大小（causal）。
- Signal：BTC 趋势方向 → 等权做多/做空 alt 篮子。
- 为什么可能 >22bps：lead-lag 是真实市场摩擦，方向性强于单标的时序信号。
- Failure modes：滞后可能被快速套利磨平；同期波动放大；篮子相关 → 时间聚类 n 小。
- OOS：同 D1 协议。

### D3 极端 funding × regime 条件反转（funding + OHLCV）

- Economic hypothesis：极端正 funding（拥挤多头）在震荡/高波动 regime 更容易反转；
  极端负 funding 在趋势 regime 更可能延续（carry 与动量叠加）。
- Data：funding（✅）+ OHLCV（✅）。
- Feature：funding 分位（e.g. |funding| > 90th pct）+ regime label（已有
  build_causal_frame）。
- Signal：极端 funding + regime 条件方向。
- 为什么可能 >22bps：无条件 carry 负，但**条件化**可能翻转符号；这是新的构造。
- Failure modes：极端 funding 样本稀疏（每个 symbol 一年几十次）；regime 定义漂移；
  funding 滞后于价格。

### 不进入第一轮（DATA_GAP 或低优先级）

- Order flow / trade imbalance：无 aggTrade → DATA_GAP。
- Liquidation cascade：无清算数据 → DATA_GAP。
- OI positioning：OI 仅 SOL 20 天 → DATA_GAP。
- 深度盘口失衡：orderbook_timeseries 空 → DATA_GAP。
- 历史 spread 微观结构信号：L1 每 symbol 仅 3 天 → DATA_GAP（只能 forward）。
- 另类数据（新闻/宏观/链上）：部分存在但无法构成 22bps CI 下界的稳定 edge，
  且混杂度高，暂缓。

## 4. 方向排序（信息价值 / 数据可得 / 潜在 edge / 成本 / 污染风险）

| 排序 | 方向 | 数据 | 潜在 edge | 实施成本 | 污染风险 |
| --- | --- | --- | --- | --- | --- |
| 1 | D1 横截面相对强弱 | ✅ | 中-高 | 低 | 中（多重测试） |
| 2 | D2 BTC lead-lag | ✅ | 中 | 低 | 中 |
| 3 | D3 极端 funding×regime | ✅ | 中 | 低-中 | 高（稀疏+regime） |
| 4 | forward 微观结构（L1/清算/OI） | ⚠️ 需采集 | 未知 | 高 | 低 |

## 5. 第一轮 Discovery 范围

进入第一轮：D1、D2（两者都用已有 OHLCV，复用现有 evaluator/OOS/CI 框架，成本
最低、污染可控）。D3 作为第二轮候选（需更仔细的稀疏样本处理）。所有 DATA_GAP
方向明确标记为 NOT_YET_RESEARCHABLE，不设计假研究。

## 6. Research → Certification Protocol

```text
Pre-register（写死 hypothesis_id/参数/窗口/方向，先于任何运行）
  → Freeze Hypothesis（证据冻结，含参数）
  → IS calibration（仅 IS，purged；参数不许回看 OOS）
  → OOS evaluation（一次性，不复跑不重切）
  → Replication（用 dataset_fingerprint + evidence_id 复现，结果一致/可解释等价）
  → Certification（CI_lower>=22 AND samples>=50 AND net>0，venue cost）
```

每个 hypothesis 独立记录：evidence_id、dataset_fingerprint、cost_bps、CI 方法
（正态或 bootstrap）、multiplicity、reasons。全部 cell 写入，不隐藏失败。

## 7. 防滥用控制（写死规则）

- p-hacking：禁止「跑完再选参数」；参数在 pre-registration 冻结。
- multiple testing：每波假设数量受限（第一轮 ≤ 6 个 cell）；multipity 记账
  （MULTIPLICITY_CORRECTION_REQUIRED 由 governance 自动标记）。
- repeated OOS peeking：OOS 只评估一次；失败即记录，不调参重跑。
- parameter overfit：IS-only calibration + purge/embargo；参数不许见 OOS。
- selection bias：全部 cell 报告，含失败；禁止只报通过者。
- regime cherry-picking：regime 定义 pre-registered；禁止事后选 regime。
- look-ahead：排名/信号只用 t 及以前，t+1 open 入场，t+1+horizon close 退出
  （复用 evaluator，天然 causal）。

## 8. Top 3 Alpha Hypotheses（下一阶段真正该研究的）

1. **H-XSEC-4H**：19-symbol 面板内 trailing k-bar 相对强弱排名，long top-3 /
   short bottom-3，持有 6/12/24 bars（D1）。
2. **H-LEADLAG-BTC**：BTC 过去 k-bar 方向 → 等权 alt 篮子同向，持有 6/12/24
   bars（D2）。
3. **H-FUNDXREG**：极端 funding 分位 × regime 的条件反转（D3，第二轮）。

三者都只用当前**真实已有**的 OHLCV + Funding，复用现有 purged-OOS evaluator 与
22bps 认证协议。任何结果都以 code + evidence 为准；不保证产生 candidate，目标
是提高发现真实 Alpha 的概率并保持 Evidence Reality。

## 9. 约束声明

未修改 production code/config/gate/Frozen Zone；未创建 Wave/Sprint/backlog；未执行
真实交易；未伪造数据或 evidence；所有 DATA_GAP 明确标记。
