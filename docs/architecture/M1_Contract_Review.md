# M1 合同设计评审（M1 Contract Review）

> **类型:** 只读设计评审（缺陷优先）  
> **日期:** 2026-07-18  
> **评审对象:** `docs/architecture/M1_Contract_Design.md`  
> **对照基准:** `docs/architecture/SigForge_Target_Architecture.md`（及已 Accepted ADR-0202/0205/0206）  
> **代码变更:** 无  
> **结论摘要:** **有条件通过（Conditional Pass）** — 方向正确、兼容策略合理，但存在若干须在编码前补强的边界/数据流缺口。  

---

## 1. 发现项（按严重度）

### [P1] PolicyVerdict stub 可能被误认为已完成 Policy 脊柱

**位置:** `M1_Contract_Design.md` §1.3、§3.2（pipeline stub）、§5/§6  

**问题:** Target 要求固定序  
`TradeIntent → Risk Pre → Portfolio Sizing → Risk Post → Approval → OrderCommand`。  
M1 将 PolicyVerdict 定为「仅类型 + Adapter」，Pipeline「仍走旧控制流」。若 stub 的 `allowed=true` 在缺少真实 Pre→Size→Post 时仍可生成 OrderCommand（flag 打开），会在语义上**提前宣告 Policy 完成**，削弱 Quant OS 门禁叙事。

**建议（改设计文档，实现前锁定）:**

1. 明确区分 `PolicyVerdictStub` / `PolicyVerdictPartial` 与完整 `PolicyVerdict`。  
2. 规定：M1 flag 路径下，`OrderCommand` 仅当 **真实** Risk+Approval 已通过时生成；stub **不得**单独放行。  
3. 验收标准增加：`allowed` 必须可追溯到现有 `RiskCheckResult`/`PendingApproval`，禁止“空 stub 放行”。

---

### [P1] 脊柱中段 AlphaAssessment / SignalBundle 在数据流上“可选到可跳过”

**位置:** 设计 §0 链路用 `…` 省略；§2 列为配套但 §1 焦点五合同未强制中段  

**问题:** Target 脊柱完整为  
`… → Prediction → AlphaAssessment → SignalBundle → TradeIntent → …`。  
M1 设计承认配套合同，但未规定：**主路径是否允许 Intent 不引用 Signal/Alpha**。若实现时 Builder 仅吃 `TradeDecision`，则 Quant OS「预测→评估→信号→意图」认知链在 M1 结束时仍断裂，易变成“合同齐全、数据流仍旧”。

**建议:**

1. 在设计中增加 **M1 最小数据流约束**：  
   - 至少：`Prediction`（经 Adapter）写入 Ledger；  
   - `signal_ref` / `prediction_ref` 在 Intent 上为可选但 **analyze/trade 主路径应尽力填充**；  
   - `AlphaAssessment`/`SignalBundle` 若 M1 仅有类型，须标明「未接线 = 已知债务」，禁止文档暗示中段已闭环。  
2. 明确禁止：用 Prediction 直接充当 SignalBundle 或 TradeIntent。

---

### [P1] TradeIntent.`size_pct_equity` 与 Portfolio 最终 sizing 边界仍模糊

**位置:** §1.2 保留现有 EntrySpec；§1.4 OrderCommand 含 size_pct / sized_quantity  

**问题:** Target 规定 Portfolio **决定资金分配和仓位大小**，Risk 只判断是否允许。现状 Intent 已携带 `size_pct_equity`（且有硬上下限）。M1 未写清：  
- Intent 内 size 是「建议」还是「约束」？  
- OrderCommand 的数量以 Intent 还是未来 PortfolioSizingResult 为准？  

若 M1 flag 路径把 Intent.size 原样写入 OrderCommand，会固化「认知侧抢 Portfolio 职责」，加重 M3 偿还成本。

**建议:**

1. 设计增补：Intent.size = **建议仓位**；OrderCommand.sized_* = **Policy 后最终仓位**（M1 无 Portfolio Engine 时，最终值可暂等于建议，但字段语义必须分开）。  
2. OrderCommand 草图拆分 `requested_size_pct` vs `authorized_quantity`（或等价命名）。

---

### [P2] Outcome 多维质量字段“全 Optional”与一级合同定位张力

**位置:** §1.5、§4 Outcome 草图  

**问题:** Target 将 Outcome 提升为一级合同，并列出必须覆盖的质量维度。M1 全部 Optional 有利于兼容，但未设 **最低写入义务**（例如 paper 成交至少填 PnL+regime+intent/order 引用）。存在「类型存在、Ledger 永远空壳」风险（设计 §6 已提及但未变成硬验收）。

**建议:** 验收标准增加：paper 路径 Outcome/桥接对象至少非空：`pnl_*` 或 success、`market_regime`（可空字符串规则）、`correlation_id`/`intent_id` 之一。

---

### [P2] Prediction.direction 与 Forecast.trend 语义不完全同构

**位置:** §1.1 映射表  

**问题:** `flat→NEUTRAL` 合理，但 Target Prediction 强调概率输出；当 `direction_prob is None` 时仅映射 trend，可能丢失校准信息。`extensions` 兜底可以，但未规定 Adapter 失败/降级策略（拒绝 vs 降级 NEUTRAL）。

**建议:** Adapter 契约写明：`direction_prob` 缺失时的行为（例如 confidence 打折 + 记录 reason）；禁止静默当成高置信 LONG/SHORT。

---

### [P2] Decision Ledger v0 与 Target Persistence 范围表述不一致

**位置:** §3.1 新增 ledger；Target §1.8 要求 Research→…→Outcome 全链  

**问题:** M1 验收写「Intent→(policy stub)→OrderResult/Outcome」。对 M1 切片合理，但未声明与 Target 全链的差距标签，读者可能认为 M1 已满足 Persistence 横切目标。

**建议:** 明确 Ledger v0 = **决策-执行段最小投影**；认知段（Research/Prediction/Signal）为 v0.1/M2 增量，并在 Gap 看板挂账。

---

### [P3] 领域状态机（TradeIntent/PolicyVerdict/Order State）在 M1 设计中缺席

**位置:** Target §1.7；M1 设计未覆盖  

**问题:** 合同类型草图无状态字段。M1 可不实现完整 SM，但应预留 `status` 枚举或声明「状态机属 M2/M3」，避免实现者用散落布尔代替。

**建议:** 每个焦点合同增加一行「状态机：M1 不做 / 预留字段 / 延后阶段」。

---

### [P3] AiOutputLevel 已列配套，但未接入 Builder 数据流说明

**位置:** §2；Target §6.4 / §4.2  

**问题:** 配套表有 `AiOutputLevel`，未说明 Builder 是否拒绝 Level&lt;3。属 M5 重点，但 M1 抽出 Builder 时若忽略分级，以后改造面更大。

**建议:** M1 Builder 接口预留 `ai_output_level` 参数（可选）；文档写「M1 不强制校验，M5 强制」。

---

## 2. 专题评审

### 2.1 Contract 边界

| 检查点 | 评定 | 说明 |
|--------|------|------|
| Prediction ≠ 下单指令 | **通过** | 明确禁止 BUY/SELL；与 Target §5 一致 |
| TradeIntent ≠ Order/OrderCommand | **通过** | 分离清晰；与 ADR-0202/现网一致 |
| OrderCommand ≠ Intent | **通过** | 新增合同定位正确 |
| Policy 与执行边界 | **有条件通过** | 类型对；stub 放行规则需锁死（见 P1） |
| AI 不产生 OrderCommand | **通过（设计意图）** | 依赖 Builder + 后续 Runtime；M1 未削弱红线 |
| Alpha Assessment ≠ Generation | **部分** | 配套提及，主数据流未强制 |
| OMS 只吃 Command（目标） | **有条件通过** | flag 双路径正确；须防 Intent.size 语义污染 |

**边界总评:** 合同分层符合 Quant OS；主要风险是 **stub Policy / 中段可跳过 / sizing 语义**，不是类型缺失本身。

---

### 2.2 数据流

Target 主路径：

```
Snapshot → Evidence → Prediction → AlphaAssessment → SignalBundle
  → Builder → TradeIntent → Policy序 → OrderCommand → OMS → Outcome → Ledger
```

M1 设计实际可达（编码后预期）：

```
Forecast ──adapter──► Prediction ──?──► Ledger
Research ──adapter──► Evidence ──?──► Ledger
TradeDecision → Builder → TradeIntent → (旧 Pipeline) → OMS
                         └─flag─► PolicyVerdict? → OrderCommand → OMS
TradeOutcome ──adapter──► Outcome ──?──► Ledger
```

| 检查点 | 评定 |
|--------|------|
| 表达脊柱能力 | **通过**（类型+Adapter） |
| 运行时主路径切换到脊柱 | **未宣称完成（正确）** |
| Alpha/Signal 中段 | **薄弱**（P1） |
| Policy 完整序 | **明确延后 M3（正确）**，但 stub 语义需加固 |
| Ledger 全链 | **仅决策-执行段（需标注）** |
| Workflow 旁路 | **未在 M1 设计中约束** — 建议补一句：M1 不扩大 `bridge_paper` 权限 |

**数据流总评:** 作为「合同引入阶段」合理；作为「Quant OS 闭环已通」则不足。文档目标表述整体克制，中段约束需补强。

---

### 2.3 与现有 layer 兼容性

| 检查点 | 评定 | 说明 |
|--------|------|------|
| 保留 Forecast/Research/TradeOutcome | **通过** | 避免大爆炸 |
| TradeIntent 仅增量字段 | **通过** | 保护现网消费者 |
| `execute_intent` 默认保留 | **通过** | 符合小步与回滚 |
| layer 包不删除/不强制 engines 搬迁 | **通过** | 符合 M0 冻结 |
| Adapter 纪律 | **通过（有风险提示）** | 需编码期强制单点映射 |
| 与 `RiskCheckResult` 并存 | **通过** | 渐进替换 |
| size 上下限不在 M1 乱改 | **通过** | 正确避开行为敏感变更 |

**兼容性总评:** **优秀**。这是 M1 设计最强部分，与 `development.mdc` / Migration 原则一致。

---

### 2.4 是否满足 Quant OS 目标

对照 Target「AI Native Quant OS」关键命题：

| Quant OS 目标命题 | M1 设计贡献 | 是否满足 |
|-------------------|-------------|---------|
| 完整闭环可表达 | 焦点合同 + 配套 | **部分**（中段/Policy 序未运行时化） |
| 合同脊柱 | 对齐 ADR-0202 | **类型层满足；运行时未满足** |
| AI 增强认知无执行权 | Builder/来源/不直出 Command | **设计满足；Runtime 分级不足（已知延后）** |
| Risk 否决 / Portfolio sizing | PolicyVerdict 形态预留 | **形态满足；序与 Portfolio 引擎 M3** |
| OMS 真相 / OrderCommand | 合同+flag | **方向满足；默认仍 Intent→OMS** |
| Outcome 一级多维质量 | schema 预留 | **形状满足；写入义务不足（P2）** |
| 小步可回滚 | flag/兼容矩阵 | **满足** |

**Quant OS 总评:**  
M1 设计正确回答了「如何在不拆 layer 的前提下**铺设** Quant OS 合同层」；**不能**单独宣称已达成 Quant OS 运行时目标。作为 Migration M1 的阶段目标：**基本合格**，补齐 P1 建议后可开工实现。

---

## 3. 与 Target 的覆盖对照（快速）

| Target 要素 | M1_Contract_Design | 缺口 |
|-------------|-------------------|------|
| Prediction 非买卖 | 有 | Adapter 降级策略 |
| TradeIntent 多源+Builder | 有 | AiOutputLevel 预留不足 |
| PolicyVerdict + 四段序 | 类型有；序延后 | stub 放行规则 |
| OrderCommand | 有 | sizing 语义 |
| Outcome 多维 | 有 | 最低写入义务 |
| AlphaAssessment / SignalBundle | 配套表有 | 主路径约束弱 |
| Decision Ledger | v0 有 | 全链范围需标注 |
| 状态机 | 无 | P3 预留 |
| Event/Command 分离 | 未展开（属 M2，可接受） | — |

---

## 4. 编码前必须修订的设计项（清单）

在启动 WP-M1.1 编码前，建议更新 `M1_Contract_Design.md`（仍可不写业务代码）：

1. **PolicyVerdict 命名与放行不变量**（对应本评 P1#1）  
2. **脊柱中段最小义务 / 债务标签**（P1#2）  
3. **Intent 建议仓位 vs OrderCommand 授权仓位**（P1#3）  
4. **Outcome 最低写入字段**（P2）  
5. **Prediction Adapter 降级策略**（P2）  
6. **Ledger v0 范围声明**（P2）  
7. （可选）状态机与 AiOutputLevel 预留（P3）  

---

## 5. 总体裁决

| 维度 | 分数（1–5） | 评语 |
|------|-------------|------|
| Contract 边界 | 4 | 分层正确；stub/sizing 需锁 |
| 数据流 | 3 | 引入充分、闭环不足（阶段正确但中段弱） |
| layer 兼容 | 5 | 小步兼容策略扎实 |
| Quant OS 目标 | 3.5 | 奠基充分；运行时目标未宣称完成（好） |

**裁决:** **有条件通过（Conditional Pass）**  

- **允许**在修订上述 P1 设计项后进入 M1 编码（WP-M1.1 起）。  
- **不允许**在未锁 stub 放行规则时打开 `use_order_command` 默认 true 或用于 live。  

---

## 6. 评审元数据

| 项 | 值 |
|----|-----|
| 评审方式 | 缺陷优先设计评审（对照 Target，非代码 diff） |
| 未修改 | 任何 Python / 业务逻辑 |
| 输出 | 本文 `docs/architecture/M1_Contract_Review.md` |
