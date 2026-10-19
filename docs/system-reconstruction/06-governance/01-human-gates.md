# Governance Reality

| Gate | Topic | Decision | Status | Implementation authorized | Impact |
|---|---|---|---|---|---|
| D-1 | IC point 语义（factor=per panel ts，signal=per daily bucket） | APPROVED | CLOSED | N/A（wording） | 消除 200 阈值双读 |
| HG-D-1 | StrategyDecision.confidence 归属+fallback | Q1=B（Strategy Decision semantic）/Q2=F1（禁 fallback，缺失 fail-closed）/Q3=YES（producer 未裁决） | APPROVED/CLOSED | NOT AUTHORIZED（H1-3 follow-up open） | 卡死 canonical Decision 生产 |
| HG-C1-0 | measurement contract vs 17bps 假设身份分离 | C | APPROVED/CLOSED | N/A | 为 HG-C1-1 铺垫 |
| HG-C1-1 | cost 假设 carrier/owner | independent Research-owned artifact / Owner Research；value 17bps source CONSERVATIVE_MODEL 不变 | APPROVED/CLOSED | NOT AUTHORIZED（仅方向，无 schema） | Plane B cost 仍无 canonical 载体实现 |
| STOP-7 | 经济语义边界 | Plane A!=Plane B；expected_*=Historical Research Statistic（Research）；CI=returns-cost；authority=EXECUTION/ACCOUNTING/DERIVED | APPROVED SEMANTIC CLOSED | NOT AUTHORIZED（§17/§20） | 语义闭合，实现零行 |
| DEC-CERTAUTH Sec10 + HG-P0-5 | EvidencePackage canonical binding | BindingVerification PASS 为 precondition（非第七 criterion）；Identity->Lineage->Compatibility；无新 namespace | APPROVED | HEAD 9d9eea3 已 enforce binding（P0-6 Commit1） | Certification entry 收紧 |
| Production authorization（D7） | Human ProductionExecutionAuthorization | 已实现 producer/store/verifier/attempt ledger | CLOSED/实现存在 | AUTHORIZED 且已实现 | C06 可消费 |
| HG-L2-13 | no-replay attestation | 见 artifact | CLOSED | - | L2 方向 |
| MOM-1 | IC falsifiability | design decision | CLOSED（设计） | - | claim plane |
| HG-C1-2 | cost carrier 实现（推测下一 Gate） | - | OPEN（未见 artifact） | NOT AUTHORIZED | 关键缺口 |

治理复杂度评估：保护正确性的（binding precondition、三重 certification、D7、fail-closed 30+ 码）为必要；阻碍速度的是语义超前实现 2-3 身位 + Gate 颗粒过细（confidence/cost/CI 分三次裁决）+ materialization 只写 docs 不授权实现，导致“全 CLOSED、零可跑”。
