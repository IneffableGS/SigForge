# H-XSEC-4H-k24-h24 Certification — Negative Conclusion

- 日期：2026-08-27（Asia/Shanghai）
- 性质：Phase 4 最终认证决策。诚实终止该候选，不「修到通过」。
- 决策：**NOT CERTIFIED**；`CERTIFIED_CANDIDATE = NO`；
  `REAL_TRADING_ELIGIBLE = FALSE`。

## 1. Hypothesis / Dataset / Fingerprint

- Hypothesis：H-XSEC-4H（19-symbol 面板横截面相对强弱，long top-3 / short bottom-3，
  k=24，h=24，等权，4h）。
- Dataset：`data/r3_window`（2023-06-01..2024-03-29，公共网格 1458 bars；
  UNI 缺 2024-01、XRP 缺 2023-10，公共网格规则不变）。
- dataset fingerprint：`1a2d41e47d4a3a3233aa0b282093cd5d89f3ebf3605219c1d29e3d811cfb1822`
- L1 snapshot / probe：`2228d324…` / `cda1e9110c9eba80b5e23e2f`

## 2. Original result（Round-1 discovery）

- OOS n=132；net = +223.8 bps；CI [23.4, 374.0]；SNR 0.17；win 50.8%；
  IS net = −3.4 bps；long_net +638.7 / short_net −191.2。
- 9 cells 全部报告：8 FAIL，k24-h24 机械 eligible（CERTIFICATION_ELIGIBLE）。

## 3. Multiplicity

- 9 cells 全部预注册（先于 OOS）；无额外尝试、无 repeated OOS、无隐藏失败；
  tests_conducted=9、correction_required=true。
- 结论：multiplicity 记账**正确**；family-level 统计证据**未建立**；k24-h24 只能
  支持 replication，不能支持 Candidate。

## 4. Replication

- **PASS**：独立构造（pandas rank / 独立网格 / 独立 funding 对齐 / 独立 gross
  交叉校验）与第一次结果逐字段 delta=0.0；指纹一致。
- 证明该历史切片结果是可复现事实，但**不**证明经济稳定性。

## 5. Robustness

- **OVERALL FAIL**：
  - A long/short：**FAIL** —— short 腿 net −191.2、CI [−342.2, −33.6]（显著为负）；
  - H economic interpretation：**FAIL** —— 预注册 long/short 相对强弱假设不成立，
    观测 edge 是 k=24 long-only momentum；
  - C concentration：WEAK（剔除 NEAR 后 CI low −22.2）；
  - D time：WEAK（top-25% 再平衡贡献 73.5% 正 net；OOS 仅 2023-12/2024-02/2024-03）；
  - E cost：WEAK（1.5×/2× stress CI low = 14.4 / 5.3）；
  - F degraded：WEAK（CI low −91.4）；
  - G uncertainty：WEAK（SNR 0.17，CI 宽 350.6，median 39.9 vs mean 223.8）；
  - B BTC exposure：PASS（corr −0.166，beta −0.18，非 beta 驱动）。

## 6. Failure point

- 主失败点：**Phase 3 Robustness = FAIL（CASE C）** —— replication 通过但结果
  高度脆弱：short 腿显著为负（假设的核心腿失败）、degraded 与 cost-stressed CI
  双双跌穿研究 gate、IS/OOS 方向不一致、edge 依赖少数 symbol 与少数时间块。
- 附加失败点：**CASE F** —— 正式 production evidence path
  （`validate_alpha_evidence`）对研究证据 fail-closed（要求
  `measurement_source=="measured"` + 正态 CI + TCA 17.0 + 按样本 window_returns）；
  不改变 evidence semantics 即无法生成 certified AlphaEvidence。

## 7. Exact evidence

- discovery：`docs/audits/2026-08-27-h-xsec-official-evidence/discovery_results.json`
- multiplicity：`multiplicity_review.json`
- replication：`replication_result.json`
- robustness：`robustness_result.json`
- decision：`certification_decision.json`
- 测试：`tests/test_h_xsec_*`（discovery/multiplicity/replication/robustness/
  certification 全部通过）。

## 8. Why it cannot be certified

1. 预注册假设的 short 腿在经济上不成立（显著为负）→ 假设本身未获支持；
2. 结果对成本与数据退化高度敏感（1.5× stress CI low 14.4 < 22；degraded CI low
   −91.4）；
3. IS/OOS 方向不一致（IS −3.4 vs OOS +223.8），点估计由少数 symbol/时间块驱动；
4. 9-cell multiplicity 未校正，family-level 证据未建立；
5. 正式 production certification path 无法消费研究证据（evidence semantics
   不兼容，禁止修改语义来适配）。

## 9. What conclusion CAN be said

> 在当前 hypothesis（H-XSEC-4H long/short 相对强弱）、当前 dataset
> （r3_window 19-symbol 4h 公共网格 1458 bars）、当前窗口（2023-06-01..2024-03-29）、
> 当前成本模型（18.1bps + 真实 funding）、当前验证协议（purged OOS + embargo +
> time-block bootstrap CI）下，k24-h24 未获得足够证据成为 CERTIFIED_CANDIDATE。

## 10. What conclusion CANNOT be said

- 不能说「市场不存在 Alpha」；
- 不能说「横截面相对强弱在所有窗口/构造下都无效」；
- 不能说「研究失败」——研究链完整、真实、可复现；
- 不能将 CERTIFICATION_ELIGIBLE 描述为 CERTIFIED_CANDIDATE。

## 11. 停止范围

本任务终点为 HONESTLY REJECTED。不自动启动 D2/D3、新 factor、参数扫描、
新 Wave/Sprint/backlog；不执行真实交易；不 push。
