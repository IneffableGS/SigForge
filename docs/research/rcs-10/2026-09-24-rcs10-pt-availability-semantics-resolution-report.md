# RCS-10 — PT Availability Semantics Resolution Report

- Date (UTC): 2026-09-24
- HEAD: `e458222b…`(master, ahead 3;worktree 267 = 49 mod / 219 untracked;本轮写入 = 本报告 + amendment record + prereg v2)
- 结论:**PT_SEMANTICS = CONDITIONAL_PASS**(语义 A,批次级;PT rule 零修改)

## 1. PT Semantics Question

RCS-08:delay = received_time − exchange_timestamp,p50 ≈41.2h。
必须判定 received_time 语义:A=真实接收时间 / B=事后归档时间 / C=无法确定。

## 2. Evidence(按 §4 层级)

### P0 官方文档
cryptohftdata.com schema 页明确定义:`received_time` = **"collector clock, ns"**
(采集器时钟,纳秒)→ 官方支持语义 A(接收时间),非归档/批处理时间。[FACT(官方文档)]

### P1 SDK/source
SDK client.py 注释:`open_interest` 数据类型同时携带 `received_time` 与 `timestamp`,
去重以 `timestamp` 为键 —— received_time 为采集侧字段,非派生。[FACT]

### P4 实证(BTCUSDT 131,034 行)
```text
unique received_time = 10,884(非单一归档时间)→ 排除整体批量回填(B)
批次结构:≈12 行/poll 共享一个 received_time(REST 分页批次)
Spearman(ex_ts rank, recv rank) = 1.0(严格单调)
delay 分布:mean 41.11h,std 1.53h,min 0.064h,max 42.56h(紧集中,非重尾)
最新数据:2026-09-24 12:10+ 的行 delay ≈0.11h(≈6.7 分钟,近实时)
```
[FACT]

### 语义判定
```text
received_time = CHD collector clock 在收到该 poll 批次时的读数(语义 A,批次级)。
批内各行精确可得时间 ∈ [exchange_timestamp, received_time](保守上界)。
对市场参与者:Binance REST 快照在 snapshot 时点即公开可得,
  received_time 作为 availability 代理是【保守方向】(只会高估延迟)。
→ PT_DECISION = CONDITIONAL_PASS
  (条件:received_time 为批次级 collector clock;逐行精确可得性未知,
   但保守方向不违反 PT/leakage 纪律;PT rule received_time<=entry_time 零修改)
```

## 3. OOS GAP

维持 GAP RECORD(未静默修复),待 Human 澄清(同 RCS-09 §2)。

## 4. RCS09-AMEND-001 Assessment

提案已由 Human directive RCS-10 授权实施;PT = CONDITIONAL_PASS 不阻塞。
Amendment 内容(300/75 → 100/50 + 3/3 + PRELIMINARY_SURVIVOR)与 RCS-09 提案一致,
任何 outcome 均未参与修改决策(RCS-08 未计算 24h returns)。→ 已实施(见 amendment record)。

## 5. Final State

```text
RCS-10 = COMPLETED
PT_SEMANTICS = CONDITIONAL_PASS
PREREG = v2 AMENDED
RE-ADMISSION = 语义评估 PASS;机器检查(check_closed_revival)DEFERRED 至
  Research Unit admission 阶段(需要 admission artifact,尚未产生)
LOCK_READY = TRUE(评估;LOCK NOT RUN)
ResearchRun = NOT RUN
Production / Frozen Zone = UNCHANGED
```
