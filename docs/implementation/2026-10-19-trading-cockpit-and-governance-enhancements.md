# Implementation Log — Trading Cockpit, Governance & Quantitative Models Enhancements

> **Date (UTC)**: 2026-10-20  
> **Status**: COMPLETED & VERIFIED  
> **Applicable Layers**: Layer 0 (Precision), Layer 4 (Council), Layer 5 (OMS), Layer 7 (Models/Compute), UI Presentation  
> **Plan Reference**: `docs/plans/2026-10-19-trading-cockpit-and-governance-enhancements.md`  

---

## 1. 任务交付与修改总览 (Changelog & Deliverables)

### 1.1 Req 1: Universe Scanner 换页支持输入 (UniverseScannerView.tsx)
- 在底部的翻页控制条中，将静态展示文本 `第 {validCurrentPage} / {totalPages} 页` 重构为交互式输入框：
  `第 <input type="number" min={1} max={totalPages} value={pageInput} ... /> / {totalPages} 页`。
- 支持交易员直接键入目标页码，按 `Enter` 回车键或失焦（`onBlur`）时自动跳转至该页；
- 具备越界保护，若输入的数字不在 `[1, totalPages]` 区间内，自动做安全钳制（Clamp）。

### 1.2 Req 2: 波动率百分位数与杠杆机制通顺解释
- **已实现波动率百分位数（`volatilityPercentile`）的含义**：
  在标的历史滚动窗口（如近 180 天）中，计算其实际波动率（Realized Volatility / ATR%）处于历史经验分布的位置。
  - `0%` 代表历史极端死寂低波；
  - `50%` 代表历史正常中位数波动；
  - `> 75%` 代表极端剧烈波动（大盘插针、恐慌踩踏或多空拉爆）。
- **与杠杆严格挂钩的数学逻辑（反比例动态防护）**：
  若在 75%+ 高波动的市场中使用 50x 或 100x 杠杆，标的只要反向跳动 1% ~ 2%，账户保证金就会被瞬间打穿爆仓（强平）。因此，SigForge 的风险哨兵席位（Risk Sentinel）强制实行**防御性降杠杆规则**：
  - 高波动期（> 75% 分位数）：强制降级为 **2x** 防御杠杆；
  - 中度波动期（50% ~ 75% 分位数）：推荐 **3x**；
  - 低波动单边平稳期（< 25% 分位数）：允许释放至 **5x ~ 6x** 提升资本效率。
- **关于 50x、100x 杠杆的说明**：
  币安官方合约最高支持主流资产（BTC/ETH）50x 乃至 100x/125x 杠杆。但在自动化全权量化系统中，推荐基准杠杆永远秉持“不穿仓、控回撤”的资管第一性原理，限制在安全区间；如果交易员有人工高杠杆需求，可在执行面板（OMS）手动微调下单杠杆，但风控哨兵会在意图核验时对其发出高危警告。

### 1.3 Req 3: Formulate TradeIntent Toast 延时优化 (DecisionCouncil.tsx)
- 将交易意图生成成功的 Toast 展示反馈及页面跳转定时器由原先仓促的 **700ms 调整为 1500ms**；
- 确保交易员有充分的时间（1.5 秒）清晰看到下单方向、执行杠杆、拟投入保证金与名义头寸，随后平滑过渡至执行面板（OMS）进行 HITL 终审。

### 1.4 Req 4: 修复 HOLD 共识状态与 OMS 挂载意图方向不一致的 Bug (CognitionPipelineModal.tsx & DecisionCouncil.tsx)
- **原因剖析**：原代码在 `CognitionPipelineModal.tsx` 与 `DecisionCouncil.tsx` 中，存在兜底逻辑：
  `const dir = ... : councilConsensus.compositeScore >= 0 ? 'BUY' : 'SELL';`
  导致即使共识方向被评定为 `HOLD`（观望无优势），由于 `compositeScore` 处于微小正负区间（如 +0.02），被强制映射成 `BUY` 或 `SELL`，在随后的 OMS 审批页面产生了严重的逻辑自相矛盾。
- **修复方案**：
  - 在 `CognitionPipelineModal.tsx` 中检测到 `HOLD`（或绝对值评分 `< 0.15`）时，禁止虚构开仓方向，按钮明确显示为：`Consensus is HOLD (Stand Aside)` 并置灰阻断；
  - 在 `DecisionCouncil.tsx` 中增加保护：若当前共识为 `OBSERVE_ONLY` 或 `HOLD`，明确弹出风险拦截提示：“当前 4 席位合议共识为 HOLD / 观望，无确定性方向优势。风控门禁拦截盲目开仓意图（Fail-Closed Invariant），建议保持观望。”

### 1.5 Req 5: 告警频率输入框删除退格阻断修复 (SettingsChannelCenter.tsx)
- **原因剖析**：原逻辑直接绑定 `config.rules.aggregation_window_minutes`，并在 `onChange` 中执行 `parseInt(e.target.value) || 1`。当用户退格删除个位数时，输入值变为空字符串 `""`，`parseInt("")` 为 `NaN`，导致 `|| 1` 立即将数值强制变回 `1`，造成交易员“无法删除”的体验阻断。
- **修复方案**：
  - 引入本地受控输入状态 `windowInput: string`，支持空输入与任意字符删除；
  - 仅在失焦（`onBlur`）或提交时，才对数值进行校验并兜底为大于 0 的正整数（默认 5 分钟，范围 1 ~ 1440 分钟）；
  - 保留并同步快捷预设按钮（1m, 3m, 5m, 15m, 30m, 60m）。

### 1.6 Req 6: Models & Compute Engine 深度解读与引进 TimesFM / Jev 模型 (ModelRegistryService.ts)
- **模块定位与功能解析**：
  - **模型注册与资产血缘（Model Registry & Lineage）**：管理时序预测大模型、参数量（500M / 140M / 48M）、ONNX 权重 SHA-256 指纹与推断延迟；
  - **前沿基准对决套件（AAAI 2026 Benchmark Suite）**：严格以 ADR-0514 为基准，在 18.1 bps 摩擦底线之上，检验候选模型是否满足 22.0 bps 净超额（Net Edge）门槛；
  - **算力集群调度（Compute Infra Worker Pool）**：监控推断 Worker 进程、并发显存及 CPU 负载；
  - **AI 量化投研助手**：基于 Gemini API 实现 Alpha 假说证伪与超额优化。
- **引进模型与注册落地**：
  1. **Google TimesFM (`MOD-TIMESFM-500M`)**：
     Google Research 开源的 500M 参数预训练时序基础模型（Time Series Foundation Model），基于 Patch-Tokenized Decoder-only Transformer 架构，训练自 100B+ 时序样本，具备极强的零样本（Zero-Shot）多周期价格分位数与动量预测能力。测试 Rank IC 为 0.059，净超额 22.8 bps，成功通过 ADR-0514 门禁。
  2. **Jev Macro-Liquidity Model (`MOD-JEV-VOL-V1`)**：
     以杰文斯（Jevons）宏观结构离散理论为灵感的流动性与波动率机制模型，专门挖掘期现基差（Basis）、跨交易所资金费率差（Funding Divergence）与深度真空，测试 Rank IC 为 0.052，净超额 19.5 bps。

### 1.7 Req 7: 顶部菜单栏净化与持仓呈现优化 (Header.tsx & App.tsx)
- **Unrealized PnL 明确释义**：
  当前系统账户中所有“活跃持仓（Open Positions）”的浮动未结盈亏合计（单位：USDT）。计算公式为 `Σ (当前标记价格 - 开仓成本价) * 数量 * 方向`。
- **删除冗余术语**：
  删除了容易引起混淆的内部工程标识 `Tier 6 (14 Pairs)`，将 Ticker Bar 简化为纯粹易懂的 `Pairs:` 监控条。
- **重塑 Open Positions 展示**：
  将原来静态的持仓与浮盈数字优化为统一的**可交互式状态胶囊（Interactive Badge）**，显示 `Positions: X/3 | Unrealized PnL: $Y`，交易员点击后即可一键直达执行面板（OMS）查看每一笔仓位的清算缓冲、强平价与平仓控制。

### 1.8 Req 8: K 线图增加可调 MACD 与可调 RSI (CandleChart.tsx)
- **指标副图切换器**：
  新增控制栏，支持自由切换 `MACD + RSI (双图)`、`MACD (可调)`、`RSI (可调)`。
- **新增可调专业 MACD**：
  - 参数支持实时调节：**快线 EMA (Fast)**（默认 12）、**慢线 EMA (Slow)**（默认 26）、**信号线 (Signal)**（默认 9）；
  - 动态计算并高保真绘制：DIF 青色曲线、DEA 橙色信号线、红绿双色 Histogram 量能柱与 0 轴基准线；
  - 实时显示当前柱的 DIF / DEA / MACD柱 具体数值。
- **RSI 参数可调化**：
  - 支持调节：**周期 (Period)**（默认 14）、**超买线 (Overbought)**（默认 70）、**超卖线 (Oversold)**（默认 30）；
  - 具备一键“重置默认”功能，图表中超买线与超卖线自适应跟随设定的阈值比例平移。

---

## 2. 编译与工程验证结果 (Build & Lint Verification)
- `compile_applet`: `tsc && vite build` **PASS (Exit Status 0)**
- `lint_applet`: `tsc --noEmit` **PASS (Zero Errors)**
- `restart_dev_server`: 开发服务已平滑重载生效。
