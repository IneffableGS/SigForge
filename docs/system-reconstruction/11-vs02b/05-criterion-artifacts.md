# Criterion Artifacts（G2，工程归属已解决）

Producer：`research_foundation_run.build_criterion_artifacts`（application 层，
唯一 owner；无新治理机制）。

| Criterion | Method | 输入 | 诚实声明 |
|---|---|---|---|
| oos | oos-window-edge-v1 | 全窗 _edge_stats + 3  chronological cycles | 非治理 35d 窗口 |
| robustness | regime-sliced-edge-v1 | vol 中位切分 + _edge_stats | regime 为描述性切分 |
| replication | cycle-agreement-v1 | 3 cycles edge 符号一致性 | 同上 |
| multiplicity | holm-single-test-vacuous-v1 | m=1，factor 1.0 | 多假设时必须扩展 |

统计推断全部复用 `_edge_stats`（未动）；新增仅为测量组装。
全文件 sha 被 qualification_result_producer 校验消费；篡改→FAIL（N5 已测）。
