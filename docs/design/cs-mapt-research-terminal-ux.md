# SigForge 策略研究终端 UI/UX 与交互架构专项重构设计文档

> **文档状态**：`PHASE_U3_IMPLEMENTED_AND_VERIFIED`（Phase U1 现状核查 + Phase U2 高保真设计 + **Phase U3 正式工程实施、全量单测、治理检查及四分辨率真机浏览器验收已完成**）  
> **核验基线**：`D:\SigForge` · 分支 `main` · HEAD `3c5eaea84b52d09f6a9e1769f816ace49d8194b1` · 核查日期 `2026-12-23`  
> **设计定位**：**Professional Quantitative Research Terminal × Scientific Experiment Workbench × SigForge Hallmark v2.0.0 Light Grid**  
> **可交互高保真原型**：[cs-mapt-research-terminal-prototype.html](prototypes/cs-mapt-research-terminal-prototype.html)（独立静态设计原型，不替换正式业务代码，不触碰运行中服务）  
> **保护红线**：全程 `Research Only`；零改动 Frozen Zone、Evidence Freeze（`FREEZE-2026-11-05`）、`S1`/`S2`/`S4`、大背离 `divergence_reversal`、Phase 2–5 已关闭合同、23 份 SHA256 锁定文件、历史证据与确认性 Holdout（`>= 2026-12-01 UTC`）及 `P5_FAIL_CLOSED`。不重新开发后端策略算法，不擅自篡改因子定义或默认参数。

---

## 目录

1. [Phase U1：现状核查与设计诊断](#1-phase-u1现状核查与设计诊断)
2. [Phase U1 专项：F1–F8 因子与参数语义一致性核验（根因登记表）](#2-phase-u1-专项f1f8-因子与参数语义一致性核验根因登记表)
3. [Phase U2：新版信息架构与交互流程](#3-phase-u2新版信息架构与交互流程)
4. [Phase U2：六大核心界面详细设计规范](#4-phase-u2六大核心界面详细设计规范)
5. [响应式布局与视觉动效规范（Hallmark v2.0.0 Light Grid）](#5-响应式布局与视觉动效规范hallmark-v200-light-grid)
6. [Phase U3 工程实施蓝图：组件复用、受影响文件与验收标准](#6-phase-u3-工程实施蓝图组件复用受影响文件与验收标准)

---

## 1. Phase U1：现状核查与设计诊断

结合对 `DESIGN.md`、`PRODUCT.md`、`docs/ROADMAP.md`、`docs/design/cs-mapt-strategy-workbench.md`、前端源码（`CsMaptStrategyHub.tsx`、`CsMaptStrategyWorkbench.tsx`、`CsMaptCharts.tsx`、`ResearchScopeWorkbench.tsx`、`StrategyResearchView.tsx`）与后端 Schema/Runner 源码的逐行核查，以及在 `1440×900` 桌面端浏览器对 `http://localhost:3000/#/models/backtests` 实景页面的完整巡检，归纳出以下 7 类核心 UI/UX 与工程呈现问题。

### 1.1 运行时环境观察（只读事实）

- 本机 `:8000` `SigForgeService` 当前仍保持 2026-12-22 之前的常驻进程（详见 `docs/ROADMAP.md` §M2：“`:8000` `SigForgeService` 维持原态待所有者提权重启加载新版”），因此实景浏览器访问 `/api/research/cs-mapt/workbench/*` 均返回 `404 Not Found`，导致：
  - 总览页出现红色 `Not Found` 报错条，KPI 读数条退化为 `--`；
  - 三套工作台标题出现悬空圆点（`CS-MAPT-CS ·`、`CS-MAPT-INTRA ·`、`CS-MAPT-EVT ·`），Tab 1–3（原理与公式 / 参数与版本 / 数据与审批）渲染为完全空白白屏；
  - 独立 Node 探索服务未挂载时，`#/models/backtests/divergence_reversal` 折叠访谈与经典研究工具箱中的 `/api/strategy-builder/*` 返回 `503 Service Unavailable`。
- **设计启示**：Phase U3 必须强化 Schema/Catalog 不可用时的**结构化降级与诊断空态**（禁止悬空符号与白屏空白区），同时严格遵守未经许可不重启本机服务的治理要求。

### 1.2 信息架构、空间利用率与布局缺陷诊断

| 诊断维度 | 现行实现实测事实（源码与浏览器实景） | 对量化研究效率的直接伤害 |
|---|---|---|
| **有效画布宽度受限** | 外层 `App.tsx` 使用 `--page-gutter: clamp(24px, 7.5vw, 112px)`，`1440×900` 视口下 `<main>` 仅宽 `1076px`，两侧留白占约 `25%`；工作台内容又嵌套一层 `sf-panel` (`28px` 内边距)，有效内容宽仅约 `1020px`。 | 三栏工作台与多因子矩阵在 `1366/1440` 桌面端横向局促，卡片被迫纵向拉长。 |
| **超长参数表单 + 右侧大面积闲置空白** | `CsMaptStrategyWorkbench.tsx:713` 使用 `xl:grid-cols-[1fr_360px]`，左侧将 `34–40` 项参数按 2 列独立边框大卡片（`p-3 border`）堆叠，表单总高约 `3,200–4,400px`；**第 903 行注释写着 `Sticky validation sidebar`，但实际缺少 `sticky top-*` 样式**，右侧栏停在顶部约 `460px` 处，下方产生 `3,000px+` 连续空洞。 | 调参时必须频繁上下往返滚动，无法边调参边看合法性、成本与试次预算，右侧 360px 轨道利用率不足 15%。 |
| **文档阅读式 6-Tab 割裂高频工作流** | 进入任一 CS-MAPT 工作台默认落在 `1. 原理与公式`（静态文档 + 全表 34–40 行数据依赖表），用户完成一次“改参数 → 检查数据/授权 → 提交审批 → 看日志 → 看结果”需在 6 个独立 Tab 间往返切换 `5–6` 次、滚动 `8–12` 屏。 | 违反“研究终端”效率原则；低频的静态原理说明占据默认首屏，高频的参数编辑、校验与提交被拆散到 Tab 2 与 Tab 3。 |
| **总览页卡片过重且视觉错位** | `CsMaptStrategyHub.tsx` 将 4 个策略渲染为 `530px` 宽、文字密集的 2×2 大卡片；第 4 卡 `CS-MAPT-EVT` 因徽章 `L1_RISK_CALIBRATION / L2 / L3` 过长被迫折行，导致第二行卡片比第一行高出 `26px`（`275.4px` vs `249.4px`）；顶部读数条在账户栏变宽时折成 2×2 网格。 | 扫描成本高，难以同屏横向对比 4 个策略的数据、授权、证据与定位关系。 |
| **原始技术枚举、路由与变量名直接暴露** | 界面直接打印：`RETAINED`、`L2_READY_L3_BLOCKED`、`L1_CALIB_READY_L2_READY_L3_BLOCKED`、`EXECUTED_NO_BY_FDR_SUPPORT`、`NOT_EXECUTED_BLOCKED_MISSING_FIXED_L2_CONTRACT`、`#/models/backtests/CS-MAPT-CS`、`cs_mapt_workbench_l2_owner.json`、`grp.toUpperCase()` (`TAIL_RISK`, `VOLUME_PROFILE`, `BOCPD`)、每个参数卡片重复显示 `p.id` 与绿色 `可编辑` 徽章（同屏出现 32–36 次）、结果页直接用 `<pre>` 倾倒 `JSON.stringify(diagnostics)` 与 `JSON.stringify(dual_ledger)`。 | 严重呈现“后台管理 / 调试工具”观感，噪声掩盖真正需要警觉的阻塞与异常提示。 |
| **跨策略误渲染与路由边界缺陷** | ① Tab 6 在 `CS-MAPT-CS` 和 `CS-MAPT-INTRA` 中也渲染 EVT 专属的「双 Alpha 融合贡献归因」卡片；② 路由大小写敏感（`#/models/backtests/cs-mapt-cs` 静默退回经典工具箱）；③ `#/models/backtests?view=history` 查询串被 `useHashRoute` 清洗丢失；④ 大背离页 3 项读数在 2 列网格中将 `在册 3` 孤立在第二行。 | 破坏策略心智模型与链接直达可靠性。 |
| **结果与迭代闭环断裂** | 结果页缺少“从历史实验一键载入原配置并克隆为新草案”的操作闭环（`i18n` 中定义了 `cloneParams: '载入参数'`，但 `CsMaptStrategyWorkbench.tsx` 并未实现该按钮）；图表无十字准线、无区间缩放、无成本/资金费结构化拆解。 | 研究者看完回测结果后无法顺滑发起下一轮对照调参。 |

### 1.3 完成一次研究回测的操作路径对比

| 指标 | 现行实现（6-Tab 文档式） | 重构目标（三栏研究终端） |
|---|---|---|
| 进入策略直达参数配置 | 2 次点击（进策略默认看文档 → 切 Tab 2） | **1 次点击**（总览直达配置画布） |
| 修改 3 个参数并核验合法性/成本/试次 | 上下滚动 4–6 屏 + 滚回顶部看右侧校验 | **0 跨页切换**（左栏秒切分组 + 右栏 Sticky 实时联动） |
| 从调参到提交审批 | 切 Tab 3 → 滚过 17 项绑定/授权/网格 → 填步骤 A/B | **右栏常驻主按钮一键拉起审批抽屉**（完整保留双确认与全 64 位 SHA256） |
| 看完结果克隆参数开下一轮 | 需手动抄录参数或翻 JSON | **1 次点击「载入配置并克隆为新草案」** |

---

## 2. Phase U1 专项：F1–F8 因子与参数语义一致性核验（根因登记表）

按任务要求，对 **F1–F8 因子定义**、**风险参数范围**、**资金与风险配比**、**截面多空选币阈值**、**授权预算表达** 及 **数据就绪状态** 开展源码级交叉审计。以下所有冲突均仅登记根因与前端忠实披露策略，**严禁擅自改动后端策略算法以迁就页面文案**。

### 2.1 重大发现 `SEM-01`：F1–F8 因子在原版锁定规格与工作台参数化实现之间存在 6/8 语义漂移

对照原版锁定实现 [multiscale.py](../../src/sigforge/layer2_factor/multiscale.py#L35-L456)（`VERSION = "multiscale_hourly/4"`，亦为归档实验 `L1-20261221-01` 所测口径）与工作台参数化实现 [cs_mapt_workbench_schema.py](../../src/sigforge/layer7_evolution/research/cs_mapt_workbench_schema.py#L273-L280) / [cs_mapt_cs_runner.py](../../src/sigforge/layer7_evolution/research/cs_mapt_cs_runner.py#L117-L171)：

| 因子编号 | 原版锁定算法 `multiscale_hourly/4`（`L1-20261221-01` 真实测量口径） | 工作台参数化实现 `cs_mapt_cs_runner/v1`（当前 Schema 与前端展示） | 是否漂移 | 根因与风险说明 |
|---|---|---|---|---|
| **F1** | `mean(Z(M_24h), Z(M_72h), Z(M_120h))`（三尺度波动率调整动量均秩，最长 5d） | `ln(P_t / P_{t-L1}) / (σ · √L1)`（单窗口，默认 `L1 = 60d`） | **局部漂移（窗口从 1–5d 变为 60d）** | 均属波动率调整动量，但信号半衰期差一个数量级；原版 L1 结论（168h IC `+0.0650`）测的是 24/72/120h。 |
| **F2** | `Z(M_24h(T) - M_24h(T-24h))`（24h 动量加速度） | `ln(P_{t-skip} / P_{t-L1})`（跳期动量，默认 60d 跳 7d） | **完全漂移** | 经济含义完全不同（短期加速度 vs 中期剔除反转）。 |
| **F3** | 60D 滞后 OLS 因果残差动量（`residual_7d`, `residual_30d`） | `ln(P_t / P_{t-L3})`（14d 短期价格动量） | **编号错位 / 完全漂移** | 原版 F3 被挪至参数化版 F5，现 F3 变为简单短期收益。 |
| **F4** | 板块 Leave-one-out 相对动量（`MISSING_CLASSIFICATION` 阻塞） | 板块中性动量（`BLOCKED_MISSING_PIT_CLASSIFICATION` 阻塞） | 一致（均阻塞） | 无语义冲突。 |
| **F5** | `mean(Z(M_720h), Z(M_2160h))`（30d / 90d 慢速趋势背景） | 30d 因果 BTC OLS 残差动量（`Σ(r_i - β r_BTC)`） | **编号错位 / 完全漂移** | 原版 F5（慢速趋势）在参数化版中消失；现 F5 实为原版 F3 变体（且由日封存 60d 改为小时 30d OLS）。 |
| **F6** | `mean_{4h,24h}[((2V_buy/V)-1) · (V / median_20(V))]`（Taker 买卖失衡 × RVOL，纯流量无价格项） | `ln(P_t / P_{t-L3}) · ln(1 + RVOL)`（成交量加权价格动量） | **明显漂移** | 参数化版引入价格动量项，不再是纯参与度确认特征。 |
| **F7** | `mean_{24h,72h}[sign(M_h) · |ΔP| / Σ|ΔP_j|]`（**有符号路径效率比**） | `((2V_buy - V)/V) · ln(P_t / P_{t-h})`（**分钟 CVD 代理量价动量**） | **严重归因错误** | **根因警报**：`cs_mapt_workbench_schema.py:279` 与 `CS_R04` 将原版 `L1-20261221-01` 中 `F1` 与 `F7` 的高度共线（`Spearman=+0.869, VIF=11.38/13.14`）直接标在了「分钟 CVD 代理量价动量」上，但 L1 实测产生 `+0.869` 共线的是**有符号效率比**，不是分钟 CVD！ |
| **F8** | `|ln((σ_24h+ε)/(σ_168h+ε))|`（纯无符号波动率状态漂移） | `-(σ_short / σ_long) - 10 · Σfunding`（负波动比叠加资金费） | **明显漂移** | 混入资金费率项且变为有符号方向打分。 |

- **Phase U2/U3 处置规范（不改算法，显式版本化隔离）**：
  1. 在 `CS-MAPT-CS` 因子实验室顶部与逐行明确标注当前运行口径为 **`参数化因子集 (cs_mapt_cs_runner/v1)`**；
  2. 右侧归档 L1 统计列（IC / RankIC / VIF）显式标注 **`归档 L1-20261221-01 (multiscale_hourly/4 原版口径)`**，对存在定义差异的 `F2/F3/F5/F6/F7/F8` 附带「与原版 L1 口径不同」标签与悬停/展开原版公式对照，彻底消除错误归因；
  3. 当同时勾选 `F1` 与 `F7` 时，共线警示文案精准说明：“`r=+0.869` 源于原版 `multiscale_hourly/4` 的 F1 与路径效率比 F7；参数化版 F7 为分钟 CVD 代理，需先在 L1 口径核验独立增量”；
  4. **待所有者决策项（非 UI 越权修改）**：是否在后续独立算法单中统一因子编号或为参数化版赋予 `PF1–PF8` 独立编号，本设计保持后端代码零改动。

### 2.2 其余 5 项关键语义与边界核验清单

| 编号 | 核验领域 | 源码精确位置 | 发现的语义矛盾 / 根因 | Phase U2/U3 前端与设计处置 |
|---|---|---|---|---|
| **SEM-02** | **截面多空选币与滞回阈值重叠** | `cs_mapt_workbench_schema.py:375,384` vs `cross_sectional_momentum.py:187-189` vs `cs_mapt_cs_runner.py:245-252` | 原版锁定引擎默认 `q_in=0.20, q_keep=0.35` 且硬校验 `2 * ceil(q_keep * N) <= N`。工作台 Schema 将 `q_keep` 默认设为 `0.50`、上限放宽至 **`0.65`**；在 `LS` 模式下若 `q_keep > 0.50`（或奇数 `N` 下 `q_keep=0.50`），多头保留带与空头保留带发生重叠，且 `if in_long ... elif in_short` 会令多头静默覆盖空头。 | 保留现有合法范围不改后端校验；在前端新增 **滞回带可视化标尺（Hysteresis Band Meter）**，当 `LS` 模式下 `2 * ceil(q_keep * N) > N` 时即时给出琥珀重叠警示并提示原版基准 `0.20 / 0.35`。 |
| **SEM-03** | **EVT 资金/名义配比 vs 风险预算配比混用** | `cs_mapt_workbench_schema.py:917-918` vs `cs_mapt_evt_runner.py:497,505` | 参数 `evt.fusion.cs_risk_share` 中文名写为“CS 袖套**风险预算**占比”，但后端实际执行 `cs_w = w * cs_share` 与 `intra_w = w * (1 - cs_share)`——本质是**目标名义权重 / 资金配比线性缩放**，并非按波动率或 ES 倒数分配的风险平价预算。 | 在 `CS-MAPT-EVT` 融合画布中强制三元分离展示：① **袖套名义权重配比**（标注 `cs_risk_share` 线性缩放语义）；② **组合联合 ES 风险预算**（`B_ES=3.0%`、单币 ES `≤1.0%`）；③ **共享账户杠杆与持仓上限**（`≤8 标的`、`≤1.0x`）。 |
| **SEM-04** | **授权未签发时的歧义 `0/30` 与误导性「可执行」** | `cs_mapt_workbench_auth.py:235-237`、`cs_mapt_workbench_schema.py:1691`、`CsMaptStrategyHub.tsx:150`、`CsMaptStrategyWorkbench.tsx:594` | ① 未签发授权清单时，后端返回 `max_trials=30, used_trials=0, remaining_trials=0`，总览显示 `0 / 30` 易被误读为“30 次试次已耗尽”；② `validate_strategy_params` 计算 `executable = (len(errors)==0 and len(blockers)==0)` 未计入授权有效状态，前端却将其渲染为绿色 **`可执行（待审批）`**，误导用户以为可以直接发起回测。 | ① 总览与控制台将试次预算明确拆分为四项：**计划额度 (30) / 有效授权额度 (0) / 已消耗 (0) / 当前可用 (0)**；② 控制台将「参数合法」「数据就绪」「所有者授权」拆为三个独立状态行，未签发授权时主按钮禁用并明确展示阻断原因，绝不显示绿色“可执行”。 |
| **SEM-05** | **EVT 默认模式与高级模块状态混淆** | `cs_mapt_workbench_schema.py:911,1231` | `CS-MAPT-EVT` 默认 `L1_RISK_CALIBRATION`，但切换到 `L2` 时 `enable_dual_alpha_fusion=True` 而 `enable_evt_sizing / enable_probability_gate / enable_regime_switch / enable_kelly` 全为 `False`，页面未区分“基础双 Alpha 净额融合”与“完整 EVT+概率融合”，易被误解为完整融合策略。 | 在 `CS-MAPT-EVT` 顶部显式提供模式区分标签：**L1 风险校准** / **L2 基础双 Alpha 融合（高级风控默认关闭）** / **L2 受控消融实验** / **L3 阻塞**，并在控制台与结果页持续披露实际激活模块清单。 |
| **SEM-06** | **数据就绪硬编码与风险边界核验** | `cs_mapt_workbench_service.py:152`、`cs_mapt_workbench_schema.py:442,682,808,817` | ① 风险硬边界核验**通过**：`risk.max_gross_leverage <= 1.0x`、`risk.max_intra ∈ [1, 3]`、`evt.tail.single_symbol_es_budget <= 0.01`、`evt.tail.max_leverage_cap <= 1.0x`、`window.end_utc < 2026-12-01`、`evt.tail.window >= 3000` 均与后端执行器及 `tail_risk.evt_notional_cap` 精确一致（`GAP-01`–`GAP-06` 已在后端收敛）。② 但 `workbench_catalog` 中 `data_status` 为硬编码字符串（`"L2_READY_L3_BLOCKED"`），未做本地文件存在性探针。 | 前端映射为清晰中文业务语义（如 `L2 本地探索就绪 · L3 外部证据阻塞`），并将本地数据覆盖率与 17 项 L3 绑定状态分别呈现；后续如需后端实时探针可单独在服务层增强。 |

---

## 3. Phase U2：新版信息架构与交互流程

### 3.1 总体信息架构（保留全部现有路由与 6 区能力）

不改变全局顶栏（`SigForge Alpha OS` 状态行 + 主导航 + 安全状态 + `Kill Switch`）及二级导航（`策略构建与回测` / `组合孵化`）。重构仅作用于 `#/models/backtests` 内部空间：

```text
#/models/backtests (策略构建与研究总览 · Asset Matrix)
├── 顶栏读数条：4 策略资产 | 统一 L2 授权状态 | 四维试次预算 | L3 绑定 (0/17) | Holdout 隔离线
├── 策略资产矩阵（紧凑表格，零虚构收益图）+ 四策略真实架构关系 SVG 图
├── 快捷入口：经典研究工具箱 (NL / 周频 / 序列 / 波浪) · 授权签发抽屉 · 折叠技术/审计详情
│
├── #/models/backtests/divergence_reversal   [100% 完整保留，零退化，仅修复 3 项读数孤行与大小写]
│
└── #/models/backtests/{CS-MAPT-CS | CS-MAPT-INTRA | CS-MAPT-EVT}  [统一三栏式研究终端壳层，路由不区分大小写]
    ├── 顶部策略条：返回总览 · 策略标题 · 研究层级分段切换 (L1/L2/L3) · 预设切换 · 恢复默认
    ├── 主视图标签（将原 6-Tab 重组为 4 个高频任务视图 + 2 个按需抽屉，零功能删减）：
    │   ├── [默认] 视图 A · 策略配置工作台（三栏布局：左 Sticky 分组导航 + 中专属画布 + 右 Sticky 控制台）
    │   ├── 视图 B · 回测结果与多维归因（L1 统计 / 1h EVT 校准 / L2 双图与交易明细 / 专业空态 + 一键克隆）
    │   ├── 视图 C · 敏感性分析与实验对比（≤9 点 2D 热力图 + 2–4 实验同口径横评 + EVT 融合归因仅 EVT 显示）
    │   └── 视图 D · 研究原理与归档证据（公式与参数跳转 + 数据依赖矩阵 + 只读历史实证）
    └── 右栏常驻/按需抽屉（完整保留原 Tab 3 审批与 Tab 4 任务日志能力）：
        ├── 所有者双确认审批抽屉（步骤 A 固化提案 + 步骤 B record_id/身份/全 64 位 SHA256/声明双确认）
        ├── 实验任务队列与实时心跳日志抽屉（支持边看配置/结果边盯任务进度）
        └── 草案版本历史与参数 Diff 抽屉（0 试次版本保存与 vA vs vB 差异对照）
```

### 3.2 六区能力 100% 映射核对表（零功能删减）

| 原 6 区工作台模块 | 新版承载位置 | 体验升级要点 |
|---|---|---|
| `1. 原理与公式` | 主视图 D「研究原理与公式」+ 因子/信号链内嵌公式摘要 | 不再霸占默认首屏；关键公式与参数内联，点参数直达定位。 |
| `2. 参数与版本` | **默认首屏** 视图 A 三栏工作台 + 草案 Diff 抽屉 | 紧凑矩阵替代 34–40 张大卡片，左 Sticky 分组导航 + 右 Sticky 控制台消除空白。 |
| `3. 数据与审批` | 右栏 Sticky 实时控制台 + 双确认审批抽屉 + 敏感性网格配置 | 审批不再要求跨 Tab 翻找；完整保留 HMAC 授权、全 64 位 SHA256 与双确认。 |
| `4. 任务与日志` | 顶栏任务状态胶囊 + 滑出式任务队列与实时日志抽屉 | 运行中可在任意视图查看实时心跳与日志尾部，支持勾选加入对比篮。 |
| `5. 结果与归因` | 主视图 B「回测结果与归因」 | 严格分离 L1 / EVT 校准 / L2 经济 / 空态；补齐「载入配置并克隆为新草案」闭环。 |
| `6. 敏感性与对比` | 主视图 C「敏感性与实验对比」 | 新增单点详情与克隆、同口径自动校验、差异参数过滤；EVT 融合图仅在 EVT 显示。 |

---

## 4. Phase U2：六大核心界面详细设计规范

以下六大高保真视图均已在独立交互原型 [cs-mapt-research-terminal-prototype.html](prototypes/cs-mapt-research-terminal-prototype.html) 中实现并完成 `1440×900` 真实浏览器渲染截图验视（截图归档于 `docs/design/assets/research-terminal/`）。

### 4.1 效果图 1：四策略研究总览（`?view=hub`）

![效果图 1：四策略研究总览（1440×900）](assets/research-terminal/01-four-strategy-hub.png)

- **布局结构**：顶部 `ScreenHead` + 5 栏水平读数条（4 策略资产 / 统一 L2 授权 / 四维试次预算 / L3 外部绑定 `0/17` / Holdout 隔离线）→ 下方采用 `1.7fr : 1fr` 双栏非对称网格：
  - **左栏（策略资产矩阵表）**：4 行紧凑表格呈现 `divergence_reversal`、`CS-MAPT-CS`、`CS-MAPT-INTRA`、`CS-MAPT-EVT`，每行明确分离「周期定位」「数据与授权」「归档实证结论」「快捷入口（进入工作台 / 归档证据）」，彻底消除 4 张臃肿文字卡片与折行高度错位。
  - **右栏（策略层级与隔离关系 SVG 图）**：清晰区分独立保留策略 `divergence_reversal` 与 CS-MAPT 三层汇聚架构（`CS + INTRA → DualAlphaCoordinator + 1h EWMA-EVT-GPD → EVT`），显式标明默认关闭的消融/阻塞模块。
- **底部按需折叠**：将原始配置文件路径、17 项绑定枚举、分钟/结算审计指纹收纳至默认折叠的「技术与历史审计详情」中。

### 4.2 效果图 2：CS-MAPT-CS 三栏式因子配置工作台（`?view=cs`）

![效果图 2：CS-MAPT-CS 三栏式因子配置工作台（1440×900）](assets/research-terminal/02-cs-mapt-cs-factor-lab.png)

- **左栏（188px Sticky 导航）**：参数检索框 +「基础模式 / 全部高级」切换 +「仅看已改 (N)」过滤 + 6 个业务分组锚点 + 草案版本摘要。
- **中栏（CS 专属多因子实验室 + 紧凑参数矩阵）**：
  - 顶部显式标注 `cs_mapt_cs_runner/v1` 与 `L1-20261221-01 (multiscale_hourly/4)` 口径差异条；
  - 实时联动的归一化权重堆叠分布条 +「归一化至 100%」「等权重置」按钮；
  - 紧凑 8 因子矩阵表（启停、中文业务名、角色标签、公式摘要、权重输入、实时归一占比、真实归档 168h IC/RankIC/VIF、行内「展开」调节 `L_F1/L_skip/L_F3/L_β/L_rvol/S_CVD/L_F8` 周期参数）；
  - 勾选 `F1 + F7` 即时弹出共线警示；`F4` 永久锁定并标注「缺 PIT 板块分类快照」；
  - 截面选币组内嵌 **滞回带可视化标尺（Hysteresis Band Meter）**，动态随 `q_in` / `q_keep` 变化，并在 `q_keep > 0.50` 时触发重叠警示；
  - 全部参数采用紧凑发丝线矩阵行，彻底取消每行重复的绿色“可编辑”徽章。
- **右栏（316px Sticky 固定回测控制台）**：实时同步策略、窗口、资产池、因子权重摘要、双边成本、参数校验、数据资格、**所有者授权态（未签发）**及四维试次预算，底部提供审批主按钮、保存草案次按钮与折叠式 64 位 `spec_sha256` 技术详情。

### 4.3 效果图 3：CS-MAPT-INTRA 多周期与结构工作台（`?view=intra`）

![效果图 3：CS-MAPT-INTRA 多周期与结构工作台（1440×900）](assets/research-terminal/03-cs-mapt-intra-multiclock.png)

- **顶部模型臂分段切换**：`TSMOM (4h 趋势)` / `CSMOM (1h 动量)` / `STRUCTURE (15m 结构)`，切换时实时灰化不适用时钟与结构画布，并同步右栏主执行时钟。
- **4h → 1h → 15m 因果信号链交互条**：3 张串联阶段卡直观呈现过滤逻辑（4h 方向滤网 → 1h 截面 Top 30%/50% → 15m 价值区突破与回踩），点击任意阶段可高亮对应参数组。
- **因果波浪状态机 SVG 图（显式 `原理结构示意 · 非真实行情` Iris 隔离标签）**：动态展示 `IDLE → IMPULSE → PULLBACK → SIGNAL` 及作废优先回环，修改 `VA%`、`R 倍数`、`止损 ATR 缓冲`、`最大回撤深度` 或 `止盈模式 (FIXED_2R / STRUCTURE / ATR_TRAIL)` 时，图中标注数值实时联动刷新。
- **紧凑参数组**：`APPROX_VP`（披露 1m 典型价近似）vs `TRADE_VP`（数据阻塞）、虚拟单连败过滤（默认关闭）、并发持仓硬限 `1..3` 与单笔/日内/总回撤风险预算。

### 4.4 效果图 4：CS-MAPT-EVT 双 Alpha 融合与风险工作台（`?view=evt`）

![效果图 4：CS-MAPT-EVT 双 Alpha 融合与风险工作台（1440×900）](assets/research-terminal/04-cs-mapt-evt-fusion-risk.png)

- **四态诚实模式切换**：`L1 风险校准 (1h EVT)` / `L2 基础双 Alpha 融合` / `L2 高级风险消融` / `L3 正式回放 · 阻塞`，页面顶部持续提示当前基础融合是否关闭了 EVT 限仓与概率门禁。
- **双 Alpha 策略引用与名义配比画布**：支持选择固定 CS 预设与固定 INTRA 预设，交互滑块调整 `20%–80%` 配比并实时联动双色条与右栏控制台，**显式将 ① 袖套名义权重配比、② 组合联合 ES 风险预算 (`3.0%`, 单币 `≤1.0%`)、③ 共享账户并发与杠杆 (`≤8 标的`, `≤1.0x`) 独立分栏呈现**。
- **1h EWMA-EVT-GPD 配置与真实归档诊断并排**：左侧配置 `α / q_u / λ / W_GPD ≥ 3000h / 4h & 12h 情景`（默认禁用 `≥24h` 递归 FHS），右侧直接展示 `EV-20261221-01`（4,995h OOS）真实校准诊断（拟合率 `100.0%`、20/20 优于 R02、空头 Christoffersen 聚集局限）。
- **模块资格门禁表**：明确区分消融可选（EVT 限仓、NIG-BOCPD 统一先验）与硬阻塞（概率净期望门禁、分形 Kelly）的具体阻塞码与解锁条件。

### 4.5 效果图 5：回测结果与多维归因分析页（`?view=results`）

![效果图 5：回测结果与多维归因分析页（真实 L1 统计视图，1440×900）](assets/research-terminal/05-results-attribution.png)

按真值类型提供四种严格隔离的呈现形态，并在右上角常驻 **「载入配置并克隆为新草案」** 迭代闭环按钮：
1. **L1 因子统计视图（真实归档 `L1-20261221-01`）**：Iris 隔离横幅声明无经济净值 → 5 项统计读数条（`0/8 BY-FDR`、`F1 +0.0650`、`F1–F7 +0.869`、`328 d`、`8 试次`）→ 24h/72h/168h 因子 IC 衰减折线图 + 完整 RankIC / BY-FDR p / 单调性 / VIF 对照表。
2. **1h EVT 风险校准视图（真实归档 `EV-20261221-01`）**：4 组 `(α × side)` R00/R02/R03 FZ0、Kupiec、Christoffersen 与 `ξ` 矩阵 + 4h/12h/24h/168h 多期限非重叠退化对照表。
3. **L2 经济回测视图**：顶部核心绩效读数条 + 中部双图联动画布（净值 vs 等权基准 + 水下回撤，支持区间缩放与十字准线联动；真实数据缺失时仅保留空槽绝不伪造曲线）+ 下方结构化 Tab（成本与观测/代理资金费审计、策略专属归因/INTRA K 线价值区回放/EVT 双账本守恒、可筛选导出 CSV 的交易明细表）。
4. **专业空态**：当策略 L2 试次为 0 时呈现克制、诚实的引导空态，直达策略配置或已归档 L1 证据。

### 4.6 效果图 6：敏感性分析与多实验同口径对比页（`?view=compare`）

![效果图 6：敏感性分析与多实验同口径对比页（1440×900）](assets/research-terminal/06-sensitivity-compare.png)

- **上半区（1D/2D 有限敏感性热力图，≤ 9 点）**：矩阵单元格采用 Light Grid 语义浅底色阶，点击任意单元格在右侧详情区呈现完整指标并支持 **「载入该点参数为新草案」**；无网格数据时展示空态并一键直达右栏网格配置。
- **下半区（2–4 实验同口径横评）**：
  - 顶部同口径校核状态条（检测研究层级、样本窗、资产池与成本口径是否一致，不一致时高亮警示且禁止叠加净值）；
  - 支持 **「仅显示差异参数」** 开关，快速聚焦配置变化与结果差异；
  - `CS-MAPT-EVT` 专属的「纯 CS vs 纯 INTRA vs 同步共享账户融合」贡献对照区仅在 EVT 策略上下文渲染。

---

## 5. 响应式布局与视觉动效规范（Hallmark v2.0.0 Light Grid）

### 5.1 视觉系统继承与约束

- **色彩 Token**：严格复用 `frontend/src/index.css`（`#FAFAFA` 页底、`#FFFFFF` 白面、`rgb(20 20 20 / 0.04)` `sf-well`、`#E5E7EB`/`#D4D4D4` 1px 发丝线、`#8A8A8A` 控件边线、`#0462D3` Tide 唯一主色、`#4E41BB` Iris 研究态隔离、`#0D7A50` 上涨/通过、`#C22C44` 下跌/阻塞、`#9A5C0A` 警示/待定）。
- **字体层级**：`Newsreader`（标题与展示数字）、`Source Serif 4 + Noto Serif SC`（正文、表格、标签、表单、按钮，全站 `lining-nums tabular-nums`）、`JetBrains Mono`（技术标识、SHA、公式、状态行）；最小字号 `12px`。
- **几何边界**：大容器、面板、表格、抽屉一律 `0px` 直角；按钮/输入框 `4px`；Tag `3px`。严禁卡片套卡片、厚重阴影、彩色渐变、玻璃拟态与装饰性圆点/Emoji。
- **每屏唯一主按钮**：工作台内仅右栏控制台的「审批与提交研究回测」为 `#0462D3` 实底主按钮，其余操作为次级描边或浅蓝 `sf-btn-action`。

### 5.2 多桌面尺寸响应式轨道规范

| 屏幕断点 | 外层页边距与有效宽度 | 三栏工作台列宽分配 | 交互降级策略 |
|---|---|---|---|
| **2560×1440 / 1920×1080** | 容器居中锁 `max-width: 1480px`，有效宽 `1432px` | `216px (左 Sticky) + minmax(0, 1fr) (中 ~852px) + 324px (右 Sticky)` | 两侧留白自然延展，内容列宽与表格排版稳定不失真。 |
| **1440×900（主力设计基准）** | 工作台路由适度收窄页边距至 `clamp(16px, 3vw, 48px)`，有效宽约 `1344px` | `204px (左 Sticky) + minmax(0, 1fr) (中 ~784px) + 316px (右 Sticky)` | 首屏完整容纳顶栏、策略条、因子权重条及前 6–7 个因子行，零横向滚动。 |
| **1366×768（笔记本基准）** | 有效宽约 `1286px` | `184px (左 Sticky) + minmax(0, 1fr) (中 ~746px) + 292px (右 Sticky)` | 紧凑行高与窄输入框，确保 `scrollWidth <= innerWidth`，文字保持 `≥12px`。 |
| **< 1120px（窄屏 / 分屏）** | 单列流式布局 | 中栏全宽；左分组导航折叠为顶部横向锚点条，右控制台收起为底部固定汇总条 + 抽屉 | 保持零溢出，核心保存/提交操作随时可达。 |

### 5.3 克制的真实数据驱动动效

- 仅允许对 `transform`、`opacity`、`color`、`background-color`、`border-color` 做 `120–200ms cubic-bezier(0.22, 1, 0.36, 1)` 过渡，严格遵守 `prefers-reduced-motion: reduce`。
- **允许的真实动态联动**：因子权重修改实时刷新堆叠分布条与右栏摘要；`q_in`/`q_keep` 实时联动滞回带标尺；INTRA 参数实时联动因果状态机标注；EVT 滑块实时联动双袖套配比条；任务运行态实时拉取真实心跳日志；结果图表十字准线与双图联动。
- **严禁**：虚构行情动画、伪造进度条、呼吸装饰光效、无意义循环动画。

---

## 6. Phase U3 工程实施蓝图：组件复用、受影响文件与验收标准

> **停靠说明**：本节为获得所有者确认后的 Phase U3 工程落地方案，**当前尚未修改任何正式前端或后端代码**。

### 6.1 现有前端组件与 API 复用策略

- **100% 复用后端 13 条 REST 接口与 109 项真实 Schema**：不新建并行接口，直接复用 `frontend/src/api/csMaptWorkbench.ts` 全部方法与类型定义。
- **复用全局 UI 原语**：`Panel` / `ScreenHead` / `Readout` / `Tag` / `SubNav` / `chartPalette.ts` / `lightweight-charts`（用于真实 INTRA K 线与价值区叠层回放）。
- **零退化保护**：`StrategyResearchView.tsx`、`IntradaySpecSection.tsx`、`GianlucaWaveConfigPanel.tsx`、`Header.tsx`、`App.tsx` 全局导航与 Kill Switch 逻辑保持原样；仅在 `ResearchScopeWorkbench.tsx` 修复路由大小写归一化（`CS-MAPT-CS` / `cs-mapt-cs` 均命中）与 `?view=history` 兼容。

### 6.2 Phase U3 受影响文件清单（严格限定前端与设计文档）

| 文件路径 | 变更类型 | 变更职责与独立回滚单位 |
|---|---|---|
| `frontend/src/components/research/cs-mapt/CsMaptStrategyHub.tsx` | 重构 | 替换为紧凑策略资产矩阵、四维试次预算读数条、策略关系 SVG 图与折叠审计详情。 |
| `frontend/src/components/research/cs-mapt/CsMaptStrategyWorkbench.tsx` | 拆分重构 | 升级为三栏研究终端壳层（左 Sticky 导航 + 中专属画布路由 + 右 Sticky 控制台 + 审批/日志/Diff 抽屉），移除跨策略误渲染与重复徽章。 |
| `frontend/src/components/research/cs-mapt/CsFactorLabPanel.tsx` | 新增 | `CS-MAPT-CS` 专属多因子实验室（版本语义标识、权重堆叠条、周期展开、归档 L1 实证对照、滞回带可视化标尺）。 |
| `frontend/src/components/research/cs-mapt/IntraSignalCanvasPanel.tsx` | 新增 | `CS-MAPT-INTRA` 专属 4h→1h→15m 信号链、因果状态机联动图与结构参数矩阵。 |
| `frontend/src/components/research/cs-mapt/EvtFusionCanvasPanel.tsx` | 新增 | `CS-MAPT-EVT` 专属双 Alpha 引用、名义配比 vs ES 风险预算分离、1h EVT 校准摘要与模块门禁表。 |
| `frontend/src/components/research/cs-mapt/CsMaptResultsView.tsx` | 新增 | 严格真值分离的结果页（L1 统计 / 1h EVT 校准 / L2 双图与交易明细 / 专业空态 + 一键克隆为新草案）。 |
| `frontend/src/components/research/cs-mapt/CsMaptCompareView.tsx` | 新增 | 1D/2D 敏感性热力图（点选详情与克隆）+ 2–4 实验同口径横评与差异过滤。 |
| `frontend/src/components/research/cs-mapt/CsMaptCharts.tsx` | 增强 | 升级交互十字准线、双图同步缩放、相关性/敏感性矩阵与成本分解条（共用 `chartPalette.ts`）。 |
| `frontend/src/components/research/ResearchScopeWorkbench.tsx` | 局部修复 | 路由策略 ID 大小写归一化、保留 `?view=history` 入口、折叠冗余历史证据墙。 |
| `frontend/src/i18n/messages/csMaptWorkbench.ts` | 增补 | 补充全部中文/英文业务标签、参数分组中文名、四维预算文案与口径差异披露。 |
| `frontend/src/index.css` | 增量追加 | 补充三栏工作台 Sticky 轨道与宽屏自适应容器变量（不破坏既有其他 5 大工作台）。 |
| `frontend/src/components/research/cs-mapt/__tests__/CsMaptWorkbench.test.tsx` | 扩展测试 | 覆盖 109 参数可访问性、权重归一化、共线/滞回重叠预警、未授权态禁止“可执行”、克隆草案与大背离零退化。 |

### 6.3 Phase U3 验收标准（DoD）

1. **视觉与高保真一致性**：真实浏览器在 `1366×768`、`1440×900`、`1920×1080`、`2560×1440` 四种桌面分辨率下零横向溢出（`scrollWidth <= innerWidth`）、右侧控制台无 3000px 空白、文字清晰度 `>=12px`、与 Phase U2 批准设计一致。
2. **参数与功能零损失**：全部 **109 项参数（101 项可编辑）** 均可通过基础/高级或因子行展开访问并真实提交后端校验；审批双确认（`record_id`、所有者身份、完整 64 位 SHA256、风险声明、试次预算）完整保留；大背离 `divergence_reversal` 与经典工具箱零退化。
3. **语义诚实与治理零越界**：F1–F8 版本差异明确标识；未签发授权时不显示“可执行”且不以歧义 `0/30` 表达；L1 不出现虚构净值曲线；EVT 基础融合不冒充完整融合；零新增真实研究试次；`python -B -m sigforge.governance check`、前端 Vitest、`tsc --noEmit` 与生产构建全通过。
4. **文档同步**：同步更新 `DESIGN.md`、`PRODUCT.md` 中相关 UI 描述，独立提交不重启正式交易运行服务。

---

## 7. Phase U3 正式实施落地与真机验收记录（2026-12-23）

### 7.1 相对 Phase U2 的所有者批准修订落实

1. **因子版本严格隔离（`CS-MAPT-CS`）**：当前参数化执行器显式标识为 `cs_mapt_cs_runner/v1`，与归档 L1 报告（`L1-20261221-01` / `multiscale_hourly/4`）彻底分离；当前因子表不再继承任何定义不同的历史 IC/RankIC/VIF/共线性结论，未实证项统一展示「未验证」，提供可折叠新旧公式对照表与独立历史证据视图；6 项语义漂移已作为 `TD-CS-FACTOR-DRIFT-01..06` 登记至 `docs/ROADMAP.md`。
2. **服务端最小治理安全硬校验**：在未锁定的 `src/sigforge/layer7_evolution/research/cs_mapt_workbench_schema.py` 中新增 `CS_R01_HYSTERESIS_OVERLAP`、`EMPTY_USABLE_FACTORS`、`INVALID_FACTOR_WEIGHT` 三项硬错误阻断及 `algorithm_version` 元数据，23 份配对锁文件与 3 份 EVT 锁文件 100% `MATCH`。
3. **仅限回测路由宽屏轨道**：在 `App.tsx` 与 `index.css` 仅对 `#/models/backtests` 及其子路由应用 `.sf-backtests-track`（`max-w-[1680px]`），其余五大工作台与全局顶栏/Kill Switch 零变化。
4. **全量双语国际化与诚实协议披露**：全部 UI 文案统一收敛至 `frontend/src/i18n/messages/csMaptWorkbench.ts` 与 `frontend/src/i18n/csMaptDomainData.ts`（通过 `i18n.test.ts` 零硬编码 CJK 校验）；`CS-MAPT-INTRA` 结果页诚实声明当前后端结果协议未输出逐 K 线 VAH/VAL/POC 序列，不伪造买卖标记。

### 7.2 真实系统浏览器验收截图（隔离临时环境 · 零真实试次）

| 界面 | 真机验收截图（1440×900 · 生产构建包） | 核验要点 |
|---|---|---|
| 四策略研究总览 | [01-real-hub.png](assets/research-terminal/real-acceptance/01-real-hub.png) | 紧凑资产矩阵、四策略架构图、四维预算（`0 · 计划 30 · 有效授权 0 · 已用 0`）、真实活动表 |
| `CS-MAPT-CS` 因子实验室 | [02-real-cs-factor-lab.png](assets/research-terminal/real-acceptance/02-real-cs-factor-lab.png) | 三栏 Sticky 滚动验证、版本隔离声明与「未验证」徽章、滞回重叠硬阻断、五项独立门禁 |
| `CS-MAPT-INTRA` 多周期画布 | [03-real-intra-multiclock.png](assets/research-terminal/real-acceptance/03-real-intra-multiclock.png) | 4h/1h/15m 变体真实调用链联动、教学隔离状态机、结果页诚实声明 K 线叠层不可用 |
| `CS-MAPT-EVT` 融合与风控画布 | [04-real-evt-fusion-risk.png](assets/research-terminal/real-acceptance/04-real-evt-fusion-risk.png) | L2 基础融合警示、五类资金与风险口径分离、四态模块矩阵、归档 1h EVT 矩阵 |
| L2 回测结果与归因 | [05-real-results-l2.png](assets/research-terminal/real-acceptance/05-real-results-l2.png) | KPI 读数条、十字准线与区间切片净值/回撤联动、成本资金费审计、一键克隆草案；L1 零净值图 |
| 敏感性热力图与多实验对比 | [06-real-sensitivity-compare.png](assets/research-terminal/real-acceptance/06-real-sensitivity-compare.png) | 3×3 网格真实 `基线` 定位、单点克隆、跨层级/跨合同禁用经济排名守卫 |

### 7.3 自动化验证摘要（`CURRENTLY_VERIFIED`）

- **前端 TypeScript + 单元测试 + 生产构建**：`tsc --noEmit` 0 错误；Vitest `57/57` 文件、`406/406` 用例全通过（含 `CsMaptWorkbench.test.tsx` 9/9、`ResearchScopeWorkbench.test.tsx` 10/10、`i18n.test.ts` 12/12）；`vite build` 成功。
- **后端单测与治理门禁**：`pytest tests/unit/test_cs_mapt_workbench_phase_b.py` `10/10` 通过（含 23+3 锁文件完整性、新硬校验、指标 `N/A` 边界与权威 `data_origin` 来源判定）；`python -B -m sigforge.governance check` 退出码 `0`（Frozen Zone `0` 违规，`largest_scc_size = 3`，`P5_FAIL_CLOSED` 保持原态）。
- **四分辨率真机巡检**：`1366×768`、`1440×900`、`1920×1080`、`2560×1440` 全部零横向溢出、零未捕获 JS 异常；`divergence_reversal` 与经典研究工具箱零退化。

---

## 8. 最终产品精修与 UI/UX 专项收口（2026-12-23 · 已收口）

在 Phase U3 交付基础上完成最后一轮真机产品精修，至此 **策略研究终端 UI/UX 专项正式结束**，进入系统实际使用阶段：

1. **权威数据来源标识与合成验收隔离**：在 `cs_mapt_workbench_service.py` 新增 `classify_data_origin()` 及前端 `resolveDataOrigin()`，严格依据可信 `data_provenance` 元数据区分 `REAL_HISTORICAL` / `SYNTHETIC_ENGINEERING` / `ARCHIVED_EVIDENCE` / `TEACHING_SCHEMATIC` / `UNVERIFIED_PROVENANCE` / `NOT_RUN`（禁止依据实验 ID 的 `SYNTH` 字符串推断；缺少证明默认失败闭合为 `UNVERIFIED_PROVENANCE`）。总台活动表提供「隐藏工程合成验收记录」筛选；结果页与敏感性/多实验对比页显著警示工程合成测试并禁用正式历史收益排名。
2. **绩效指标数学边界诚实修复**：在 `cs_mapt_cs_runner.py`、`cs_mapt_intra_runner.py`、`cs_mapt_evt_runner.py` 修复零分母与短样本边界：`max_drawdown <= 1e-9` 时 `calmar = None`（前端展示 `N/A` 与「零回撤，Calmar N/A」）；窗口 `< 30d` 时 `annualized_return = None`（前端展示「样本不足 30d，年化 N/A」）；收益率标准差为 0 或样本 `< 2` 时 `sharpe = None`；补齐 CS 标的/因子真实归因条形图与观测资金费占比计算。
3. **敏感性热力图极性与信息密度收敛**：压缩热力图坐标轴列扩大单元格可视面积；新增显式连续色标图例与指标评价方向；采用**符号感知单调色阶**（正值区间在浅灰至深绿连续过渡，绝不将较弱正收益/正 Sharpe 染红；负值单独红显）；将缺乏统计定义的「正向稳健占比」替换为按指标语义精确命名的 `正 Sharpe 占比` / `正收益占比` / `有效改进占比 (ΔFZ0<0)` / `回撤区间`。
4. **总览与三套工作台使用体验收口**：总览明确标注 `L3 正式回放证据绑定 (0/17)` 避免与 L2 本地数据混淆，四策略关系 SVG 支持悬停状态读数条与点击直达工作台；`CS-MAPT-CS` 默认直入八因子实验室并将公式对照收纳至滑出抽屉（`formulaDiff`）；`CS-MAPT-INTRA` 强化阶段/状态机点击定位高亮主参数；`CS-MAPT-EVT` 增加三步实际执行顺序条并精简重复告警；右侧 Sticky 控制台统一按「1. 配置摘要 / 2. 执行门禁（五项独立）/ 3. 主要操作」三组组织。
