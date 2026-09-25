# H-OI-CASCADE-8H — Preregistration v2(AMENDED,pre-LOCK)

- Date (UTC): 2026-09-24
- Status: `PREREGISTRATION v2 — AMENDED(RCS09-AMEND-001 applied 2026-09-24),LOCK_READY_ASSESSMENT=TRUE`
  (dataset fingerprint 已钉死:`097d9be455d54d599a0e1d42c2a899da885001fd8d134a32a9f3f1a537fcf212`;
   本 v2 仅修订 Minimum sample 与 evidence grade(见文末 AMENDMENT 段),
   hypothesis/mechanism/事件定义/outcome/cost/horizon/PT rule 零修改)
- Admission: PASS(2026-09-24,15 项检查,见 rcs01-chain-record.md §F.2)
- 信息授权: `DEC-RESEARCH-INFORMATION-REENTRY-2026-09-24` = APPROVED
- 采集授权: **REQUIRED BUT UNSIGNED**(`DEC-RESEARCH-DATA-ACQ` 未批准 → 不得采集)

## 1. Hypothesis(冻结语义)

```text
IF   在 8h 结算 bar t:ΔOI_8h > 0(持仓扩张)
     且 funding_8h ≠ 0 且 sign(funding_8h) != sign(price_ret_8h)
     (即:持仓逆价格方向扩张,且 funding 标识出拥挤侧——
      funding>0=多头拥挤,funding<0=空头拥挤)
THEN 未来 24h perp 收益的均值方向 = -sign(funding_8h)
     (拥挤多头+价格下跌 → 继续下行;拥挤空头+价格上涨 → 继续上行)
BECAUSE 拥挤侧在价格逆向移动中继续建仓 → 保证金压力 → 强平级联
     (M-CROWD / M-DELEVER)
```

单侧统一假设(方向由 funding 符号先验固定),非两次独立检验。
All X 变量均为 entry-known(IS-OI 4h→8h 聚合、IS-FUNDING、IS-OHLCV;when_available=entry-known)。

## 2. Evaluation Contract(冻结)

- Outcome: t→t+24h perp close-to-close return − 14bps RT − 持仓期 realized funding
- Sampling: 8h 结算 bar;事件驱动(满足 §1 条件的 bar),事件间不重叠(24h 间隔强制)
- Threshold DoF: **零连续阈值**(仅符号条件);P 值单侧 circular block bootstrap(block=21 事件≈7d,B=2000,seed 固定)
- Split: 按时间 70% IS / 30% OOS,7 天 embargo;OOS 为唯一 confirmatory
- Minimum sample(v2,经 RCS09-AMEND-001 修订,原 300/75 见 AMENDMENT 段):
  pooled OOS n≥100 且每 symbol ≥50,且 3/3 symbols 复制;否则 INCONCLUSIVE
- Research gate: OOS mean net > 0 且 bootstrap p<0.05;fail → 关闭,不得条件化拯救
- Replication: 3 symbols 符号一致性 ≥2/3 必需;IS/OOS 方向一致必需
- Multiplicity: 本 prereg 1 个检验;后续任何变体(如阈值化、其他窗口)均为新 hypothesis,须重新 admission
- Stop: 采集覆盖不足最低样本 → INCONCLUSIVE(不得放宽)

## 3. Dataset Identity(PENDING)

- Sources: IS-OI(Binance fapi openInterestHist 30d backfill + forward,或替代历史源)+ IS-FUNDING + IS-OHLCV(1h→8h)
- Symbols: BTCUSDT, ETHUSDT, SOLUSDT
- Window: ≥24 个月(目标 ≥36)
- dataset_fingerprint: **PENDING — 于 LOCK 前由 manifest(sha256-per-file)钉死**
- 数据在 `DEC-RESEARCH-DATA-ACQ`(未签署)批准前不得采集

## 4. Closed-Revival Statement

与 H-OI-8H(closed:8h ΔOI 无条件方向跟随,单 symbol 180d)的区别:
(a) 增加 funding 符号与价格背离条件(拥挤侧识别);(b) 方向由机制先验固定而非跟随 ΔOI;
(c) 多 symbol、≥24mo;(d) 本文件先于任何 OI 新数据存在(mechanism-first 证据:本 draft 创建于采集之前)。

## 5. Reopening/Stop

- OOS gate FAIL → CLOSED(closed_scope = 本构造);
- 采集覆盖 < minimum sample → INCONCLUSIVE;
- provider/数据质量不可靠 → STOP,更换来源需重新 §3 登记。

## 6. AMENDMENT v2 — RCS09-AMEND-001(applied 2026-09-24,pre-Research-Run)

```text
amendment_id  = RCS09-AMEND-001
reason        = 300/75 经审计为 DESIGN CHOICE/HEURISTIC(仓库 canonical 样本惯例
                为 n≥50;无针对本 hypothesis 的 power 推导);CHD 窗口 ≈15mo 下
                pooled OOS 实际 141/270/272,per-symbol SOL 22–63
old_minimum   = pooled OOS n≥300 且每 symbol n≥75
new_minimum   = pooled OOS n≥100 且每 symbol n≥50,3/3 symbols 复制保留
evidence_grade= PRELIMINARY_SURVIVOR(非 Certification eligible;
                22bps/n>=50/net>0 Certification plane 不变)
PT_SEMANTICS_RESOLUTION = received_time = CHD collector clock(官方文档
                "collector clock, ns"),批次级(≈12 行/poll)真实接收时间;
                实证:Spearman(ex_ts,recv)=1.0,delay 集中 41.2h±1.5h,
                最新数据延迟 ≈0.1h → 语义 A(批次级),非事后归档时间。
                received_time <= entry_time 为保守(高估可得性方向的严格化),
                CONDITIONAL_PASS;PT rule 零修改。
effective_before_research_run = true(任何 24h outcome 计算之前)
authorized_by = Human directive RCS-10(2026-09-24)+ Gate §10.4 APPROVED
OOS GAP RECORD: prereg 未区分 internal-holdout 与 rule-freeze-point 两种 OOS
                语义 —— 保留待 Human 澄清(未静默修复)
dataset_fingerprint = 097d9be455d54d599a0e1d42c2a899da885001fd8d134a32a9f3f1a537fcf212
```

不变项(任何一项变动即 STOP):mechanism / X 定义(ΔOI_8h 符号条件)/
funding 条件 / price-return 条件 / 事件定义 / horizon(24h)/ cost(14bps)/
funding 处理 / symbols / same-venue policy / PT rule / leakage rules /
split(70/30+7d embargo)/ bootstrap 参数。
