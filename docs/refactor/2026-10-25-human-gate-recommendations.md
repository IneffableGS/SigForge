# Human Gate 待决事项：推荐方案（2026-10-25）

> **状态：2026-10-25 所有者已全部批准**（HG-AUDIT-1025，`docs/governance/2026-10-25-audit-recommendations-human-gate-decision.md`），执行结果见 `docs/refactor/2026-10-24-system-audit-and-evolution-plan.md` §12.7。

> 性质：AI 起草的**推荐**，不是决定。每项须由所有者确认，并在 `docs/governance/` 留下人工批准记录（`approved_by` 为人），涉及受保护阈值或身份规则的还要追加 `docs/governance/CHANGE-LEDGER.md`。
> 编号对应 `docs/refactor/OPEN-ISSUES.md`。选择标准：长期可维护、证据驱动、fail-closed 不削弱、不制造第二套身份或管线。

## 推荐执行顺序

1. **OI-18 + OI-14（b）**：先改模型身份规则。它是 Kronos 移出、ml-direction 降级、以后任何重训能否干净进行的前提。
2. **OI-11**：在新身份规则下，一次性重训并重新准入；ml-direction 降为研究信号。
3. **OI-22**：默认 analyze 走快速路径。
4. **OI-02**：Sharpe 口径统一，并与 DSR、PBO 联合使用。
5. 清理类：OI-10、OI-15、OI-01、OI-03、OI-17。
6. 环境：OI-24。

## 逐项推荐

### OI-18 + OI-14：模型身份与 Kronos

**推荐：改身份规则（选项 b），再移出 Kronos。**

- `config_fingerprint` 只包含真正影响 ml-direction 训练的字段：特征集、标签定义、周期、校准、调参、最少样本、训练协议版本。融合成员（`forecast.models`）和 ensemble 设置不属于训练输入，移出指纹。
- 晋级记录同时绑定 `manifest_fingerprint`（含产物哈希）。重训即为新候选，必须重新评估，不再静默继承旧晋级。
- 代价：指纹算法一变，现有 model_id 全部改变，需要**一次性**重训并重新准入。无论选 a 还是 b，这一步都免不了；选 b 能避免以后每次调整融合成员都要重来。
- 然后从默认 `forecast.models` 移出 Kronos，保留配置块，供评估时使用。
- 不推荐用 `kronos.enabled: false` 绕过：指纹虽然不变，但会让 `live_credible` 预检失败，而且是在利用指纹的覆盖漏洞。

### OI-11：ml-direction 没有预测能力

**推荐：降为研究信号，在默认决策中的融合权重设为 0；建立准入门槛。**

- 6 组长历史评估均未显著优于最佳基线，Brier 全部差于气候态。继续以正权重参与决策，会给决策注入噪声。
- 新规则：任何 L2 模型进入默认融合前，必须通过 `scripts/research/l2_long_history_eval.py`，至少一个目标周期显著优于最佳基线（McNemar p < 0.05），且 Brier 优于气候态。
- 保持 `layer_health.require_ml_direction_ok` 不变（注册状态仍须正常，fail-closed 不削弱），只调融合权重。是否放宽这个门禁另行决定，不在本项范围内。
- 研究方向：OHLCV 单一特征集已证实不够，下一步应纳入正在积累的衍生品（OI、主动买卖比）与盘口特征，等 OI-12 数据满足后重评。

### OI-22：默认 `sf analyze`

**推荐：不带 `--profile` 时走统一的 profile 解析，默认用快速 profile（等价于 `watch_fast`）；深度分析显式指定 `--profile single_deep` 或 `live_credible`。**

- `/trade` 路径继续要求 `live_credible`，交易前的深度验证不变。
- 理由：LLM 辩论与情景仿真尚无“提升决策质量”的证据，却占约 50 秒耗时和全部 LLM 成本；默认路径应当只包含有证据的组件。
- 同时应补一项评估：对比开关辩论 / 情景时的决策结果（与 OI-11 的方法相同），用证据决定它们留在哪些 profile。
- 改 CLI 默认行为需要更新 golden。

### OI-02：`ValidationPolicy` 的 Sharpe / Calmar 口径

**推荐：统一为年化口径并按数据频率传入 `periods_per_year`，字段改名以示单位；门槛先回放再定。**

- 当前 `sharpe_min = 1.0` 作用于每期 Sharpe。换算成年化，小时频率约为 94（√8760），4 小时频率约 47，日频约 19，都远高于业内常用的年化 1–2。门槛的真实含义随数据频率而变，难以解释，也容易被误读。（scorecard 实际用的频率需在回放时确认。）
- 不推荐直接把 1.0 改成年化 1.0 就上线：这是一次大幅放宽。应先用历史候选回放，比较新旧口径下的通过集合，再由 Human Gate 定门槛。
- 年化 Sharpe 是有偏的单一指标，应与已实现的 DSR（Deflated Sharpe）和 PBO 联合把关，具体门槛同样经回放确定。
- 属于受保护门禁的变更，必须走 Human Gate 并在 CHANGE-LEDGER 登记。

### OI-04：因子 IC 窗口单位

**推荐：不改 `window_days` 的历史含义（它实际是面板时点数），而是文档化；新增显式的 `window_points` 与按天计的窗口参数，作为新证据 schema 版本引入。旧证据不重算。** 该字段是 `factor_ic` 的主键，贯穿 claim/evidence 层和 ADR 0513 验收口径；直接改含义会让新旧证据不可比。10-25 已补充记录实际覆盖的起止时点与天数（`window_span_days`），先让偏差可见。

### OI-10：两个玩具回测

**推荐：删除**（`application/backtest_service.py`、`application/walk_forward.py` 及其 CLI 入口），更新 CLI golden。它们输出的指标与正式研究评估口径不同，容易被误当作研究证据；正式路径已经覆盖其用途。

### OI-15：未接入的流派 agent 与 bandit 臂

**推荐：保留 4 个臂 id（历史账本回放需要），把未接入的两个标为“保留 / 不可选”；暂不接入这两个流派。** bandit 目前只观测不结算，在策略本身未通过研究评估前，把它们接入决策是提前优化。将来接入的前提是先通过研究评估。

### OI-01：phase13 面板积累

**推荐：不恢复，正式退役 phase13 积累任务，并写一份退役记录。** 4h K 线可以随时从 `data-api.binance.vision` 免费回溯，面板已有 1,144 个时点。恢复需要修改受保护守卫或伪造基线，二者都不可取。历史证据保持原样不动。

### OI-03：15 个被禁用的计划任务

**推荐：逐个导出 XML 存档到 `data/ops/archived_tasks/`，再注销；不恢复任何一个。** 这些任务绑定已关闭的研究单元或已 `P5_FAIL_CLOSED` 的连续性链。日后如需某一项，从存档按需重新注册，并写明理由。

### OI-17：universe 中的 MATIC

**推荐：发布新版 universe（v2），用 POL/USDT 替换 MATIC/USDT，指纹随之更新；v1 保持不动，用于复现历史结果。** 新研究一律引用 v2。

### OI-24：本机 Python 架构

**推荐：并行建一个 ARM64 原生虚拟环境（本机已有 `Python312-arm64`），安装依赖、跑全量测试和延迟基准；全部通过后再切换。** 需逐一确认 torch、lightgbm、scikit-learn 是否有 Windows ARM64 轮子；缺失的依赖保留在 x64 环境中单独使用。不改仓库代码，只是环境决定。

### OI-13：循环依赖上限

**推荐：在 `config/governance.yaml` 写入经批准的上限 `largest_scc_size ≤ 26`，设为 BLOCK；每次拆出包后下调上限。** 度量已在 10-25 加入 `architecture_boundary` 的输出（当前 26 个包在同一个循环里）。拆分优先处理基础层（`contracts`、`core`、`persistence`）指向上层的反向边，见 `docs/refactor/REFACTOR-2026-10.md`。

### OI-21：前端 API key

**推荐：本机单用户阶段维持现状；在任何共享或远程部署之前改为会话认证，并作为部署的硬性前提写进部署清单。**

## 不属于 Human Gate、但需要你确认的事

- **提交与推送**：推荐在 `refactor/cleanup` 上按主题分组提交（采集、研究指标、模拟账户与 API、配置修复、文档），推送后开 PR 合入 `integrated`，并在 CHANGE-LEDGER 追加记录（OI-19）。按项目约定，提交和推送需要你明确同意。
