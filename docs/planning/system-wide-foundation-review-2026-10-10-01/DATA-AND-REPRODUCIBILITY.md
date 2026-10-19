# 数据与可复现性审计

> **DRAFT — NOT APPROVED — AUDIT OUTPUT**

## 目的、基线与证据范围

盘点数据与实验可信度上的硬条件和当前已知风险。基线 HEAD `139eef6ea6acc46680540503c587b11ab99b99c9`，本轮未采集/重建数据、未运行研究，也未检查全部历史研究工件。现状引用旧审计中的 CI failure 原始证据和 WIP 检查；不是完整数据目录审计。

## 可复现研究至少要绑定什么

一个可重算/审计的 ResearchRun 应能追溯：

`research intent + requirement/unit + admission/lock + hypothesis/version + market/universe + source/feed + exact time range + bar/trade/funding inputs + preprocessing + code/config + seed + run artifact hashes + evaluator/verdict`

实际交易经济样本另需：

`canonical decision/intent + attempt + venue order IDs + actual fills + fee/slippage/funding evidence + full position lifecycle + reconciliation state + economic sample identity`

仅有 OHLCV 片段、策略名称、一个收益数值、模型 checkpoint 或 PASS 标签都不能替代上述数据身份。生产和历史 outcome 不能倒灌成为 ResearchTruth；测试数据不伪装成真实市场/实盘结果。

## 当前证据与缺口

| 主题 | 已知事实/证据 | 限定和风险 |
|---|---|---|
| 输入与身份 | HEAD 有数据/source/admission/contracts 结构；dirty WIP 中出现 research market profile、closed-candle acquisition、research unit binding 等内容。 | WIP 不构成 HEAD 能力；所有 exact input lineage 的 clean HEAD 运行未证实。 |
| closed candle / PIT | 旧 CI 失败中有 basis/universe 和研究数据缺失；系统资料强调时间正确、闭合 bar 与 point-in-time 边界。 | 当前没有获批获取运行；本轮不判断所有源是否严格无 look-ahead。 |
| 数据/工件可用性 | CI 有若干测试因研究工件或 universe 缺失失败；本地 `data_runs/`、`artifacts/` 是 untracked WIP。 | 本地存在不表示 CI 能取得、输入合法、版本稳定或归属清楚。 |
| 本地 outcome | 旧审计曾看到 untracked `data_runs/real-validation-solusdt-1h/...` 工件，其 net edge 为负、qualification UNKNOWN，报告的 economic-qualified 符号和 run symbol 不一致，且 `economic_sample_ids` 为空。 | 只能当可疑 WIP 例子；不作为收益、资格、生产或总体能力证据。未在本轮读取或重算该数据。 |
| Market history / external acquisition | 旧 CI 的部分测试依赖 Binance metadata 网络请求，另有 universe 文件依赖。 | CI 要稳定与外部服务隔离，但不能因此永久删掉真实 integration coverage；应分层并注入 fixture/cassette 与独立受控 network job。 |
| 依赖/代码版本 | 没有确认的 lock/constraints，范围依赖可使干净解析的具体版本随时间改变。 | 影响同输入重放；是否引入何种 lock 需要维护者决策。 |
| Economic sample | contract 有生命周期、成本和 identity 约束。 | 本轮没有实际 fill-backed EconomicSample 证据。 |

## 可复现性要求（后续验收提案）

1. 基线输入可获得且受许可；保留明确时间范围、时区、频率、symbol/universe、source 和 availability timestamp。
2. 每个 bar/trade/funding 数据快照有稳定内容 hash/manifest；缺口、重复、修订、异常和过滤规则可审计。
3. 数据处理版本、研究代码 SHA、配置、依赖锁、随机种子、执行器与模型权重/参数绑定到结果。
4. 预测或策略评估采用按时间推进的 train/validation/test 或 walk-forward；禁止未来信息泄漏、label overlap、survivorship bias 和只选择成功策略。
5. 收益指标预先规定费用、滑点、资金费、延迟、成交/仓位约束和 failure accounting；有 naive/statistical/当前系统 baseline。
6. 每个阶段输出 immutable run manifest 和失败清单；同输入重跑如有 nondeterminism 要量化/解释。
7. EconomicSample 仅由可对账 actual fill lifecycle 派生，研究估值不能混成 execution truth。

这些是质量门建议，并不授权本轮创建数据、运行研究或修改正式合同。

## 明确未检查

- 全部数据源配置/密钥权限、完整数据集版本与行情修订语义。
- 每个研究工件的 checksum、dataset fingerprint 是否与生产对象一致。
- 时间切分、泄露、幸存者偏差、统计功效与金融指标全部实现细节。
- 真实账户/venue 的 fill、fee、funding 与 reconciliation 记录。
- 数据保留和外部数据处理的合同/法律约束。

## 证据和责任

来源：旧 `CI-ROOT-CAUSE-REGISTER.md`、`SYSTEM-STATUS.md`、`END-TO-END-MATRIX.md`，以及 `docs/system-knowledge/` research/data/economic 边界。Data/Research/Economic owner 分别决定数据合同和验收；维护者决定依赖锁/CI 数据 fixture；运营/交易 owner 负责实际成交来源核验。未来更新本文件应注明输入快照与计算方法，不能覆盖历史结论。
