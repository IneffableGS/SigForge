# 外部参考核验：Hyper-Alpha-Arena、Kronos、TimesFM-3、Jev

> **DRAFT — 仅作外部来源事实与架构适配性评估，不是已批准的选型、实现授权或生产准入。**
> 核验日期：2026-10-10。来源限项目/厂商官方站点、官方 GitHub、官方模型卡及其论文。
> 本次未检查或修改 SigForge 生产代码，也未独立复现实验结果。
> SigForge 对照基线：分支 `master`、HEAD `139eef6ea6acc46680540503c587b11ab99b99c9`；审计开始时有 28 tracked modifications、231 untracked 项，外部适配推断仅参考本目录其他 DRAFT 中已标明的 HEAD/WIP 边界。`FACT` 为引用来源直接陈述；适配性为 `INFERENCE`；许可适用与集成需 `HUMAN-DECISION-REQUIRED`。未在 SigForge 上运行模型、比较性能、计算部署成本或做法律意见；未决项包括数据外发边界、许可适用、真实推理延迟/成本与 SigForge 任务基准。

## 结论摘要

- **Hyper-Alpha-Arena** 是完整交易产品/平台参考，不是可直接嵌入的单一组件。适合按需借鉴前端和研究工作流；整体接入会带入另一套交易、策略、数据和账户执行面。
- **Kronos** 与金融 K 线输入最直接相关，存在较小的公开模型可供离线比较；官方仓库与模型卡标 MIT。它仍只是预测候选，论文/README 的基准声明不是 SigForge 上的验证结果，且没有本次可引用的单次推理成本数据。
- **TimesFM-3** 有原生多变量预测、协变量和分位数输出；但自托管权重的官方许可仅允许非商业、非生产使用。商业/生产路线官方指向 Google Cloud 服务，需另外核算云费用与外部服务约束。
- **Jev / TypeSafe AI** 是需要联网与 API key 的托管 typed-decision 模型，而不是行情数值预测器。可评估窄义文本分类/评分用途；模型权重未见公开自托管许可，厂商价格与时延声明尚未独立复核。
- **推断/建议：目前不将任何一项设为 SigForge 默认依赖或生产执行路径。** 如要评估模型，应使用真实、可追溯的研究输入和预先确定的基线与指标；模型输出不能替代 Research/Economic/Execution truth、资格/认证或生产授权门。

## Hyper-Alpha-Arena

### 一手来源事实

- 官方 README 将其描述为完整的加密货币交易平台，覆盖 Hyperliquid 与 Binance Futures，并列有 AI Trader、Program Trader、因子研究和信号监控；README 声称支持 testnet 和 mainnet 交易。这些是项目自身声明，不是本次运行或安全验收结论。
- 官方部署文件采用 Docker Compose，包含应用和 PostgreSQL；Dockerfile 展示 Node 前端与 Python 3.12 后端。所查文件未给出最低 CPU、RAM、GPU 规格。
- 官方许可证为 Apache-2.0。
- GitHub API 显示最近一次 push/commit 为 2026-05-13，仓库未归档；查询日仓库有 24 个 open issues。`updated_at` 晚于最近 commit，不能单独代表代码近期维护。

### 架构适配性（推断）

- 可作为交易 UI、信号呈现和研究工作流的产品参考；不是一个小型前端库。
- 把整套平台接入 SigForge 会引入平行的策略、数据、账户与执行栈，并可能跨越现有 production authority、risk 与 HITL 边界。因此除非存在明确、独立的 UI/工作流需求，不建议整体复用；之后可针对具体交互逐项比对。
- 对其 mainnet、密钥、数据库初始化和“production-ready”相关路径，需要另行做代码、安全和运行核验，不能仅凭 README 宣称采用。

### 来源

- [官方仓库 README](https://github.com/HammerGPT/Hyper-Alpha-Arena/blob/main/README.md)
- [官方 Docker Compose](https://github.com/HammerGPT/Hyper-Alpha-Arena/blob/main/docker-compose.yml)；[Dockerfile](https://github.com/HammerGPT/Hyper-Alpha-Arena/blob/main/Dockerfile)
- [官方许可证](https://github.com/HammerGPT/Hyper-Alpha-Arena/blob/main/LICENSE)
- [GitHub 仓库元数据](https://api.github.com/repos/HammerGPT/Hyper-Alpha-Arena)；[最近 commit API](https://api.github.com/repos/HammerGPT/Hyper-Alpha-Arena/commits?per_page=1)

## Kronos

### 一手来源事实

- 官方项目把 Kronos 定位为面向金融 OHLCVA K 线序列的预训练模型家族，提供价格预测、波动预测和合成 K 线任务。预测器支持生成未来 `open/high/low/close/volume/amount`，以及通过 `sample_count` 等参数采样预测路径。
- 官方公开模型表列出：Kronos-mini 4.1M 参数、上下文 2048；Kronos-small 24.7M/512；Kronos-base 102.3M/512。`Kronos-large` 为 499.2M，但该 README 标示尚未公开。对 small/base，较长输入会被截断到 512。
- 官方 README 提供批量预测接口并说明其利用 GPU 并行；推理示例使用 Python/PyTorch。官方微调示例分 tokenizer 与 predictor 两阶段，并使用 `torchrun` 多 GPU 启动。官方材料未给出最低硬件规格、单次推理耗时或每次推理的货币成本。
- 作者论文报告训练语料超过 12B 条 K 线、来自 45 个全球交易所，并报告在其基准任务上的预测/波动/合成数据结果。该等数字和效果是论文作者的报告，本次没有独立复现。
- GitHub 项目许可证与公开 Hugging Face 模型卡标示 MIT。仓库 API 的 `pushed_at` 为 2026-04-13；这只是维护信号，不代表模型质量或支持承诺。

### 架构适配性（推断）

- 在四个候选中，它与 SigForge 的 K 线研究输入最直接匹配，适合先做独立、离线的预测候选比较。
- 公开参数规模低于 TimesFM-3，但参数量不等于实际资源成本；仍需测量加载内存、批量吞吐、冷启动与所需硬件。
- 预测 K 线不等同于经过成本/风险/执行校验的策略收益。论文基准优势不能推导出对目标交易所、币种、周期或 SigForge 成本模型有效；应使用真实数据与适当时间切分，和朴素及现有基线比较，并记录 checkpoint、预处理、时间范围和预测配置。
- 目前不建议将其权重或预测器写入默认运行链；先完成可复现评测和许可证/模型来源复核。

### 来源

- [官方 GitHub 仓库与 README](https://github.com/shiyu-coder/Kronos)
- [Kronos 论文（arXiv HTML）](https://arxiv.org/html/2508.02739)
- [Kronos-small 官方模型卡](https://huggingface.co/NeoQuasar/Kronos-small)；[Kronos-mini](https://huggingface.co/NeoQuasar/Kronos-mini)；[Kronos-base](https://huggingface.co/NeoQuasar/Kronos-base)
- [官方项目许可证](https://github.com/shiyu-coder/Kronos/blob/main/LICENSE)
- [仓库维护元数据](https://api.github.com/repos/shiyu-coder/Kronos)

## TimesFM-3

### 一手来源事实

- Google Research 将 TimesFM-3 描述为零样本时间序列预测模型，具有 330M 参数；官方博客称其训练使用超过 1T 个真实及合成时间点。
- 官方材料说明它支持单变量和原生多变量预测，可联合预测多个目标，接收过去协变量及已知的未来协变量，并为预测输出多个分位数。Google Research 博客报告在其公开基准上的结果；这些厂商/作者报告不是本次独立复现。
- 官方模型卡列出 20 层、模型维度 1280、16 heads；数据说明包括 GiftEvalPretrain（排除与 FEV-Bench 重叠的数据）、截至指定日期的 Wikipedia Pageviews、Google Trends，以及合成/增强数据。官方 README 当前示例还说明较长上下文会截断至 global context 上限 15,360。
- **许可边界：** TimesFM 源码与 TimesFM 权重版本的许可不同。官方 README 表明仓库代码采用 Apache-2.0、权重截至 2.5 为 Apache-2.0；TimesFM-3.0 自托管权重采用 `TimesFM Non-Commercial License v1.0`，限非商业且非生产用途。许可将非商业目的限为不关联商业收益、生产部署或营收的测试/评估/研究；商业或生产使用需另获许可。公开权重不得用于商业或生产交易决策。
- Google Cloud BigQuery 文档（2026-10-07 更新）称可通过 BigQuery ML 使用 TimesFM，商业用途适用 Google Cloud 条款，且该路线不受自托管权重非商业许可限制。此为托管服务路线，不等于权重许可放宽。所查官方材料未列出具体每次预测费用或本地最低硬件成本。
- 官方 GitHub 仓库于 2026-09-29 有 push；官方发行页列出 TimesFM-3.0 release。维护活动不代表性能或运维 SLA。

### 架构适配性（推断）

- 多目标和协变量接口可能适用于联合评估相关市场序列或额外特征；但官方材料面向通用时间序列，不能假设它比金融专用 Kronos 更适合 K 线、波动率或交易收益预测。
- 自托管只适合明确符合非商业、非生产许可的研究/评估；SigForge 的具体研究是否符合该定义应由业务/法务确认，不能从“研究”一词推断许可适用。
- 若需要商业/生产用途，应评估 BigQuery 等获准云服务的具体条款、数据边界、延迟、费用和可复现性；不要先下载受限权重再将其用于生产。
- 330M 参数及超过 1T 训练点是规模信号，不是可直接换算的 SigForge 部署成本。本次没有从官方资料取得单次推理耗时或硬件最低要求。

### 来源

- [Google Research：TimesFM-3 官方介绍](https://research.google/blog/timesfm-3-a-zero-shot-foundation-model-for-multivariate-forecasting/)
- [官方 GitHub 仓库/README](https://github.com/google-research/timesfm)
- [官方 TimesFM-3.0 PyTorch 模型卡](https://huggingface.co/google/timesfm-3.0-pytorch)
- [TimesFM-3.0 权重许可全文](https://huggingface.co/google/timesfm-3.0-pytorch/blob/main/LICENSE)
- [Google Cloud：BigQuery TimesFM 模型文档](https://docs.cloud.google.com/bigquery/docs/timesfm-model)
- [官方 release](https://github.com/google-research/timesfm/releases/tag/v3.0.0)

## Jev / TypeSafe AI

### 一手来源事实

- TypeSafe 官方文档将 Jev 描述为托管的 System One 决策模型：输入 `state` 与 typed questions，可请求 Choice、Score、Noul 等结构化结果/概率；支持一次请求中并行多个问题。官方文档明确称它不是文本生成模型。
- 官方快速开始使用远程 HTTPS `POST https://api.typesafe.ai/v1/systemone` 和 Bearer API key，并提供 Python SDK；官方 Python SDK 要求 Python ≥3.10、许可证 MIT，GitHub 元数据显示 v0.7.4 于 2026-10-09 发布。SDK 为开源，不代表 Jev 模型权重可自托管；在所查官方材料中未发现权重下载或自托管许可。
- TypeSafe 的产品发布页标注 Jev 为 early access，给出输入 `$0.042/MTok`、输出免费及 `70–500ms` 端到端时延。这些是厂商发布声明，未通过登录后的当前 billing 页面、SigForge 输入或独立延迟测试复核；官方 API 文档有 HTTP 429 状态，但本次未找到公开数值配额。
- 官方隐私政策称不会使用 prompts/其他 Input 训练或微调模型，同时对个人数据规定为服务/商业目的合理必要期间的保留。该承诺不表示输入完全不被处理或不保留，也不构成私有策略、仓位或账户数据适合外传的结论。

### 架构适配性（推断）

- 可能适合评估非结构化事件/新闻/文本的窄义分类或评分；不适合作为行情数值预测器、路由规则、授权逻辑或精确计算的替代品。
- 它引入外部服务依赖、API key 管理、网络延迟/限流与输入数据外发。若评估，应先确认可发送数据边界、现行价格/配额/服务条款，并只在离线/旁路场景验证其输出质量。
- Choice/Score 的 confidence 或概率不能视为通过资格、认证或生产授权门。确定性业务规则继续由 SigForge 既有代码负责。

### 来源

- [TypeSafe 官方文档：Introduction](https://docs.typesafe.ai/introduction.md)；[API](https://docs.typesafe.ai/api.md)；[Quickstart](https://docs.typesafe.ai/introduction/quickstart.md)
- [TypeSafe 官方 Jev / System One 发布说明](https://typesafe.ai/blog/introducing-system-one-models-and-jev)
- [官方 Python SDK 仓库](https://github.com/typesafe-ai/typesafe-sdk-python)
- [TypeSafe 官方隐私政策](https://typesafe.ai/legal/privacy-policy)

## 边界与后续评估要求（推断）

SigForge 的边界事实以 [研究架构知识](../../system-knowledge/10-research-architecture.md) 和 [Evaluation / Evolution Plane 知识](../../system-knowledge/EVALUATION-EVOLUTION-PLANE.md) 为准：模型输出应留在研究/评估用途，不可替代 canonical 证据、经济事实或生产 authority / risk / HITL 控制。

如果后续授权进行候选评估，最小可比性要求是：

1. 使用真实、可追溯的输入与固定时间切分，禁止用合成输入伪造 PASS。
2. 事先固定任务、预测窗口、基线、指标、成本口径和通过/不足的判定规则。
3. 保存模型名称/版本/checkpoint、代码版本、预处理、输入身份、运行参数与结果，使同一输入可复算。
4. 单独评估数据许可、模型许可、托管服务隐私/费用、硬件/延迟/限流和故障回退。
5. 明确预测/分类结果不自动成为 Signal、StrategyDecision、Claim、Qualification、Certification 或生产执行授权。

以上为评估建议，不代表已批准开展实盘/生产集成。
