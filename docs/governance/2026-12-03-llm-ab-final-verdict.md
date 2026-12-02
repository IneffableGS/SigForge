# LLM 组件前瞻对照试验（OI-27）最终结论（2026-12-03）

> **状态：**`NEGATIVE_OR_NO_INCREMENT`（按既定截止规则不接入主线，排入 `2027-01-31` 统一移除）
> **授权与判定：**所有者 2026-12-03 `DG-5`（台账 `CHG-2026-12-006`），依据 `FREEZE-2026-11-05`（`docs/governance/2026-11-05-evidence-freeze-decision.md` §3）既定规则。
> **数据源：**`data/research/llm_ab/records.jsonl`（484 条）与 `data/research/llm_ab/report.json`（`generated_at_utc: 2026-12-02T17:29:55.661996+00:00`）。

## 1. 完整样本最终评估结果（FACT）

- **样本范围：**`2026-10-25T04:53:49+00:00` 至 `2026-11-25T12:18:07+00:00`，共 `45` 批次、`6` 个主流合约（`BTC/USDT`、`ETH/USDT`、`BNB/USDT`、`SOL/USDT`、`XRP/USDT`、`DOGE/USDT`），`484 / 484` 条记录（`242` 组同刻配对）全部成熟完成评分（原 11-24 报告只评分了 `436 / 448` 条）。
- **成本假设：**`PRODUCTION_CONSERVATIVE_TCA_BPS = 17.0` bps（每次开仓计入双边往返保守成本）。

| 配置 | 评分记录 | 有方向信号 | 方向胜率 | 有方向签名均值 | 开仓次数 | 扣成本后动作均净收益 |
|---|---:|---:|---:|---:|---:|---:|
| `analyze_fast`（无 LLM 辩论/情景/新闻） | 242 | 239 | 59.41% | +29.11 bps | 206 | **+5.74 bps** (`0.00057418`) |
| `single_deep`（含 LLM 组件） | 242 | 217 | 59.91% | +28.03 bps | 128 | **+4.39 bps** (`0.00043929`) |

- **配对方向检验（McNemar exact test）：**`only_fast_correct = 4`，`only_deep_correct = 3`，双侧 `p = 1.000`（无统计显著差异）。
- **配对动作净收益（Exact sign test）：**`242` 对中 `deep_better = 44`，`fast_better = 38`，`ties = 160`；深度档相对快速档平均净收益差 **`-1.35 bps`**（`-1.3489459269774786` bps），双侧符号检验 `p = 0.5811`（无统计显著优势）。

## 2. 判定与处置（DG-5 / CHG-2026-12-006）

1. **研究结论：**按 `FREEZE-2026-11-05` §3 的事前判定规则（配对检验深度档扣成本后不优于快速档且未能展现显著正向增量），正式认定 LLM 分析与决策组件**未能产生统计显著正向增量**。
2. **计划任务处置：**对照采集窗口已于 `2026-11-25` 结束，计划任务 `SigForge-LLM-AB` 已停用（`Disabled`）。
3. **移除排期与解耦说明：**静态 AST 扫描显示当前非冻结区 `src/` 中共有 `71` 个文件仍引用冻结模块（涵盖 `api`: 3、`application`: 32、`cli`: 10、`experiments`: 2、`layer2_factor`: 1、`layer2_forecast`: 5、`layer7_evolution`: 10、`pilot`: 1、`workflow`: 7）。按所有者 `DG-5` 决定，Wave 2 不在此时大规模拆线删库，而保持现有开发冻结与主线隔离，将 LLM 相关冻结模块（`layer3_*`、`layer4_decision`、`intelligence`、`research_advisory`、`plugins`、`layer6_memory`、`application/{decision_pipeline,profile_router,factory_cognitive}` 等）统一排入 **`2027-01-31`（Wave 5 / `E-1`）** 执行物理移除，与 `experimental-live` 范围续签复核同步收口。
4. **脚本修复：**`scripts/research/llm_component_ab.py` 新增重试退避与批量 1h K 线预取（`evaluate` 全量 484 条无需逐条 484 次独立请求导致 `SSLEOFError`），`tests/test_llm_component_ab.py`（`3 passed`）继续通过。
