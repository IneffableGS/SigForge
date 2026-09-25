# RCS-02 — Data Acquisition & Evidence Formation — Chain Record (STOPPED AT GATE)

- Date (UTC): 2026-09-24
- HEAD: `e458222b53bb6f26913bd720153457ba437afb7e`(master, ahead 3;worktree 259 = 49 mod / 210 untracked,全部既有,本轮零代码修改)
- Gate verification: `DEC-RESEARCH-DATA-ACQ-2026-09-24` = **UNSIGNED**
  (取证:全 docs/  grep 仅命中 3 份 proposal/审计文档;无 decision record、无 APPROVED artifact)
- Action per directive §0.5: **真实 acquisition = STOP**;以下审计在 STOP 前完成。

## 1. Acquisition Readiness Audit

### Track A — IS-OI(为 H-OI-CASCADE-8H)
| 项 | 状态 |
|---|---|
| 已有数据 | BTC/USDT 180d/4h(`data/oi_research_unit/`,Gate.io,fingerprint `fff034c7…`)——不满足 ≥3sym×≥24mo |
| 采集脚本 | `scripts/oi_unit_collect.py / prepare.py / discovery.py` 可复用(REST 分页、指纹、fail-closed) |
| provider | 已登记:Gate.io contract_stats;Binance openInterestHist 仅 ≈30d backfill |
| 缺口 | OI 历史深度/广度(见 Gap Analysis) |
| readiness | **READY_TO_EXECUTE_ONCE_GATE_SIGNED**(零新代码即可启动既有管线,目标路径 `data/is_oi/`) |

### Track B — IS-BBO(为 H-BBO-CD)
| 项 | 状态 |
|---|---|
| collector | `layer1_data/sources/bookticker/` 基建完整(audit/gap/worm/manifest/forward_check/heartbeat/utc_drift)+ `config/research/bbo_cd_collector.json` |
| 运行状态 | **NOT_RUNNING**(无 BBO 前向数据产物;`data/cryptohftdata_bbo_v1` 仅 2026-08-30 空 e2e 日志) |
| coverage | 0 个月 / 0 events vs 要求 ≥6mo / ≥10k events → **INSUFFICIENT_COVERAGE** |
| readiness | READY_TO_START_ONCE_GATE_SIGNED(forward-only,历史 backfill 不可得) |

## 2. Provider / Schema Audit

| Source | provider | raw schema | timestamp semantics | when_available | 历史深度可行性 |
|---|---|---|---|---|---|
| IS-OI | Gate.io contract_stats(已验证)/ Binance fapi openInterestHist(≈30d) | ts,symbol,oi(+notional) | 结算快照 ts,UTC | entry-known | **Binance backfill 不足 24mo**;Gate.io 已验证深度 ≈180d,更长未验证 |
| IS-BBO | bookticker websocket collector | ts,symbol,bid,ask,bid_sz,ask_sz | exchange/receipt ts,UTC | entry-known | forward-only(0→6mo) |

## 3. Pipeline Readiness(五层)

```text
Acquisition   = READY(脚本/collector 复用;append-only 约定已有先例)
Normalization = READY(oi_unit_prepare 模式;1h→8h 聚合规则已在 prereg draft 定义)
Validation    = READY(validation.json + fail-closed 先例;校验项覆盖指令 §3.3 清单)
Persistence   = READY(manifest sha256-per-file + fingerprint 先例:basis/oi)
Provenance    = READY(provider/endpoint/retrieval time/schema version 记录先例)
Fingerprint   = READY(生成条件未满足——数据不存在,不伪造)
```

## 4. Evidence Contract Audit

RCS-02 要求的 artifact 链(manifest / validation / provenance / fingerprint / leakage-audit.json / research-readiness decision)全部有先例模板;**零实例生成**(依赖被 STOP 的采集)。preregistration integrity:RCS-01 draft 未被触碰(数据不存在 → 无可修改动机,亦禁止)。

## 5. Gap Analysis

1. **GATE MISSING(主阻塞)**:无签署决策记录 → 一切采集 STOP。
2. **OI 历史深度不可行性(即使签署后)**:Binance 公开 OI 历史仅 ≈30d;≥24mo×3sym 的合法路径只有 (a) forward accumulation ≥24mo(LOCK 最早 ≈2028-09)、(b) 授权替代历史 provider(需重新 §3 登记 provenance/schema)、(c) Human 修订最低样本范围。此为**必须在 Gate 决策中一并选择**的子决策,不得由 agent 代选。
3. **BBO 时间成本**:forward-only → 即使立即启动,最早 research-ready ≈ 2027-03(6mo)。
4. **H-OI-CASCADE-8H 数据缺口 = 仅 IS-OI**(IS-FUNDING/IS-OHLCV 3sym 6y 已在库)。
5. M2 ResearchRunStore seam:维持 DEFERRED(无 LOCKed unit)。

## 6. Research-Readiness Decision(逐源,不得笼统)

| Source | Schema | Coverage | Quality | Lookahead | Provenance | Fingerprint | Research Ready |
|---|---|---|---|---|---|---|---|
| IS-OI | VALID(provider/schema 已登记) | INSUFFICIENT(1sym/180d vs 3sym/24mo) | PASS(historic slice) | SAFE(entry-known) | PASS | EXISTS(historic slice only;cascade dataset PENDING) | **BLOCKED** |
| IS-BBO | VALID(infra) | 0 / 6mo | N/A | SAFE(by design) | collector identity 已知 | PENDING | **INSUFFICIENT_COVERAGE** |

## 7. Negative Facts

```text
Research Run = NOT RUN        ResearchResult = NOT PRODUCED
Evidence qualification = NOT RUN   Candidate = NONE   Certification = NOT RUN
Production = UNCHANGED        Trading = UNCHANGED   采集/collector = NOT STARTED
Preregistration(H-OI-CASCADE-8H)= UNCHANGED(数据不存在,无修改)
```

## 8. STOP Record

```text
BLOCKER : DEC-RESEARCH-DATA-ACQ-2026-09-24 未签署
EVIDENCE: 本文件 §0 取证(grep 全 docs/ 无 decision artifact)
IMPACT  : Track A/B 采集、fingerprint、LOCK-ready 全部无法推进
NEXT LEGAL ACTION: Human 签署/拒绝/修改 Gate(需一并选择 Gap-2 的历史来源路径)
```
