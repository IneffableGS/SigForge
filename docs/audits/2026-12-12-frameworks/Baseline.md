# 审计基线、来源与依赖风险
> [历史归档 · 源审计 · 2026-12-12](README.md)　下文状态仅适用于原快照。
2026-12-11 锁定，2026-12-12（上海）完成复核。审计目录 外部 SigForge-Audit-20261211 目录，外部仓库均为独立 Git 检出，路径为 sources/ 下同名目录，其中 LEAN 为 Lean，Nautilus 为 nautilus_trader。以下版本只描述本次读到的提交，不承诺对应最新发布包。切换复核版本应在另一个独立临时目录按完整 SHA 获取，不能以分支今日状态代替。

|源码与报告|已锁分支、版本和完整 SHA|许可与复用决策|
|---|---|---|
|[Fincept Terminal](FinceptTerminal.md)|main，CMake 4.5.3，[2ab7fe8463a52b2e51937cf69c38739901fdd92a](https://github.com/Fincept-Corporation/FinceptTerminal/tree/2ab7fe8463a52b2e51937cf69c38739901fdd92a)|AGPL v3。Qt 6、OpenSSL、Python 双环境、行情 API 与远端分析服务分别核准。修改版网络使用和分发涉及源码提供义务，整栈引入风险高。只借鉴订阅与回执模式。|
|[Microsoft Qlib](Qlib.md)|main，SCM 开发快照，[8a165037314818e6d6b93dc165841e5582063a74](https://github.com/microsoft/qlib/tree/8a165037314818e6d6b93dc165841e5582063a74)。v0.9.8 标签为另一提交，安装版本串 UNKNOWN|MIT，保留声明。LightGBM、PyTorch、MLflow、Tianshou、求解器与输入数据分别核验。科研适配成本中高，勿加载未验证的序列化模型。|
|[Microsoft RD-Agent](RD-Agent.md)|main，v1.0.0，[484776c211e4fbbeef03e0ec00d6bbee7362a4f4](https://github.com/microsoft/RD-Agent/tree/484776c211e4fbbeef03e0ec00d6bbee7362a4f4)|MIT，保留声明。模型、容器、数据权利、代码执行和调用费单列。生成代码与模型反馈的风险高于基础包许可风险。|
|[VectorBT 社区](VectorBT.md)|master，v1.2.2，[16eae937db92ce990db544af5ac9434b1b1f4226](https://github.com/polakowo/vectorbt/tree/16eae937db92ce990db544af5ac9434b1b1f4226)|Apache 2.0 + Commons Clause。收费交付与服务的 Sell 范围须先核。NumPy/Numba、PyO3 二进制与平台矩阵独立锁定。PRO 未审。|
|[NautilusTrader](NautilusTrader.md)|develop，Rust 0.70.0，Python 2.0.0rc11，[163e3df71ddc28b79b516b57b68e852bf09eb025](https://github.com/nautechsystems/nautilus_trader/tree/163e3df71ddc28b79b516b57b68e852bf09eb025)|LGPL-3.0-only。修改、链接、替换及分发方式需核对。Rust 及 Python ≥3.13、<3.16 与当前 3.11.9 探针栈分开。运行时与适配器运营成本高。|
|[QuantConnect LEAN](Lean.md)|master，同 SHA 构建标签 18322–18328，[58c3d0e53eae4e39b51afab36c58bba6a5fdd680](https://github.com/QuantConnect/Lean/tree/58c3d0e53eae4e39b51afab36c58bba6a5fdd680)|Apache-2.0，保留适用许可、变更和归属。net10.0、pythonnet、MathNet、市场数据与经纪连接器分别审查。优先复核数学合同。|
|[SigForge](SigForge.md)|integrated，1b76f2adca47ee98caa8424f1415bc29c29aec34。已修改和未跟踪文件另存指纹|共享工作树只读。未评估对外再许可权。外部取证程序仅放在 reproduce/。|

许可证判断为工程筛查，条款依据见各分册固定 SHA 的 LICENSE、构建清单及 F4、Q1–8、R9–12、V5、N14、L12。未进行传递依赖全量 SBOM、二进制可复现构建、数据再分发授权或商业法律审查，均为 NOT VERIFIED。

**避免重复评价。** F4 的环境清单包含 pyqlib 0.9.7、rdagent 0.8.0。R12 的新建环境另钉 Qlib 2fb9380b342556ddb50a4b24e4fe8655d548b2b8。两者都不能直接继承本次 Qlib main 的能力结论。Fincept 的原生工作流、Python 本地评分、Qlib 调用、远端 QuantLib 客户端分别取证。Qlib 训练器对 LightGBM/Tianshou 的调用也不等于实现了上游算法。外部环境实际部署及既有 Conda 解析版本 UNKNOWN。

## 证据和复核范围

- E0 表示缺少验证或只有假设。E1 为文档、清单或接口声明。E2 已检查实现和调用。E3 加入具体测试的输入与断言，测试执行状态另列。E4 限本轮实际运行或独立数据核验覆盖的特定场景。等级不作质量分。
- CURRENTLY_VERIFIED、HISTORICAL_ONLY、NOT_RUN、BLOCKED 描述验证状态。IMPLEMENTED、PARTIALLY_IMPLEMENTED、DEPRECATED、PLANNED 与 NOT_VERIFIED 描述能力成熟度。仅定义或未见调用只在该搜索范围内成立。E4 的合成样例只证明行为，不能充当真实研究或交易业绩。
- [证据索引](Evidence.csv) 逐条给出分册、正文行与证据键、仓库、提交或 WIP 文件哈希、路径、起止行、在机文件哈希及链接。符号和判断见对应正文。重复引文保留以便双向追踪。报告正文行号按 UTF-8 文本计算。[最终核验](verification.json) 记录源提交、分支、提交时间、外部跟踪文件差异、行号及工作区对照。
- [原始基线](local-baseline.json) 是 12 月 11 日实际取证时点。数据文件可能由原有任务更新，整库哈希与基准窗口哈希分别核验。核查执行环境未启用生产凭据、未请求场所接口、未运行生产服务。外部临时工作目录和独立依赖环境只为此次研究使用。
- 报告引用范围为直接相关入口、实现、调用者与反例的定向审计。未对所有平台、所有策略、所有网络异常和所有版本执行穷举验证。运行详情及排除项见 [Benchmark](Benchmark.md)。
