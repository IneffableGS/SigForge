# 12 — ResearchRun & Measurement

> VERIFIED_AT_HEAD · HEAD `6068a87`

## ResearchRun（§6）

- Contract `research_run.py`（research_run_id 内容寻址；run_kind ∈ {RESEARCH_DECLARATION, HISTORICAL_REMEASUREMENT, PAPER_SIMULATION_RUN}）。
- Builder `hg13_research_run_builder.py`（`build_research_run`；canonical entry 需研究单元层（L2）admission）。
- HypothesisMapping（registry 文件存储；ACTIVE 记录；lock hex64）。
- Sequence（economic samples；空 fills 可 canonical；blocked 即无 n）。
- Admission（`research_eligibility.py`；无独立 producer——canonical entry 的缺口进程，VS-02B 用非 admission entry + 明示 labeling）。
- Function exists ≠ production path：全左半边通病（唯一生产调用链是 VS-02B 的 run 脚本）。

## Measurement（§7；三平面隔离核心）

- OOS points（ts/raw_prob/label/forward_return/regime）→ `_edge_stats`（mean-cost，CI=edge±1.96se）→ `compute_measured_edge`（long/short）。
- factor（cross-sectional IC，每 panel ts 1 点，D-1）vs directional（signal 路径）。
- cost 17.0 = `PRODUCTION_CONSERVATIVE_TCA_BPS`（CONSERVATIVE_MODEL，非 truth）。
- Research measurement ≠ ExecutionTruth ≠ EconomicSample。
- 同名 confidence 禁跨层绑定（HG-D-1）；VS-01A confidence 只消费 edge 统计。
