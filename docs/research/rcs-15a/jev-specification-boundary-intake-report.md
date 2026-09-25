# RCS-15A — Jev Specification & Boundary Intake Report

- Date (UTC): 2026-09-25
- HEAD: `e458222b…`(master, ahead 3;worktree 271→272:新增本报告 + crawl_index/docs_corpus;零代码、零 API 调用、零 Run)
- 证据来源:P0 = docs.typesafe.ai(111 页全量抓取,1.17M 字符,含 llms.txt/sitemap 递归;fetch 2026-09-25)

## 1. JEV PRODUCT FACT MAP(P0 FACT 为主)

| 领域 | 官方事实 |
|---|---|
| Product | Jev = TypeSafe 旗舰模型,首个 **System One** 模型:对 state 评估 typed questions,返回 typed answers + probability distributions;无文本生成 |
| Endpoint | POST https://api.typesafe.ai/v1/systemone,Bearer API key;GET /v1/models |
| Model | 当前 `jev-1.13.0`;aliases `jev-latest`/`jev-preview`(均指向 1.13.0,发布时 alias 会移动);response `model` 字段回报实际应答的版本 ID |
| 训练 | RLCD 训练 calibrated decisions;同权重服务所有账户;无 fine-tune/LoRA;**不用客户数据训练**;ZDR 面向 enterprise |
| State | string / JSON object / array of text;仅文本(无图像/音频/视频);64k tokens/request(state+全部 questions);32k = state+最长 question |
| 语言 | English 为主;CJK 可用但准确率较低 |
| Choice | options map + criteria;answer = 选中 option + 每 option probability + confidence |
| Score | 有序 levels(2–10);answer = score + 每 level probability + confidence |
| Noul | yes/no probability;**无 confidence 字段** |
| Probability | 每 option/level 的分布;"calibrated"(分组校准;**不保证单条答案正确**) |
| Confidence | 由分布形状推导的 0–1 统计(((n·max−1)/(n−1)));仅 Choice/Score 携带;可自行定义其他度量 |
| Rate limit | 250k tokens/s + 1200 req/min(**动态,可变**);429/529;SDK 自动退避+retry-after |
| Errors | 标准 HTTP(400/401/403/404/422/429/529/500) |
| Determinism/Replay | **官方文档零保证**;consistency cookbook 实证:fresh uid 重复调用 = "independent draw",labels 会翻转(plurality 重复率 90.8%) |
| Privacy | 不训练于客户数据;DPA/MCA/Privacy Policy;ZDR(enterprise) |

## 2. 决定性语义事实

1. **Jev 输出 = calibrated 分布的一次采样**,不是确定性函数:
   官方 cookbook 实证(consistency_choice_cookbook):fresh uid 重复调用为
   "its own independent draw, not one draw replayed";labels 会翻转。
   → **Deterministic replay = NOT GUARANTEED**(指令 §15 分类 C 可用,A/B 不可用)。
2. **confidence ≠ calibrated probability**:confidence 是分布形状统计量;
   probability 是分组校准的概率;二者都不是"alpha 概率/盈利概率/认证概率"。
3. **alias drift**:alias 背后模型随发布移动 → Evidence 绑定必须用
   response `model` 字段回报的 versioned ID(jev-1.13.0),不得用 jev-latest。

## 3. Replay/Evidence 策略(§15-16 判定)

```text
Deterministic replay guaranteed   = NO(P0 官方无此承诺;cookbook 实证独立采样)
Evidence 可行策略                 = C:immutable DecisionArtifact
  即:决策时完整保存 original request(state+questions JSON)、resolved model ID、
  response(answers/probabilities/confidence)、timestamps、request/response fingerprints;
  后续 Re-调用 = 新采样 = 新证据,不得替换历史 DecisionArtifact。
FAILED/UNAVAILABLE 调用          = 记录 JEV_CALL_FAILED/TIMEOUT/RATE_LIMITED/MODEL_UNAVAILABLE
  → 不得计为 negative research evidence,不得默认 NO(fail-closed 语义由
    Human 在 Research Contract 中显式定义,本 Sprint 不定义)
```

## 4. PT Contract(并入 Forecast PT 体系)

```text
T_exchange <= T_available(= state 各行 received/official availability)
           <= T_jev_request <= T_jev_response <= T_entry
State 各行 availability <= as_of;CHD 行仍用 received_time;
future state/future forecast/future outcome 入 State = LOOK-AHEAD FAIL
Jev response 本身在 entry 前产生(或由 entry 前可见数据重放——不保证)
```

## 5. ForecastArtifact → Jev → DecisionArtifact → Evidence(边界)

```text
Canonical ForecastArtifact(无交易语义)
  ↓ (state = 结构化 JSON:forecast + context + 证据摘要;全部 availability ≤ as_of)
Jev questions(Choice/Score/Noul;问题 schema 指纹化)
  ↓
DecisionArtifact v1(PROPOSAL,见 §6)
  ↓(绑定 forecast_fingerprint + decision_fingerprint + model versioned ID)
ResearchEvidence(与 ForecastArtifact fingerprint 共同构成证据)
  ↓
既有 Qualification producer → QualificationResult → Candidate → Certification
```

### DecisionArtifact-v1(PROPOSAL,不实现)

```text
REQUIRED: decision_id, research_unit_ref, hypothesis_id, jev_request_id,
  state(availability-过滤后), state_fingerprint, question_schema_fingerprint,
  resolved_model_id(= response model 字段), answers{...}, probabilities{...},
  confidence{...}, request_fingerprint, response_fingerprint,
  forecast_refs[], created_at, availability_boundary
FORBIDDEN: position/side/quantity/order/venue_routing/leverage/
  promotion_to_candidate|production/certification 状态/TradeIntent
UNKNOWN: model weights checksum(官方未提供 weights 哈希);
  单条答案级 determinism(官方无承诺)
```

## 6. Qualification Authority Boundary

Jev ≠ Qualification Authority。Jev 的 DecisionArtifact 只能作为
既有 `qualification_result_producer` 的输入之一;Jev 不得产生
Candidate/CERTIFIED/Production Authority 状态。0 shortcuts。

## 7. Failure Mode Matrix(16 项,详见 §7 对照)

FM-01 model drift(alias 移动)→ 绑定 versioned ID;FM-02 alias drift 同;
FM-03 question schema drift → question_schema_fingerprint;FM-04 state drift →
state_fingerprint;FM-05 response non-determinism → immutable 保存策略(C);
FM-06 outage → JEV_MODEL_UNAVAILABLE fail-closed;FM-07 rate limit → 429/退避
(SDK 内建);FM-08 future leakage → PT contract;FM-09/10 probability/confidence
语义误用 → 本报告 §1 禁止映射;FM-11/12/13 shortcut → FORBIDDEN 字段 +
governance;FM-14 replay failure → C 策略(不重放,保存);FM-15 privacy →
ZDR + 不训练声明(P0);FM-16 vendor dependency → 不可逆依赖已记录。

## 8. Architecture Options(A/B/C,无排名)

| 维度 | A Thin Adapter | B Research-Native | C Shared Foundation |
|---|---|---|---|
| governance | 简单 | 中(绑定 unit) | 中(共享层) |
| replay/证据 | 按 artifact 保存 | 同左 | 同左 |
| 成本 | 每次 Jev 调用计费($42/Btok in,输出免费) | 同左 | 共享 state 可摊薄 |
| latency | 单请求多问题并行(state 评估一次) | 同左 | 同左 |
| reuse | 低 | 中 | 高 |
| model drift 影响 | 每调用 | 每 unit | 跨 hypothesis |
| evidence isolation | 高 | 高 | 需按 unit 指纹隔离 |

## 9. UNKNOWN Register

1. 单条答案级 determinism:官方无承诺(cookbook 实证为独立采样)→ 按 C 策略处理;
2. Jev probabilities 的组间校准细节(覆盖哪些任务族)= UNKNOWN;
3. received_time(采集器时钟)在 Jev 语境的等价字段:response 无 collection timestamp
   (仅可记录本端 request/response 时间)= 部分 UNKNOWN;
4. model weights checksum = 官方未提供;
5. 3.0 non-commercial license 不适用于 Jev(Jev 按token计费,license 体系不同)
   —— 但商业使用条款 = MCA,法律审查 UNKNOWN。

## 10. Human Decision Space

```text
D-JEV-01 是否采用 Jev 作为 Decision Layer 候选(基于本报告事实)
D-JEV-02 是否批准 DecisionArtifact-v1 契约(PROPOSAL §5)
D-JEV-03 是否批准 immutable-response evidence 策略(§3,唯一可行策略)
D-JEV-04 是否授权 RCS-15(runtime validation;届时才允许首次 Jev API 调用)
D-JEV-05 是否接受 §9 UNKNOWN register(4 项)
```

## Final State

```text
RCS-15A = COMPLETE
JEV = CONDITIONAL
  (核心语义 P0 级理解完成;确定性重放无官方保证 → immutable 策略;
   DecisionArtifact-v1 = PROPOSED;Jev 本体 = 付费远程 API,未调用)
RCS-15 = NOT AUTHORIZED(等待 D-JEV-01..05)
H-OI-CASCADE-8H = CLOSED(未复活)
Candidate = NONE   Certification = NOT RUN   Production = UNCHANGED
REAL_TRADING_ELIGIBLE = FALSE   Frozen Zone = ZERO-DIFF
```
