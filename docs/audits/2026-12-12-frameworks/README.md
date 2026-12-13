# 六框架源码审计与首轮演进归档

2026-12-12 · **历史记录** · SigForge `integrated`，基准提交 `1b76f2adca47ee98caa8424f1415bc29c29aec34`。两次交付共享提交，工作树不同。本文保留当时的审计判断、试验范围和方案。阅读当前实现请对照 [PRODUCT](../../../PRODUCT.md)、[DESIGN](../../../DESIGN.md)、[系统知识入口](../../system-knowledge/README.md) 与 [治理规则](../../../AGENTS.md)。

## 阅读顺序

|需要回答的问题|入口|
|---|---|
|为什么先修统计可比性|[执行摘要](00-Executive-Summary.md) · [本地源码与治理 S01–20](SigForge.md) · [跨框架矩阵](Matrix.md)|
|模型、试次、时钟、成交和成本如何比较|[金融数学与验证 M1–9](Methods.md) · [基准与反例 B1–4](Benchmark.md)|
|当时的设计选择如何演进|[审计阶段架构建议](Architecture.md) → [P0 后的路线图](00-Roadmap.md) · [海外 Linux 设计](02-Linux-Architecture.md) · [工作台设计](03-Workbench.md)|
|哪些缺陷有后续修复|[P0 修复和验收记录](01-P0.md) · [独立数值复核](05-math.json) · [工作树差异清单](source-verification.json)|
|如何回查原始证据|[提交、依赖与许可基线](Baseline.md) · [逐条引文](Evidence.csv) · [原核验记录](verification.json) · [交付包与文件指纹](manifest.json)|

|源码分册|适用主题|复用边界|
|---|---|---|
|[Fincept Terminal](FinceptTerminal.md)|按需订阅、请求代次、有效参数|只读显示与参数校验。保留 AGPL 和依赖审查|
|[Microsoft Qlib](Qlib.md)|特征、数据可见性、训练隔离、因子评价|校准日历、标签和净成本后再作离线对照|
|[Microsoft RD-Agent](RD-Agent.md)|实验轨迹、反馈与失败记账|不继承奖励、自动执行或晋级权限|
|[VectorBT 社区](VectorBT.md)|参数广播、列身份、信号与成交|隔离对照。Commons Clause 及商业使用需另核|
|[NautilusTrader](NautilusTrader.md)|事件钟、撤单竞态、部分成交与恢复|推断成交和估算费用不能作为实付证据|
|[QuantConnect LEAN](Lean.md)|动态成员、合约乘数、结算币与现实模型|固定结算和保证金假设须单独验证|

## 两个时点的证据边界

1. **源码审计**。原目录 `SigForge-Audit-20261211`，包名 `SigForge-Audit-20261212.zip`。13 份报告及 [数据与工作区摘要](local-baseline.json) 对应 18 个既有 WIP。S13–14、B3 记录修复前行为。旧测试与性能数据均为 HISTORICAL_ONLY。市场切片仅用来复核计算合同。
2. **首轮演进**。原目录 `SigForge-Evolution-20261212`，包名 `SigForge-Evolution-20261212.zip`。4 份报告对应首轮 P0 的 22 个附加工作树文件。该阶段的 434 项通过与 3 项排除不代表后续版本的验证状态。DSR 是逐期标准误近似，账本试次不能证明独立性。PBO 共同样本与资格条件以该阶段报告为准。Linux 与工作台均为当时设计，不能推定现网就绪。

两轮的 P 编号只在各自报告内有效。路线阶段和受治理的 P5 连续性链应分开解读。归档不批准新 day-0、实盘、采集、策略变更或 Evidence Freeze 例外。新增结论应写入后续记录并链接本页，保留这里的原结论及原始包。

## 校验与复核方法

- `Evidence.csv` 保留 581 条逐项引文、282 个源文件、报告行号、仓库标识、版本、行范围、文件 SHA-256 与来源。归档时按 Git 对象核验 577 条，按 `WIP@` 指纹核验 4 条。按引文计，257 条原字节一致，324 条经 CRLF/LF 转换后一致。相对源码链接指向当前检出，行号取自历史快照。通过提交号与路径读取历史对象，例如 `rtk proxy git show 1b76f2adca47ee98caa8424f1415bc29c29aec34:src/sigforge/application/research_authoring.py`。WIP 只能凭原字节复核，不能从提交推导。
- [清单](manifest.json) 保存两个原始 ZIP 的 SHA-256、各成员的原始大小与指纹，以及入仓副本统一 LF 后的指纹。两包均已做 CRC 与外部原件逐字节核对。原版 `source-verification.json` 中的报告哈希适用于原件。归档版修复相对路径、替换第二行空白为历史导航、保留正文行号，并从 `local-baseline.json` 去除分钟行情的三个样本行。保留数据版本、覆盖统计、环境、反例和数学复核摘要。
- 旧复现命令用于解释当时环境，路径按仓库名 `SigForge` 与两个外部目录同级书写。外部脚本与日志链接指向清单，按原包及成员名查找。命令可能需要既有隔离环境、研究数据、源码导出与历史 WIP。执行前校验身份、权限和输出隔离，勿在原件上重新生成结果。归档本身未运行任何测试、访问研究数据库或调用交易接口。
- 本目录只收自有报告、指标摘要与证据索引。外部源码、压缩包、补丁、原始日志、脚本、缓存、凭据、数据库及模型均留在仓库外。正文使用公开源码链接与符号名，未引入第三方实现。已筛查绝对路径、常见凭据模式、文件规模与许可说明。未进行商业授权或法律意见核验，未对外部链接执行在线可达性测试。
