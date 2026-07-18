# Data Provenance Rules

> **日期:** 2026-07-18  
> **相关:** ADR-0006、DataGate、Language Pack  
> **裁决:** Accepted ADR > 本规则 > Blueprint

## 1. 目的

保证数据降级与缺失可观测，禁止静默污染研究/信号/可交易结论。

## 2. 规则

1. **降级必须标记**：质量不足、源失败、占位/合成数据须在 Snapshot/metadata 或等价通道可见（如 data_gate）。  
2. **禁止静默**：不得在无标记情况下把降级数据当作完整主网真相输出高置信研究或可交易 Intent。  
3. **分析 vs 执行**：分析数据语义遵循 ADR-0006（默认主网）；执行环境数据不得冒充分析结论。  
4. **引用义务（认知侧）**：Agent/研究引用数据时应能追溯源或质量状态；缺失时降权或拒绝高置信。  
5. **回测/重放**：使用的数据切片与降级状态应可记录，禁止不可审计的未来函数（原则级）。  

## 3. 与 Soft Gate

DataGate 等属于 Soft Gate 实例；阻断开仓提升规则见 Policy Charter。血统规则不取代 Hard Risk。

## 4. 差距

- 全路径 metadata 一致性 → Phase 1  
- AI Evidence Contract 强化 → Phase 3 / ADR-0301  
