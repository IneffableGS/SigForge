# Implementation Plan — Trading Cockpit, Governance & Quantitative Models Enhancements

> **Date (UTC)**: 2026-10-19  
> **Scope**: User Request Items 1 ~ 8  
> **Applicable Layers**: Layer 0 (Precision), Layer 4 (Council), Layer 5 (OMS), Layer 7 (Models/Compute), UI Presentation  

---

## 1. 需求拆解与目标 (Requirements Breakdown)

1. **Req 1: Universe Scanner 换页支持输入**  
   - 将「第 X / Y 页」中的 X 改造为可编辑数字输入框，支持输入合法页码并按回车（Enter）或失焦（Blur）跳转，并在越界时自适应限制在 `1 ~ totalPages`。
2. **Req 2: 波动率百分位数与杠杆机制通顺解释**  
   - 通顺阐明 `volatilityPercentile` 概念（滚动历史窗口中已实现波动率与 ATR 的统计分布分位数）；
   - 解释反比例动态降杠杆的数学逻辑与防穿仓本质；
   - 论证是否可支持 50x/100x（币安官方上限支持，但在自主策略中受风控哨兵评级严格保护）。
3. **Req 3: Formulate TradeIntent 的 Toast 展示时长调整**  
   - 将现有 700ms 调整为 1500ms，为交易员留出充足的视觉确认时间后再平滑跳转至 OMS。
4. **Req 4: 修复 HOLD 共识状态与 OMS 挂载意图方向不一致的 Bug**  
   - 彻底修复 `CognitionPipelineModal` 与 `DecisionCouncil` 中在共识为 `HOLD` / `NEUTRAL` 时仍随意指派 BUY/SELL 的违背共识行为。
   - 共识为 `HOLD` 时明确提示观望防守，禁止模型私自生成假突破方向单。
5. **Req 5: 告警频率个位数删除 Bug 修复**  
   - 消除 `parseInt(e.target.value) || 1` 导致的退格立即回退为 1 的阻断现象；
   - 引入本地字符串状态允许完整清空和自由输入，保证失焦或提交时为大于 0 的正整数。
6. **Req 6: Models & Compute Engine 作用剖析与引进 TimesFM / Jev**  
   - 阐述模型注册中心（Lineage、Benchmark、Inference Worker）与 AI 研究助手的作用；
   - 正式在模型库与基准测试套件中引进 Google **TimesFM**（时序基础模型）与 **Jev**（宏观流动性结构模型）。
7. **Req 7: 顶部菜单栏指标净化与 Open Positions 展示重塑**  
   - 清晰解释 “Unrealized PnL:” 的数学定义；
   - 删除令人困惑的工程术语 “Tier 6 (14 Pairs)”；
   - 将 “Open Positions” 优化为富有交互性、直达 OMS 仓位详情的胶囊控件。
8. **Req 8: K 线图增加可调 MACD 与可调 RSI**  
   - 在 `CandleChart.tsx` 下方新增专业的可调 MACD 指标（Fast, Slow, Signal 参数自选，动态渲染 MACD 线、Signal 线与红绿量能柱）；
   - 将现有的 RSI 改造为可调周期（Period）与可调超买超卖阈值。

---

## 2. 变更实施计划 (Execution Sequence)

1. **Phase 1: 扫描器与告警中心交互优化** (`UniverseScannerView.tsx`, `SettingsChannelCenter.tsx`)
2. **Phase 2: 意图形成与 HOLD 状态对齐修复** (`CognitionPipelineModal.tsx`, `DecisionCouncil.tsx`)
3. **Phase 3: 顶部菜单栏净化与持仓呈现优化** (`Header.tsx`)
4. **Phase 4: K 线指标增强（可调 MACD + 可调 RSI）** (`CandleChart.tsx`)
5. **Phase 5: TimesFM 与 Jev 模型注册与基准扩展** (`ModelRegistryService.ts`, `AIModelRegistryView.tsx`)
6. **Phase 6: 验证与文档沉淀** (`compile_applet`, `lint_applet`, `implementation log`)
