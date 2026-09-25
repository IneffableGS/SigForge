# RCS-13 — Research Architecture Reorientation: Audit Report

- Date (UTC): 2026-09-25
- HEAD: `e458222b…`(master, ahead 3;worktree 270 = 49 mod / 221 untracked 既有;本轮新增本报告与 ADR,零代码)
- 性质:READ-ONLY 架构审计 + 设计。零 Run/零采集/零 LOCK/零 Candidate。

## 1. RCS-12 Closure Confirmation(FACT)

```text
research-run.json: OOS n=181, mean_net=-11.82bps, win=38.1%, dir_hit=42.5%
bootstrap-results.json: p(one-sided)=0.7255, CI=[-59.76,+48.42]bps
symbol-results.json: BTC -16.58 / ETH -0.34 / SOL -23.55 → replication 0/3 FAIL
IS +4.73 vs OOS -11.82 → 方向反转 FAIL
→ H-OI-CASCADE-8H frozen construction = CLOSED(不得复活;不影响其他信息源/机制)
```

## 2. CURRENT_SIGFORGE_ARCHITECTURE_MAP(源码级)

| 环节 | 真实实现(文件) | 状态 |
|---|---|---|
| Research Unit/admission/LOCK | 文档级 RUAC;`rg05_v2_lock.py` 模式;本轮 `docs/research/rcs-11/`(admission.json + research_unit_lock.json ru-lock-v1) | [FACT] 两条已 LOCK 单元(RG-05v2 / H-OI-CASCADE-8H) |
| prereg 绑定 | prereg JSON/MD + fingerprint;amendment 以版本段落实施 | [FACT] |
| dataset fingerprint | manifest sha256 管线(basis/oi/is_oi 先例) | [FACT] |
| Research Run | ad-hoc runner(RG-05v2 先例);M2 ResearchRunStore 未连接 | [FACT] IMPLEMENTED_BUT_NOT_CONNECTED |
| Outcome | 各 runner 内联 | [FACT] |
| Qualification | `qualification_result_producer.py` + `research_evidence_qualification.py`(M2,test 覆盖,零真实实例) | IMPLEMENTED, NOT_CONNECTED |
| Evidence | `research_evidence_store/builder.py` + `contracts/research_evidence.py` | IMPLEMENTED, NOT_CONNECTED |
| Candidate | `candidate_lifecycle/formation/registry/provenance.py` + `certified_candidate.py`(**CertifiedCandidateFactory 存在**) | IMPLEMENTED, NOT_CONNECTED |
| alpha gate | `workflow/nodes/alpha_gate.py`(`run_alpha_gate`) | [FACT] |
| Certification | `research_certification.py`(22bps/n>=50/net>0 plane) | [FACT] plane 未动 |
| Production Strategy Authority | `production_strategy_authority.py` + `foundation_assembly.py` | [FACT] |
| StrategyDecision/TradeIntent | `strategy_engine/intent_adapter.py`、`trade_service.py`(`_publish_trade_intent`)、`production_canonical_gate.py` | [FACT] |
| Execution Spine | `layer5_execution/pipeline.py`(`_execute_via_policy_spine`)→ OMS/Binance | [FACT] Frozen Zone |
| Execution Truth/EconomicSample | `economic_sample.py`、`confirm_outcome.py` | [FACT] |
| Forecast 层(既有) | `layer2_forecast/`:timesfm_runtime(**google/timesfm-2.5-200m-pytorch**,max_context 1024,max_horizon 256)→ `RawForecast`(forecast_return/direction_prob);`forecast_to_prediction.py` adapter;`data/models/*.joblib` | [FACT] 已有 2.5 集成,无 3.0 |
| **Jev** | **仓库零出现(src+docs 全检索)** | **UNKNOWN / 全新外部系统** |

## 3. TIMESFM3_FORECAST_FOUNDATION_AUDIT

官方一手资料(google-research/timesfm README,master 分支,fetch 2026-09-25):

```text
TimesFM 3.0 checkpoint = google/timesfm-3.0-pytorch(2026-08 发布)
能力:原生 multivariate + covariates(past-only 与 past-and-future)、
      zero-shot generalist、fev-bench/TIME/GIFT-Eval 三榜第一(官方声明)
License 决定性事实:3.0 权重 = timesfm-non-commercial-license-v1.0
      → 禁止商业/生产使用;<=2.5 权重仍 Apache-2.0
repo 现状:2.5 代码在 src/timesfm;pip timesfm==2.0.2 载旧版
repo 既有集成:2.5-200m,context 1024,horizon 256,univariate close 序列,
      输出 forecast_return/forecast_path → direction_prob
```

### 6.2 Crypto applicability(逐信息源)

| 输入 | 判定 |
|---|---|
| OHLCV closes(univariate) | DIRECTLY_SUPPORTED(2.5 已验证路径;3.0 同样) |
| multivariate(OHLCV+funding+OI 多通道) | ADAPTABLE(仅 3.0 原生 multivariate;2.5 不支持) |
| Funding/OI 作为 covariates | REQUIRES_TRANSFORMATION(对齐 8h 边界、数值尺度化) |
| Liquidation/BBO/News | UNKNOWN(3.0 支持任意 covariate 通道,但语义等价性未验证) |
| 事件驱动非规则采样 | REQUIRES_TRANSFORMATION(规则网格重采样) |

## 4. JEV_DECISION_QUALIFICATION_AUDIT

```text
仓库证据 = 零(src/docs 全检索无 "Jev")
→ Jev 的 input/output/reasoning/determinism/version binding 全部 UNKNOWN
架构角色只能从本指令定义出发设计(见 ADR):Decision/Qualification 消费层,
  消费 ForecastArtifact + market context + evidence,输出 DecisionArtifact;
  绝不产生 TradeIntent,绝不替代 Qualification/Certification authority。
determinism 前提(若 Jev 含 LLM 组件):temperature=0 固定、版本/权重绑定、
  输入 fingerprint 绑定、决策可 replay —— 否则不可进入 Evidence 链。[INFERENCE]
```

## 5-7. Contract Proposals(见 ADR 全文)

- **ForecastArtifact**(REQUIRED):forecast_id/model_id+version/as_of(=provider
  received_time 语义)/symbol/venue/input_window/horizon/value/direction/quantiles/
  input_fingerprint/forecast_fingerprint/created_at。
  FORBIDDEN:任何直接指向 TradeIntent/position 的字段。
- **DecisionArtifact**(REQUIRED):decision_id/research_unit_ref/forecast_refs/
  evidence_refs/decision/qualification_state/rationale/model binding/fingerprints。
  FORBIDDEN:直接交易字段、绕过 Qualification 的 promotion 语义。
- **PT Contracts**(与 `received_time <= entry_time` 同源):
  Forecast PT = data_availability_timestamp(= 输入数据 received/availability time)
  ≤ forecast_created_at ≤ entry;Decision PT = 决策可见集(全部 input fingerprints)
  在 entry 前固定;Evidence PT = 决策/预测一旦进入 OOS 评估,其 model/version 不可回改。

## 8-9. Boundary & 三方案

| Boundary | Owner | Authority |
|---|---|---|
| Data→Forecast | Forecast Foundation Layer(新) | Forecast PT Contract |
| Forecast→Decision | Decision Layer(新,Jev) | Decision Contract |
| Decision→Evidence | Research(既有 M2 形态) | 既有 governance |
| Evidence→Qualification→Candidate→Certification→Production | **全部既有,零修改** | 既有 authority |

三方案(A Loose Coupling / B Research-Native / C Shared Forecast Foundation)
比较与失败模式见 ADR。核心 trade-off:
- A:治理最简、可逆性最高,但每 hypothesis 重复 forecast 计算;
- B:与现有 Research Unit 生命周期同构,治理衔接最自然,forecast 层被 unit 边界隔离;
- C:共享基础最经济,但一个模型缺陷会污染全部 hypothesis(耦合风险)+ 3.0 license
  非商业限制使 C 在生产侧不可行。

## 10. FAILURE_MODE_MATRIX(关键失败模式)

| 失败模式 | 触发 | 缓解 |
|---|---|---|
| Forecast look-ahead | as_of 混用 exchange/created time | PT Contract + data_availability_timestamp |
| 模型版本漂移 | 未绑定 model_id/version | Artifact fingerprint 绑定 |
| Decision 不可 replay | LLM 非确定性 | temp=0+seed+input fingerprint+全量记录 |
| License 违规 | 3.0 权重进入生产 | Forecast 层 research-only;生产用 ≤2.5 或替代 |
| 绕过 Qualification | Decision→TradeIntent 直连 | Contract FORBIDDEN 字段 + governance 检查 |
| 倒灌 live 结果为 OOS | 测量结果混入历史 evidence | 严格 evidence_role 分离(既有语义) |

## 11. HUMAN_DECISION_MATRIX / 12. Next Gates

```text
D1: Forecast Foundation 采纳与否(TimesFM-3 research-only vs 2.5 Apache 全用)
D2: Jev 采纳与否与其 determinism 契约
D3: 架构选项 A/B/C 选择
D4: RCS-14(Forecast Foundation Validation)与 RCS-15(Decision Validation)授权
```

## 13. UNKNOWN / GAP REGISTER

1. Jev 系统本体(接口/模型/确定性)= UNKNOWN,需 Human 提供 spec 或代码;
2. TimesFM-3 精确 context/horizon/quantile 参数 = UNKNOWN(README 未列;需模型卡);
3. CHD OI 3.0-license 是否覆盖 "research use at a commercial entity" = UNKNOWN(HUMAN/LEGAL REVIEW);
4. M2 ResearchRunStore 连接 gap 保持(不在本 Sprint)。
