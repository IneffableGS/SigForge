# SigForge — Research Unit Architecture Audit & Re-Entry Assessment

- Date (UTC): 2026-09-24
- HEAD: `e458222b53bb6f26913bd720153457ba437afb7e` (master, ahead 3, tree untouched except this doc)
- Type: Research-plane architecture audit. No governance semantic change, no code change, no commit.

## 1. Executive Summary

SigForge 的 Research Unit 治理语义(RUAC)在**文档层完整、契约层实现、测试层覆盖**,
但**从未在真实研究单元上端到端执行过**。真实执行过的最完整链条是 RG-05 v2
(preregistration → Human Gate → LOCK → ad-hoc execution → attempt ledger → Holm → results),
它在 Research Run / Research Result / Research Evidence / Qualification / Candidate
五层之前**断开**——这五层的 M2 实现(`research_run_store` / `research_result_store` /
`research_evidence_*` / `qualification_result_producer` / `candidate_*`)只被测试
(K-QR/K9-QR, test_m2_*)驱动过,落盘目录 `data/research_runs` 等不存在。
Multiplicity 存在**三套并行实现**。Research re-entry 的约束不在假设设计而在
数据获取授权:OI 线已单-symbol 关闭、BBO 无本地历史、Forecast 无新信息源。

## 2. Current Research Unit Definition(以实际代码为准)

一个可执行 Research Unit 当前实际由以下部分组成(均已在 RG-05 v2 上全部真实出现):

| 组成 | 实际载体 | 状态 |
|---|---|---|
| unit_ref / research_unit_id | `RG-05-SEQDIR-SOL-BTC-ETH`(LOCK 内) | IMPLEMENTED |
| hypothesis family + cells | `docs/research/rg-05/preregistration_v2.json`(FROZEN + fingerprint) | IMPLEMENTED |
| dataset refs + fingerprint | runner 内 dataset_audit + sha256 manifests(`data/*/dataset_fingerprint.json` / manifest) | IMPLEMENTED |
| admission binding | `research_unit_resolver.resolve_research_unit` + `_verify_admission_binding` | IMPLEMENTED(test 覆盖;rg05_v2 未走此路径) |
| code_version | git HEAD 记录于各 results/audits | PARTIAL(非 canonical 绑定) |
| parameter_lock | preregistration fingerprint(`81f0f9dd…`) | IMPLEMENTED |
| LOCK | `docs/research/rg-05/research_unit_lock.json`(identity_sha256 + lock_sha256 + prereg fp 绑定;canonical serialization) | IMPLEMENTED(唯一一次真实使用) |
| execution_identity / random_seed | rg05_v2 runner(确定性,无 RNG 依赖) | PARTIAL |
| sampling_policy | prereg 内冻结(non-overlap every H-th bar) | IMPLEMENTED |
| cost_model | 14bps RT + realized funding(prereg 冻结) | IMPLEMENTED |
| lookahead_policy | 逐单元人工审计(basis/oi/rg05v2 语义审计) | DOCUMENTED_ONLY(无自动化检查器) |
| multiple_testing_policy | `multiplicity_governance.holm_step_down` / runner 内联 Holm | IMPLEMENTED(COMPETING ×3) |
| attempt ledger | `data/rg05_v2_research/attempt_ledger.json`(18 attempts, SHA256 identity) | IMPLEMENTED(真实) |
| result / evidence / decision | M2 stores | IMPLEMENTED but NOT_CONNECTED |

## 3. Actual Execution Chain(DOCUMENTED vs EXECUTED)

```text
                      DOCUMENTED PATH (RUAC/M2)                ACTUAL EXECUTED PATH (RG-05 v2)
Dataset               dataset fingerprint + store binding  =   fingerprint 验证于 runner ✓
Unit Identity         resolve_research_unit(admission)     !=  LOCK 文件直接承载 identity ✓
Hypothesis            hypothesis_identity contract          =  prereg JSON(frozen) ✓
Preregistration       prereg + fingerprint                  =  ✓(byte-exact 重算)
Human Gate            decision record                       =  ✓(DEC-RESEARCH-ALPHA-2026-09-17)
LOCK                  lock artifact                         =  ✓(canonical,含 supersedes)
Execution             ResearchRunStore → data/research_runs ✗  ad-hoc runner(rg05_v2_research.py)✓
Raw Result            ResearchResultStore                   ✗  results JSON ✓
Multiplicity          multiplicity_governance               ≈  runner 内联 Holm(unit-wise)✓
Validation/Falsif.    无共享模块                             =  CI gate 内联于 runner ✓
Research Result       research_result_store                 ✗  未创建
Research Evidence     research_evidence_store/builder       ✗  未创建
Qualification         qualification_result_producer         ✗  未执行(无 cell qualified)
Candidate             candidate_formation/registry          ✗  未到达(正确停止)
```

结论:**链条在 Research Run 一层断开**;断开点是实现与执行路径的分叉,而非能力缺失。

### 其他真实执行过的链(更短)

- H-OI-8H:collect → prepare(fingerprint 锁)→ prereg lock JSON → discovery → gate FAIL → CLOSED。
- H-XSEC-4H:discovery → multiplicity review → replication(独立重建, delta=0)→ robustness → NOT CERTIFIED。
- basis-v1(H1/H2/H3):dataset fingerprint → 固定 cell 执行 → CLOSED。
- Experiment 1/1B、RG-06:prereg docs + ad-hoc 脚本 + results JSON。
- RC-01/RC-03:spike 级(无 preregistration/LOCK),仅 closure record。

## 4. Protocol / Unit / Run / Result / Evidence 边界(现实版)

```text
Research Protocol   = docs/governance/*(audit-protocol、RUAC v1、qualification-and-planes)
                      定义规则;纯文档 + 治理检查。
Research Unit       = 一次可证伪研究问题的冻结身份(prereg + fingerprint + LOCK)。
Research Run        = 对冻结 unit 的一次执行绑定(M2: run + sequence_ref;现实: ad-hoc)。
Research Result     = 执行结果的 canonical 描述(M2 contract 实现;零真实实例)。
Research Evidence   = result 的可审计、candidate-free 指纹化封装(M2 实现;零真实实例)。
Qualification       = 按 22bps/n>=50/net>0 + Holm 消费 evidence 的判定(M2 实现;零真实实例)。
Candidate           = qualification 通过后的可治理身份(M2 实现;零真实实例)。
```

## 5. Ownership Map

| 域 | Owner 模块 | 备注 |
|---|---|---|
| Unit/attempt 身份与枚举 | `application/attempt_enumeration.py`, `attempt_ledger.py`, `research_unit_resolver.py`, `contracts/research_unit.py`, `research_attempt.py` | RUAC S5 canonical |
| Multiplicity | `application/multiplicity_governance.py`;`layer7_evolution/research/governance.py`(MultiplicityStatus);各 runner 内联 | **COMPETING ×3** |
| Run/Result/Evidence | `research_run_store.py`, `research_result_store.py`, `research_evidence_store/builder/qualification.py`, `contracts/research_run.py`, `research_result.py`, `research_evidence.py`, `evidence_identity.py` | M2,仅测试驱动 |
| Qualification/Candidate | `qualification_result_producer.py`, `candidate_formation.py`, `candidate_registry.py`, `candidate_lifecycle.py`, `candidate_provenance.py`, `contracts/candidate.py` | 含 ProductionStrategyAuthority fail-closed 绑定 |
| Human Gate | docs 决策记录 + prereg 内 gate_id 字符串 | 无代码 gate(过程性) |
| 反复活掘 | `attempt_enumeration.check_closed_revival` | IMPLEMENTED |

## 6. Capability Matrix

| Layer | 实际实现 | 文件/符号 | 状态 | 正式接入 | Owner |
|---|---|---|---|---|---|
| Unit Identity | RUAC identity payload + sha256 | research_unit_resolver.py; futures_research_identity.py | IMPLEMENTED | LOCK 内生效 | RUAC |
| Dataset Identity | dataset_identity contract + manifests | contracts/dataset_identity.py; rg05_v2_lock.py | IMPLEMENTED | ✓ | Unit |
| Dataset Fingerprint | sha256-per-file manifest + 重算 | rg05_v2_lock.py; oi manifest; basis | IMPLEMENTED | ✓ | Unit |
| Hypothesis | hypothesis_identity contract; prereg JSON | contracts/hypothesis_identity.py; prereg files | PARTIAL(无中心 registry store) | prereg 层 | Unit |
| Preregistration | frozen JSON + version + fingerprint | rg-05/preregistration_v2.json 等 | IMPLEMENTED | ✓ | Unit |
| LOCK | canonical lock artifact | research_unit_lock.json; rg05_v2_lock.py | IMPLEMENTED | ✓(1 次) | Unit |
| Data Audit | per-unit 审计(experiment1b audit.json; rg05v2 dataset_audit; oi validation.json) | 各 runner | PARTIAL(无共享 harness) | ✓ | Unit |
| Lookahead Audit | 人工逐单元审计段落 | basis/oi/rg05v2 报告 | DOCUMENTED_ONLY | 部分 | Unit |
| DoF Control | DeclaredSearchSpace + check_closed_revival | attempt_enumeration.py | IMPLEMENTED | rg05v2 ✓ | Application |
| Multiplicity | holm_step_down / evaluate_multiplicity / reconcile_attempts | multiplicity_governance.py; layer7 governance.py; runner 内联 | IMPLEMENTED(COMPETING ×3) | ✓ | Application |
| Research Execution | ad-hoc runner 脚本 | rg05_v2_research.py; rg06_*; oi_unit_*; basis_carry_alpha.py | IMPLEMENTED(非共享引擎) | ✓ | scripts/research |
| Validation | CI gate(22bps/n50/net>0)内联 | rg05_v2 runner; oi gate | PARTIAL | ✓ | Unit |
| Falsification | 人工 spike/robustness 协议 | RC-01 spike; h-xsec suite | DOCUMENTED_ONLY | 部分 | Human |
| Robustness | 分相协议(discovery→multiplicity→replication→robustness) | docs/research/2026-08-27-h-xsec-* | PARTIAL(仅 h-xsec 全程) | 单元级 | Human |
| Research Run | ResearchRunStore(data/research_runs) | research_run_store.py + tests | IMPLEMENTED, NOT_CONNECTED | ✗ | Application |
| Evidence | ResearchEvidenceStore/Builder/Qualification | research_evidence_*.py + test_m2_* | IMPLEMENTED, NOT_CONNECTED | ✗ | Application |
| Result | ResearchResultStore | research_result_store.py + test_m2_* | IMPLEMENTED, NOT_CONNECTED | ✗ | Application |
| Qualification | qualification_result_producer + verify_research_evidence_for_qualification | 同名文件; K-QR/K9-QR tests | IMPLEMENTED, NOT_CONNECTED | ✗ | Application |
| Candidate | form_candidate + CandidateRegistry + lifecycle | candidate_*.py + tests | IMPLEMENTED, NOT_CONNECTED | ✗ | Application |
| Human Gate | 决策记录 + gate_id | DEC-RESEARCH-ALPHA-2026-09-17 等 | DOCUMENTED_ONLY(过程有效) | ✓ | Human |

## 7. Missing / Partial / Tool-only / Findings

1. **M2 链零真实实例**:`data/research_runs|research_result*|research_evidence*` 目录不存在;Run→Result→Evidence→Qualification→Candidate 仅测试驱动。
2. **Multiplicity 三套并行实现**(application / layer7_evolution / runner 内联),语义一致(Holm)但无单一 owner。
3. **RG-06 results JSON 含 `certified: true` 标记**(如 RG06-041 mean 21.2bps, ci_low -21.5, p=0.0),与 qualification 契约(22bps/n50/net>0/Holm)不一致 —— 该 artifact 的 certified 字段不可作为任何资格依据;RG-06 实际 0 cell qualified(且 rg05v2 报告已确认 D1 CLOSED)。此为 artifact 标注缺陷,建议未来由 Human 决定是否更正。
4. Lookahead audit 与 falsification 协议无自动化/共享载体,依赖人工文档。
5. Hypothesis Registry 无中心 store(RUAC 语义已文档化,per-unit prereg 文件代偿)。

## 8. Research Re-entry Candidates(mechanism-first,≤3)

### Candidate A — OI / Positioning(持仓拥挤)
- Mechanism: 持仓堆积/去杠杆/拥挤平仓 → 价格压力(`IF ΔOI 伴随价格同向极端 THEN 后续反转/延续可测 BECAUSE 拥挤头寸的清算不对称性`)。
- 数据现状: H-OI-8H 已在 BTC ~180d 4h 单-symbol 上 **HONESTLY REJECTED/CLOSED**(OOS net -58.57bps, n=70)。
- 结论: 同构造重开 = 禁止;新假设需多 symbol + 更长 OI 历史(前向采集或替代数据源)。Acquisition burden: MEDIUM。

### Candidate B — BBO / Order Flow / Microstructure
- Mechanism: depth/quote imbalance → 短视距价格压力;须区分 BBO / Trades / Depth / Aggressor Flow 四种 source。
- 数据现状: 本地 BBO 长历史 ≈ 0(`cryptohftdata_bbo_v1` 仅日志;5000 obs/90s = **INSUFFICIENT FOR RESEARCH**);bookticker collector 基建存在;H-BBO-CD-BTCUSDT-H6 preregistration v2 已起草但 **LOCK NOT CREATED / research start BLOCKED**。
- 结论: PENDING_HUMAN_GATE(前向采集)。Acquisition burden: HIGH(延迟、存储、清洗)。

### Candidate C — Forecast Foundation(TimesFM / ModelOutput)
- 现状: `layer2_forecast`(timesfm_runtime/inference)、`contracts/prediction.py`、`adapters/forecast_to_prediction.py`、`data/models/*.joblib` 存在 = 基础设施 IMPLEMENTED。
- 评估: 信息源**不新**(同一已消耗 OHLCV);discovery dataset 已冻结;Forecast ≠ Alpha;incremental-information 假设必须证明超出 momentum/vol 因子的边际信息,当前无未被污染的数据可检验。
- 结论: **DEFER(仅作为 foundation,不构成可注册 hypothesis)**。

## 9. Candidate Evaluation Matrix

| Candidate | New Information | Mechanism | Data Available | Lookahead Safe | DoF | Power | Replication | Acquisition Cost | Status |
|---|---|---|---|---|---|---|---|---|---|
| A OI/Positioning | HIGH(未消耗维度) | 明确(拥挤/去杠杆) | ✗(已耗尽 180d 单symbol) | 可保证(entry 前 OI) | LOW 可控 | LOW–MED | 可(cross-symbol) | MEDIUM | **PENDING_HUMAN_GATE** |
| B BBO/Flow | HIGH | 明确(失衡/压力) | ✗(≈0 本地历史) | 可保证(entry 前 quote) | LOW 可控 | MED(H 大) | 可(time/symbol) | HIGH | **PENDING_HUMAN_GATE** |
| C Forecast | NONE(同源) | 待证 incremental | 部分(已污染) | 部分 | HIGH(risk) | UNKNOWN | 弱 | LOW | **DEFER** |

## 10. Selected Path

无 candidate 满足 "existing local data sufficient"。Selected path = **生成数据获取 Human Gate 包**(A 与 B 合并为一个采集决策包),C 关闭于 foundation 层。

## 11. Human Gate Package(RESEARCH DATA ACQUISITION,合并 A/B)

```text
GATE ID (proposed): DEC-RESEARCH-DATA-ACQ-2026-09-24
12.1 Source:   A: OI(symbols BTC/ETH/SOL, 4h 或 8h, ≥24 个月, forward 或授权历史源)
               B: BBO best bid/ask + size(BTCUSDT 起步, 1s 聚合, ≥6 个月)
12.2 Mechanism (falsifiable):
   A: IF 8h ΔOI>0 且价格创 N 日新高 THEN 后续 h24 反转概率显著高于基线
      BECAUSE 拥挤多头清算不对称(方向预注册后才可执行,不得双向试)
   B: IF entry 时深度失衡 |log(bid_sz/ask_sz)|>θ THEN 短视距(h∈{1..12} bar)
      价格压力方向可预测 BECAUSE 做市商库存回补
12.3 Required fields: A: timestamp,symbol,oi,oi_notional,price,funding
                      B: timestamp,symbol,bid,ask,bid_size,ask_size,(可选 trade_side/size)
12.4 Sampling: A: 8h 决策行(与 OI 结算对齐); B: 1s→1m 聚合, event-driven entry
12.5 Minimum sample: A: ≥3 symbols × ≥12 个月 × ≥500 独立事件;
                     B: ≥6 个月 × ≥10000 独立失衡事件(跨 regime)
12.6 Lookahead: entry-known= (t 时点 quote/OI/funding);future-only=(t→t+h return, 持仓期 funding)
12.7 Cost: 14bps RT 基线 + sensitivity 10/12;B 加 spread 半宽与延迟预算
12.8 Falsification: 主 OOS gate(净边际≤0 或 ci_low<22 或 n<50)→ 关闭,不得条件化拯救
12.9 Replication: symbol 间 + 时间前向 + (B) 独立重建管线
12.10 Stop: 采集覆盖率<预注册最低样本 → INCONCLUSIVE 而非放宽;
            REAL_MEASUREMENT_AUTHORIZED 保持 False(采集为公开历史/行情数据,不涉交易)
```

## 12. STOP Conditions(本审计触达情况)

未触发 STOP-1..8、STOP-10..12。STOP-9 未触发:候选来自 information source + mechanism。
RC-01/RC-03 未被重新包装(A 的机制与已关闭的 H-OI-8H 构造不同,且当前不执行任何测试)。

## 13. Next Legal Action

1. Human 决策:签署 / 拒绝 / 修改 `DEC-RESEARCH-DATA-ACQ-2026-09-24`;
2. (可选,独立)Human 决定是否修复 §7.3 的 RG-06 artifact 标注缺陷与 §7.2 的 multiplicity 归一;
3. 在 Gate 签署前,Research 保持 CLOSED;不采集、不启动 collector、不执行任何研究测试。
