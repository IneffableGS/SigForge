# EconomicBinding（G3：不修复，只验证）

- 零 fills → binding 不可产出（honest）。测试证明：build_canonical_economic_binding(None…) → None；verify → ok=False（T11）。
- 17bps 仍是 record 侧 cost basis（CONSERVATIVE_MODEL），从未进入 execution 面；AlphaEvidence.net_edge_bps 从未被当作 ExecutionTruth.net_bps（§24 守住）。
- EconomicSample / lifecycle：零修改。
