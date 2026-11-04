# 提案：量化交易核心论文库（文献登记 + 前端展示）

> **类型：** 提案（草案）
> **日期：** 2026-11-04 起草
> **状态：** **待所有者决定**，未实施任何改动
> **起草：** AI 助手，只负责分析和起草；决定由所有者作出
> **所有者要求（原话）：** "是否可以建立一个'量化交易交易核心论文库'？请详细分析、评估我这个想法。""我希望前端也要展示'量化交易核心论文库'。""论文库先写提案。"
> **不涉及：** 任何门槛、认证、授权、冻结区。

## 1. 摘要

- **做成什么：** 一个结构化的"文献登记"，而不是 PDF 堆或问答机器人。每篇论文一条登记（元数据、文中报告的效应、证据强度、对加密市场的适用性），另配一份按需补写的结构化笔记。这些内容同 SigForge 的假设、单元和检验结果双向关联。
- **作用：** 文献只提供**先验**：决定先测什么、预期效应打几折、功效怎么算。它**不是证据**，不能改变或绕过任何门槛。
- **前端：** 研究工作台新增子页"量化核心论文库"，只读展示，可以筛选、查看笔记、看到"SigForge 是否测过、结果如何"。
- **首批：** 约 27 篇，分 9 类（§5）。分 3 期实施，第一期约 1–2 天。

## 2. 为什么值得做

| 价值 | 说明 |
|---|---|
| 提高命中率 | 一轮前瞻预注册要等数月。有经济机制、又有独立文献支持的假设，先验上更可能为真。论文库让"先测什么"有依据 |
| 校准预期 | 文献效应在样本外通常大打折扣（McLean & Pontiff：样本外 −26%，发表后 −58%）。预注册时写明"文献效应 × 折扣"，再据此做功效核算。H-LOWVOL 和 B4 的经验都说明，功效不足的单元不该开 |
| 方法有出处 | DSR、多重检验、分阶段评估、执行成本等方法，已经按标准文献实现。论文库让每个方法都有可追溯的来源 |
| 少走回头路 | 别人已经证伪的方向（如很多股票异象在复制研究中失败），在动手前就能看到 |
| 闭环 | 每条文献记录"在 SigForge 里测过没有、结果如何"。时间长了就能看出哪类文献在加密市场上可迁移，例如 B4 中规模和非流动性的方向与文献相反 |

## 3. 风险与对策

| 风险 | 对策 |
|---|---|
| **版权**：期刊论文的 PDF 不能放进仓库 | 仓库只放元数据（DOI、链接、是否开放获取）和自己写的笔记；PDF 只放本机的 git-ignored 目录（`data/literature/pdf/`），个人使用 |
| **权威偏差**：已发表不等于为真；多为股票、样本内、扣成本前的结果 | 登记里必须填写证据强度字段（资产、样本、是否扣成本、是否有样本外 / 复制研究）；前端用标签醒目显示。论文库只影响"先测什么"，门槛不变 |
| **AI 摘要失真**：没读原文就写摘要容易编造 | 每条结论必须注明页码或表号；登记带 `verified` 字段，只有所有者或核对过原文的人能把它设为 `true`；前端用"未核实"标签明显区分 |
| **因子动物园**：照着文献把几百个因子都测一遍，会让多重检验的惩罚暴涨 | 论文库的用途是**收窄**候选；每次尝试照常计入试验登记 |
| **维护成本** | 不追求一次覆盖全部；登记元数据一次录入，笔记在设计相关假设时再补 |

## 4. 设计

### 4.1 文献登记 `docs/research/literature/registry.jsonl`

每行一篇，字段如下（加 `*` 的为必填）：

| 字段 | 含义 |
|---|---|
| `paper_id`* | 稳定 ID，如 `harvey-liu-zhu-2016` |
| `title`* / `authors`* / `year`* / `venue`* | 引用信息 |
| `doi` / `url` / `open_access` | 链接；`open_access` 为 `true` / `false` / `unknown` |
| `topics`* | 取自固定词表：`multiple-testing`、`decay-replication`、`costs-execution`、`momentum-reversal`、`carry`、`low-risk`、`crypto`、`volatility`、`microstructure`、`machine-learning`、`sequential-testing` |
| `asset_class` / `sample_period` / `frequency` | 文献的数据范围 |
| `reported_effect` | 文中报告的效应，**原文数值 + 表号 / 页码** |
| `costs_included` / `out_of_sample` / `replicated_by` | 证据强度：是否扣成本、有没有样本外检验、被哪些复制研究检验过（引用其他条目的 `paper_id`） |
| `crypto_applicability` | `direct` / `analog` / `method-only`，并附一句理由 |
| `sigforge_refs` | 关联的假设、单元、探索批次，如 `H-FUND-4H`、`DISCOVERY-B4-1104` |
| `sigforge_result` | SigForge 中的结果摘要：`not-tested` / `exploratory-negative` / `confirmatory-fail` / …，并附出处 |
| `verified`* / `verified_by` / `verified_at` | 是否已对照原文核实 |
| `note` | 笔记文件路径（可空） |

读取模块：`layer7_evolution/research/literature_registry.py`（只读）。校验规则：
- ID 唯一，必填字段齐全，`topics` 取自词表；
- `sigforge_refs` 指向确认性检验登记、探索账本或预注册中真实存在的条目；
- `verified=true` 时必须有 `verified_by`。

### 4.2 笔记 `docs/research/literature/notes/<paper_id>.md`

固定小节：
1. 机制（为什么会有这个效应）；
2. 方法（数据、样本、构造）；
3. 结果（带表号 / 页码）；
4. 局限；
5. 对加密市场的适用性；
6. 对 SigForge 的含义（可以怎样做成预注册，预期效应、折扣、功效）。

### 4.3 与研究流程的接口

- **预注册**新增 `literature_refs` 字段，并写明"文献效应 → 折扣 → 预期效应 → 功效"。没有文献依据的假设也允许，但要注明"无文献先验"。
- **探索批次**声明里引用的文献，登记到这些文献的 `sigforge_refs` 中。
- **结果回填**：单次评估得出结论、或探索批次跑完后，更新相关文献的 `sigforge_result`。由测试检查引用一致。
- **门槛不变**：论文库不读、也不写任何门槛、认证或授权的数据。

### 4.4 前端展示

- **入口：** 研究工作台新增子页"量化核心论文库"，与"Alpha 验证与证据""策略生命周期"并列。
- **后端：** 两个只读 GET（与其他 `/api/research/*` 一样公开读取）：
  - `GET /api/research/literature`：列表，可按主题、资产类别、`verified`、`crypto_applicability`、SigForge 结果过滤；
  - `GET /api/research/literature/{paper_id}`：单篇详情和笔记正文。笔记以 Markdown 渲染，不执行任何 HTML。
- **页面：**
  - 顶部：各主题篇数、已核实比例、SigForge 已检验的篇数；
  - 左侧：筛选器；
  - 中间：卡片列表，显示引用、主题、证据强度标签（资产、扣成本、样本外、复制）、"未核实"标签、SigForge 结果标签；
  - 右侧：选中文献的详情（文中效应及表号、笔记、DOI 链接、关联的 SigForge 假设 / 单元 / 批次，可点击跳转到"Alpha 验证与证据"）。
- **展示规则：**
  - 任何未核实的内容都带"未核实"标签；
  - 空字段显示"--"，不显示推测值；
  - 页面顶部固定提示："文献是先验，不是证据，不能替代 SigForge 的检验"。
- **接口变更的配套：** 同步更新 `tests/characterization/golden/`（路由表、GET 快照）、`frontend/openapi.json` 与生成类型，并为前端组件写 vitest 测试。

### 4.5 明确不做

- PDF 入库；
- 向量检索 / RAG（本机 ARM64 装不上 chromadb；几十到两百篇，文本搜索足够）；
- 未经核实的 AI 摘要直接标为已核实；
- 让文献影响任何门槛或授权。

## 5. 首批文献（约 27 篇，9 类）

元数据凭起草人记忆整理，**录入时逐篇对照出版方页面核实**，初始一律 `verified=false`。

| 类别 | 文献 |
|---|---|
| 多重检验与回测过拟合 | Harvey, Liu & Zhu (2016, RFS)；Harvey & Liu (2015, JPM, "Backtesting")；Bailey & López de Prado (2014, JPM, Deflated Sharpe Ratio)；Bailey, Borwein, López de Prado & Zhu (2017, J. Computational Finance, Probability of Backtest Overfitting)；White (2000, Econometrica, Reality Check)；Hansen (2005, JBES, SPA test)；Romano & Wolf (2005, Econometrica)；Harvey (2017, JF, Presidential Address) |
| 异象衰减与复制 | McLean & Pontiff (2016, JF)；Hou, Xue & Zhang (2020, RFS, "Replicating Anomalies") |
| 交易成本与执行 | Almgren & Chriss (2001, J. Risk)；Frazzini, Israel & Moskowitz (2018, "Trading Costs", SSRN)；Amihud (2002, JFM) |
| 动量、反转、低风险 | Jegadeesh & Titman (1993, JF)；Moskowitz, Ooi & Pedersen (2012, JFE, Time Series Momentum)；Asness, Moskowitz & Pedersen (2013, JF)；Frazzini & Pedersen (2014, JFE, Betting Against Beta) |
| Carry | Koijen, Moskowitz, Pedersen & Vrugt (2018, JFE, "Carry") |
| 加密资产 | Liu & Tsyvinski (2021, RFS)；Liu, Tsyvinski & Wu (2022, JF)；Makarov & Schoar (2020, JFE)；Schmeling, Schrimpf & Todorov ("Crypto Carry", BIS WP 1087) |
| 波动率 | Corsi (2009, J. Financial Econometrics, HAR-RV)：HAR 单元的依据 |
| 微观结构 | Kyle (1985, Econometrica)；Cont, Kukanov & Stoikov (2014, J. Financial Econometrics) |
| 机器学习与分阶段检验 | Gu, Kelly & Xiu (2020, RFS)；O'Brien & Fleming (1979, Biometrics)；Lan & DeMets (1983, Biometrika)：分阶段评估的依据 |

首批录入时，同时回填已有的关联：
- HAR 单元 ← Corsi；
- 分阶段评估 ← O'Brien & Fleming、Lan & DeMets；
- 分层认证 ← Bailey & López de Prado、Harvey 等；
- B4 批次 ← Liu, Tsyvinski & Wu、Amihud；
- 资金费率单元 ← Schmeling 等、Koijen 等。

## 6. 分期与工作量

| 期 | 内容 | 工作量（估计） |
|---|---|---|
| 1 | 登记结构、读取与校验模块、测试；首批 27 条元数据（核实出版信息，`verified=false`），回填已有的 SigForge 关联 | 1–2 天 |
| 2 | 两个只读 GET、前端子页、characterization golden / openapi / 前端测试同步 | 1–2 天 |
| 3 | 按需补笔记（随新假设设计进行）；预注册模板加入 `literature_refs` 与功效核算栏；结果回填的一致性测试 | 持续 |

## 7. 待所有者决定

1. 是否批准按 §4 的形式（登记 + 笔记 + 只读前端）建立论文库。
2. 首批文献清单（§5）是否增减。
3. `verified=true` 由谁标记：只限所有者，还是允许 AI 在逐条对照原文并附页码后标记、由所有者抽查。
4. 是否把 `literature_refs` 和功效核算栏作为今后预注册的必填项（建议必填，允许填写"无文献先验"）。
5. 实施顺序：建议第 1、2 期连续做，完成后前端即可看到首批文献。

## 批准记录

- 所有者 2026-11-04 原话：
  - "批准提案 §7"；
  - "你来判断首批清单是否增减，然后你自行执行即可"；
  - "预注册不必引用文献"。
- 各项落实：
  - §7.1：按 §4 建立。
  - §7.2：清单由起草人调整。删去 Kyle (1985)：纯理论，SigForge 中没有用处。新增 5 篇，均为 SigForge 正在使用或下一步要用的方法 / 主题：
    - Bailey & López de Prado (2012)：PSR 与最短记录长度；
    - Lo (2002)：Sharpe 的统计性质与年化，年化 Sharpe 条件的依据；
    - Novy-Marx & Velikov (2016)：异象的交易成本与换手；
    - He, Manela, Ross & von Wachter：永续合约与资金费率定价，资金费率 / 基差因子的依据；
    - Politis & Romano (1994)：时间块 bootstrap 的依据。

    共 32 篇。
  - §7.3：所有者问"为什么文献需要核实"，未在两种做法中选择。执行时采用：
    - 元数据（标题、作者、期刊、卷期、页码、出版年）一律以 DOI 登记机构 Crossref 的记录为准，32 篇已全部核实；
    - 结论（文中效应）只有在对照全文、注明页码 / 表号之后才标为已核实，标记人写入 `claims_verified_by`，所有者可以抽查或撤销；
    - 目前 32 篇的结论均未核实。
  - §7.4：预注册**不要求**引用文献（所有者决定）；有文献依据时可以引用。
  - §7.5：第 1、2 期已连续实施。
- 台账：CHG-2026-11-014。

## 执行记录（2026-11-04）

| 期 | 结果 |
|---|---|
| 1 | 登记 `docs/research/literature/registry.jsonl`（32 篇，13 个主题）。元数据来自 Crossref：先按标题检索，再按 DOI 取出版年；Crossref 没有印刷日期的，保留其在线年份并另存 `year_online`。读取校验 `layer7_evolution/research/literature_registry.py`：每条 `sigforge_refs` 必须能对应到修订 / 撤回单元、确认性检验登记、已声明的探索批次或仓库文件。测试 `tests/test_literature_registry.py`，15 项 |
| 2 | 只读接口 `GET /api/research/literature`、`GET /api/research/literature/{paper_id}`（`tests/test_bridge_research.py` 新增 2 项）；研究工作台子页"量化核心论文库"（路由 `#/research/literature`，`frontend/src/components/LiteratureLibraryView.tsx`，纯函数 `frontend/src/utils/literature.ts`，vitest 4 项）；golden `api_routes.json` +2 条，`frontend/openapi.json` 与生成类型已同步 |
| 未做 | 笔记（第 3 期，随新假设设计补写）；结论核实 |
