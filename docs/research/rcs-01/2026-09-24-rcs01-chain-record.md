# RCS-01 — Information → Mechanism → Hypothesis → Research Unit — Chain Record

- Date (UTC): 2026-09-24
- HEAD: `e458222b53bb6f26913bd720153457ba437afb7e`(master, ahead 3)
- Gate basis: `DEC-RESEARCH-INFORMATION-REENTRY-2026-09-24` = APPROVED;
  `DEC-RESEARCH-DATA-ACQ-2026-09-24` = **UNSIGNED**(全仓 grep:仅存在于两份审计文档中,无 decision record)

## A. Information Source Audit(Phase A)

### IS-OI
- Existing data: `data/oi_research_unit/`(BTC/USDT, 4h OI ×1080 行 ≈180d, 8h funding ×540, 1h OHLCV ×4321;provider=Gate.io contract_stats — Binance 451;fingerprint `fff034c7…`,sha256-per-file manifest)+ `.partial_*` 目录。gap/重复:验证于 H-OI-8H 单元(validation.json PASS)。lookahead 风险:低(结算快照,entry-known)。
- Existing capability: `scripts/oi_unit_collect.py / prepare.py / discovery.py`(REST 分页 + 指纹 + fail-closed 校验)——完整可复用,provider 为 Gate.io;Binance OI 历史仅 ≈30d backfill。
- Existing usage: H-OI-8H(REJECTED/CLOSED, OOS net −58.57bps, n=70)。scope 限制:单 symbol、180d、纯 ΔOI 方向。
- **Contract 判定:现有数据不满足本 Sprint 新 hypothesis 最低样本(≥3sym×≥24mo)→ 不足以 LOCK/Run。**

### IS-BBO
- Existing data: 无长历史(`data/cryptohftdata_bbo_v1` 仅 e2e 日志;5000obs/90s = INSUFFICIENT FOR RESEARCH)。
- Existing capability: `layer1_data/sources/bookticker/` 完整 forward collector(audit/gap/worm/manifest/forward_check/heartbeat/utc_drift)+ `config/research/bbo_cd_collector.json`;采集=forward-only,历史 backfill 不可得。
- Existing usage: H-BBO-CD-BTCUSDT-H6 preregistration v2 存在;LOCK 未建;research start BLOCKED。
- **Contract 判定:数据=DATA_UNAVAILABLE;方向=前向采集(需数据授权 + 采集运行周期)。**

## B/C. Information & Acquisition Contract(Phase B/C)

15 字段 source contract 与 5 层采集管线责任(Acquisition→Normalization→Validation→Persistence→Provenance)已固化于 `RESEARCH-REENTRY-CONTRACT.md` §3/§3.1(本轮最小补充)。无第二套状态词表。

## D. Data Acquisition Decision(Phase D)

```text
DEC-RESEARCH-DATA-ACQ-2026-09-24 = UNSIGNED
→ IS-OI 新数据采集:NOT RUN(BLOCKED_BY_HUMAN_GATE)
→ IS-BBO 前向采集启动:NOT RUN(BLOCKED_BY_HUMAN_GATE)
依据指令 §8:re-entry gate ≠ acquisition 授权。STOP 局部化于本 Phase,其余 Phase 继续执行。
```

## E. Data Quality(Phase E)

NOT RUN —— 无授权采集、无新数据。既有 oi 数据质量证据沿用 H-OI-8H validation.json。

## F. Mechanism Exploration(Phase F)

Mechanism inventory(不新增机制,复用 Universe v1):
- OI:`M-CROWD`(拥挤侧由 funding 符号识别)、`M-DELEVER`(级联清算)。新构造空间:price/OI divergence × funding-side identification —— 与已关闭的"纯 ΔOI 方向跟随"构造可区分。
- BBO:`M-LIQIMB/M-PDISC/M-IMPACT` —— 维持 DATA_UNAVAILABLE,机制未被检验(H-BBO-CD 线)。
- Closed-revival 检查:见 prereg draft §4 —— 构造/条件/方向先验/范围均与 H-OI-8H 不同;`check_closed_revival` 形式校验于 attempt enumeration 时执行。

## G/H. Hypothesis Discovery + Admission(Phase G/H)

**H-OI-CASCADE-8H**(唯一新 hypothesis):
`IF ΔOI_8h>0 且 sign(funding_8h)≠sign(price_ret_8h) THEN 未来 24h 收益方向 = -sign(funding_8h) BECAUSE 拥挤侧逆向建仓 → 强平级联(M-CROWD/M-DELEVER)`

15 项 Admission 检查:**PASS**(逐项见 preregistration draft;要点:零连续阈值 DoF、方向先验固定、entry-known 全字段、最低样本/复制/证伪条件齐备、mechanism-first 文件先于任何新数据存在)。
BBO 侧:**不新建 hypothesis**(H-BBO-CD prereg v2 已存在,复用;状态 NOT_YET_VALIDATED)。
结果:ADMITTED = 1(H-OI-CASCADE-8H, execution BLOCKED);NOT_ADMITTED = 0。

## I/J. Preregistration + LOCK(Phase I/J)

- `docs/research/rcs-01/2026-09-24-h-oi-cascade-8h-preregistration-draft.md` = PREREGISTRATION_DRAFT(READY_FOR_FINALIZATION_AFTER_DATA;dataset fingerprint PENDING,于 LOCK 钉死)。
- **LOCK = BLOCKED_BY_DATA + BLOCKED_BY_HUMAN_GATE**(§14 允许状态:preregistration=READY, LOCK=BLOCKED_BY_DATA;不得伪造 LOCK 后 Run)。

## K/L. Research Unit + Research Run(Phase K/L)

- ResearchRunStore seam 复验:仍然 `IMPLEMENTED_BUT_NOT_CONNECTED` —— `data/research_runs` 不存在;runner 均为 ad-hoc。连接工作(最小 Runner→Store)**DEFER**:当前无任何 LOCKed unit 可流经该 seam,先连接即属 speculative 架构(§15/§18 禁止 2/4)。Gap 已记录于 architecture audit。
- Research Run:NOT RUN(前置条件不满足:无 LOCK、无数据)。

## Result / Evidence / Qualification / Candidate

全部 NOT REACHED(依赖 Run)。不制造 placeholder。

## Tests(Phase 20)

```text
command: rtk pytest tests/test_m2_research_unit.py tests/test_m2_research_result.py
         tests/test_m2_research_result_store.py tests/test_m2_research_evidence.py
         tests/test_m2_research_evidence_qualification.py
         tests/test_rg05_attempt_governance.py tests/test_holm.py -q
collected/passed/failed/skipped/errors = 73 passed, 0 failed, 0 skipped, 0 errors(≈8.8s)
```
本轮零代码修改;以上为 seam/链声明的事实验证,非修改后回归。

## CLAIM → EVIDENCE Matrix

| Claim | Evidence | Status |
|---|---|---|
| Information contract exists | RESEARCH-REENTRY-CONTRACT §3/§3.1 | FACT |
| OI/BBO schema valid | 既有 collector/oi 单元 artifact;新源未采集 | FACT(基建)/ NOT RUN(数据) |
| Acquisition authorized | DEC-RESEARCH-DATA-ACQ unsigned | **BLOCKED** |
| Data acquired | 无新数据 | NOT RUN |
| Mechanism registered | Universe v1 §4(既有) | FACT |
| Hypothesis admitted | rcs01 chain record §G/H + prereg draft | FACT |
| Preregistration locked | 无 LOCK(数据缺失) | BLOCKED |
| Research Unit connected | data/research_runs 不存在 | NOT CONNECTED(FACT) |
| Research Run executed | 无 | NOT RUN |
| Result produced | 无 | NOT RUN |
| Frozen Zone unchanged | git status(49 mod/209 untr 全为既有+本轮文档) | FACT |
| Production unchanged | 零源码修改 | FACT |

## STOP / Human Gate

```text
GATE_ID   = DEC-RESEARCH-DATA-ACQ-2026-09-24(沿用已提案包,architecture audit §11)
Purpose   = 授权 IS-OI 多symbol长历史采集(及 IS-BBO 前向采集启动)
Scope     = 公开行情/持仓数据;不含真实下单;REAL_MEASUREMENT_AUTHORIZED 不变
Authorized = 采集、存储、质量校验、指纹登记
Not Authorized = 交易、测量授权变更、未登记数据入研究
Evidence Required = 采集数据 + manifest 指纹 + validation 记录
Decision Required = 签署 / 拒绝 / 修改
```

## Final Decision

```text
RCS-01 STATUS = PARTIALLY_COMPLETED
  COMPLETED : Information audit(A)、Contract(B/C)、Mechanism inventory(F)、
              Hypothesis discovery+admission(G/H)、Preregistration draft(I)
  BLOCKED   : Acquisition(D/E)、LOCK(J)→ BLOCKED_BY_HUMAN_GATE/BY_DATA
  DEFERRED  : ResearchRunStore seam 连接(K,无 LOCKed unit 前属 speculative)
  NOT RUN   : Research Run(L)、Result/Evidence
```

## Governance Status

```text
RESEARCH_INFORMATION_REENTRY = APPROVED(FACT)
REAL_MEASUREMENT_AUTHORIZED  = FALSE(FACT)
REAL_TRADING_ELIGIBLE        = FALSE(FACT)
CERTIFIED_CANDIDATE          = NONE(FACT)
PRODUCTION_STRATEGY_AUTHORITY= UNCHANGED(FACT,零源码修改)
```

## Next Legal Action

```text
CURRENT STATE: H-OI-CASCADE-8H admitted, prereg draft ready, LOCK blocked
    ↓ BLOCKED_BY_HUMAN_GATE
NEXT LEGAL ACTION: Human 签署/拒绝/修改 DEC-RESEARCH-DATA-ACQ-2026-09-24
REQUIRED HUMAN GATE: 见上;Gate 后合法链 = 采集 → 指纹 → LOCK → Run
```
