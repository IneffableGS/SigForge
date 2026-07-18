# Task WP1 报告 — 脊柱合同类型（无接线）

## 结论

WP1 已按范围完成：新增合同类型、统一导出和合同测试；未增加 Adapter、Pipeline、OMS 或实时交易接线。

## 实现内容

- 新增 `Prediction`、`ModelOutput`、`PredictionDirection`，方向严格为 `LONG|SHORT|NEUTRAL`，不含 BUY/SELL。
- 新增 `ResearchEvidence`。
- 新增 `AlphaAssessment`、`SignalBundle`，均标注「M1 仅类型未接线」。
- 新增 `RiskVerdict`、`PortfolioSizingResult`、`PolicyVerdictPartial`、`PolicyVerdict`。
- `PolicyVerdictPartial` 使用 Pydantic v2 `model_validator`，保证 `allowed=True` 必须有 `risk_pre.passed=True`。
- 新增 `OrderCommand`，独立表达 `requested_size_pct` 与 `authorized_quantity` / `authorized_size_pct`。
- 新增多维质量 `Outcome`，`market_regime` 字段始终存在且默认 `""`。
- 新增 `IntentSource`（`SIGNAL/AI/HUMAN/EXTERNAL`）和预留的 `AiOutputLevel`。
- 更新 `contracts/__init__.py`，导出新增合同并重导出现有合同。
- 关键合同注释包含「状态机 M1 不做」。

## TDD 证据

### RED

先创建 `tests/test_contracts_spine.py`，随后运行：

`pytest tests/test_contracts_spine.py -v`

结果：退出码 2，收集阶段因 `AiOutputLevel` 无法从 `sigforge.contracts` 导入而失败；失败原因与尚未实现 WP1 合同一致。

### GREEN

实现最小合同类型后再次运行同一命令：

`pytest tests/test_contracts_spine.py -v`

结果：退出码 0，`7 passed in 0.25s`。

## 回归验证

运行：

`pytest tests/test_contracts_intent.py tests/test_contracts_execution.py -q`

结果：退出码 0，`8 passed in 0.19s`。

IDE 诊断检查新增合同和测试：无 linter 错误。

## 自审

- 范围：仅修改 `src/sigforge/contracts/`、新增 `tests/test_contracts_spine.py` 和本报告。
- 不变量：空证据或失败的 pre-risk 均不能生成 `allowed=True` 的局部裁决。
- 语义：Prediction 不承载订单动作；建议仓位与授权数量/仓位保持独立字段。
- 兼容性：未修改 `TradeIntent`、`RiskCheckResult`、`OrderResult`、`Position` 的现有字段。
- 架构：未新增 AI→Broker 路径，未触碰 layer、pipeline、OMS 或 adapter。

## 关注项

无。`PolicyVerdict` 为 M3 预留骨架，WP1 不声明完整 Policy 状态机或运行时接线。
