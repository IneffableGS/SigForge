# RCS-15B FINAL REPORT — Jev Runtime Validation via OpenCode Zen

- Date (UTC): 2026-09-25
- HEAD: `e458222b…`(master, ahead 3;worktree 275→277:新增 rcs-15b 工件 + rcs-15 fixture 编码修复;零代码修改)
- Provider chain: SigForge → **OpenCode Zen**(`https://opencode.ai/zen/v1/systemone`)→ TypeSafe Jev 1.13
- 授权: Human 解除环境 blocker(OpenCode Zen + OPENCODE_API_KEY);D-JEV-01..05 APPROVED

## Q1-Q14 速答

| Q | 结果 |
|---|---|
| Q1 OpenCode Zen runtime 可用? | **PASS**(200;官方 provider,key 已配置) |
| Q2 jev-1.13 可调用? | **PASS**(全部请求 200) |
| Q3 Noul? | **PASS**(type=noul;noul=0.49/0.48/0.46/0.44/0.47/0.51 ∈[0,1];无 confidence 字段,与官方一致) |
| Q4 Score? | **PASS**(score=1.89;probabilities {0:.03,1:.05,2:.92} 归一=1.00;confidence=0.83;legend 保留) |
| Q5 Choice? | **PASS**(choice=supportive ∈定义 options;probabilities {supportive:.56,neutral:.23,adverse:.21} 归一=1.00;confidence=0.34) |
| Q6 Run A/B/C 一致? | **NO —— OBSERVED NON-DETERMINISM**(noul 0.49/0.48/0.46;response fingerprints 全不同) |
| Q7 replay 分类 | **B:REPLAY POSSIBLE BUT NON-DETERMINISTIC** → immutable evidence 策略(C 类保存)成立 |
| Q8 resolved model | response.model=jev-1.13;422 echo 证实服务端规范化为 **jev-1.13.0**(requested=jev-1.13) |
| Q9 immutable evidence | **PASS**(每次成功调用完整 envelope 已存 immutable-evidence/) |
| Q10 Temporal contract | PASS(state availability ≤ as_of;request/response timestamps 记录) |
| Q11 ForecastArtifact→Jev | PASS(canonical fixture state 直接构造,无交易语义) |
| Q12 DecisionArtifact 可保存 Jev observation | PASS(validation schema v1-proposal + immutable envelope) |
| Q13 ResearchEvidence compatibility | PASS(与 ForecastArtifact fingerprint 共同绑定可行) |
| Q14 Production/Execution side effects | NONE |

## Failure Validation(§16-17)

```text
invalid question type → 400 {"error_type":"api_usage_error","message":"Invalid request."}
missing state         → 422 Field required(详细 body)
fail-closed 语义确认:Jev failure ≠ negative evidence;≠ default NO
422 echo 额外发现:服务端将 requested jev-1.13 规范化为 jev-1.13.0(resolved model 观察值)
```

## Non-Determinism(核心发现,MEASURED)

同 state(bbcb13d1…)+ 同 question schema(6aad7417…)+ 同 model(jev-1.13)+ 同 provider,
3 次独立调用:noul = 0.49 / 0.48 / 0.46;response fingerprints 全不同。
与前次 smoke(0.49)及 determinism 首轮(0.44/0.47/0.51)一致:
**Jev 响应为 calibrated 分布的独立采样** —— 与官方 consistency cookbook 一致。
→ DecisionArtifact = immutable observation(一次调用 = 一个 observation;重放 = 新 observation)。
注意:该结论限于 OpenCode Zen 观测;TypeSafe native API determinism = UNKNOWN(保留)。

## Probability / Confidence Semantics(实测与官方一致)

```text
Choice probabilities 归和 = 1.00(浮点内);Score 同;Noul p ∈[0,1]
confidence ∈[0,1],与分布形状一致(0.83 集中 / 0.34 分散)
均不得解释为 alpha/盈利/认证概率
```

## Governance Boundary

Jev ≠ Qualification Authority / Candidate Generator / Certification Authority /
Production Authority / TradeIntent / Execution —— 零 shortcut 发生。
DecisionArtifact production implementation = FORBIDDEN(需单独授权,§25)。

## UNKNOWN Updates(RCS-15A register 更新)

```text
resolved model = OBSERVED(jev-1.13.0)
单条答案 determinism = OBSERVED NON-DETERMINISTIC through OpenCode Zen
TypeSafe native API determinism = UNKNOWN(保留)
```

## Final State

```text
RCS-15B = PASS(JEV VALIDATION PASS,依 §24 STATE A:
  Runtime/Schema/Noul/Score/Choice/Immutable evidence/Temporal contract 全 PASS;
  determinism = non-deterministic observed,immutable evidence 策略成立 —— 不降低 PASS 判定)
RCS-16 = NOT AUTHORIZED
H-OI-CASCADE-8H = CLOSED    Candidate = NONE    Certification = NOT RUN
Production = UNCHANGED    Frozen Zone = ZERO-DIFF    NO COMMIT / NO PUSH
```

## Next Human Gate

```text
D-JEV-06 接受 RCS-15B validation result
D-JEV-07 批准 DecisionArtifact-v1 production implementation(需单独授权)
D-JEV-08 授权 RCS-16 / Qualification integration
D-JEV-09 确认 Jev non-deterministic + immutable evidence 策略为长期策略
```
