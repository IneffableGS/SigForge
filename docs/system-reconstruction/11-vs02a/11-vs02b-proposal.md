# VS-02B Proposal — REAL RESEARCH FOUNDATION IMPLEMENTATION

## Goal

用真实 Binance historical data 跑出第一条进入 Certification 的 foundation（允许诚实 NOT_CERTIFIED），零 synthetic。

## Entry

VS-02A 报告已审；CCXT 历史可达；evaluation.db 机制可用；CLOSED 语义不变。

## Implementation（最多必要项）

1. MISSING ADAPTER：Run→Evidence 生产编排（调用 compute_measured_edge + validate_alpha_evidence + 持久化 AlphaEvidence/EvidenceIdentity；只复用现有函数）。
2. MISSING PRODUCER：criterion artifacts 四冻结文件的真实产出进程（oos/robustness/replication/multiplicity，重跑可验证）。
3. MISSING BINDING：economic binding 的 ledger 输入在零 fills 下的诚实路径（确认：无 fills 时 binding 不可产出 → Certification 对需 binding 项 fail-closed；不伪造行）。
4. MISSING PERSISTENCE：ResearchRun→Evidence→Qualification→Candidate→Package 的 run-root 落盘编排（复用各 store）。

## Forbidden

新架构/identity/gate/namespace；改阈值（22/n50/net>0/17bps）；碰 C06/C07/C08/D7/OMS；legacy 输出冒充 artifacts；synthetic fills；真实订单。

## Exit（最小闭环）

REAL DATA → ResearchRun → Evidence → Qualification → Candidate → EvidencePackage → CertificationDecision（CERTIFIED 或诚实 NOT_CERTIFIED）→ Authority（CERTIFIED 时才 grant）。

## Tests

real-data path（小窗口真实 klines）/ identity（重跑同 fingerprint）/ provenance（全链回溯）/ negative（坏数据 fail-closed + 诚实 NOT_CERTIFIED）/ no synthetic shortcut（fixture 隔离断言）/ legacy isolation / persistence / consumer compatibility（VS-01A from_evidence 直消费）。

## Human Gate

```text
NO NEW HUMAN GATE REQUIRED
```

现有 CLOSED decisions（D-1/HG-D-1/HG-C1-1/STOP-7/DEC-CERTAUTH/D7）已覆盖所需语义；Authority grant 的人类 granted_by 沿用 D7 既有机制。
