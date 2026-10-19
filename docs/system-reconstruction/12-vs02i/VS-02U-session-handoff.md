# SigForge — Session Handoff（VS-02U 会话交接）

> **类型:** 会话交接文档（面向无上下文的后续会话）。非治理决策、非 DEC、非授权。
> **Baseline:** `master` @ `050e7bf5ec7f3597f35bdd6217ed73b470dd117e` · 2026-10-01
> **写入时状态:** 工作树 modified 19（全部为既有 WIP，非本文档产生）· staged 0 ·
> untracked 149 · Frozen Zone ZERO-DIFF · 未 commit（按要求）
> **环境:** Windows PowerShell · python = `.venv\Scripts\python.exe` · 命令前缀 `rtk`
>（但 `rtk ls` / `rtk grep` 在本机不可用，改用 `Get-ChildItem` / `rg`）

---

## 1. 目标与当前问题

**项目:** SigForge = Crypto Alpha OS，研究链 → 生产链的受控闭环。

**当前任务:** 把假设 **H03**（MA20/50 交叉，trending regime）沿

```text
Research → Evidence → Qualification → Candidate → Certification → Production Strategy Authority
```

推进到"真实 Production Strategy Authority"。

**正在解决的具体问题:** Qualification 四标准 `{oos, robustness, replication, multiplicity}` 中
`replication` 长期**结构性不可达** → `QUALIFIED` 不可达 → 下游（Candidate / Certification /
Production Authority）全部阻塞。

**本会话改变的是问题的性质:** replication 从"能力不存在"变成"能力存在但缺证据"。

```text
核心原则（不可违反）：CAPABILITY EXISTENCE != QUALIFICATION PASS
```

---

## 2. 已完成工作与关键决策

### 2.1 已交付：VS-02U（replication capability，已 CLOSED）

```text
4fe5244  A1/A2   artifact capability      (src/sigforge/application/directional_claim.py)
63a9d3c  A3/A4   verifier + record 复用    (src/sigforge/application/qualification_result_verifier.py)
a0a2576  A5      qualification consumer    (src/sigforge/application/qualification_result_producer.py)
20385ef  Phase B 测试不变量迁移（capability-absence → capability-present-but-fail-closed）
050e7bf  closure record + CHANGE-LEDGER CHG-2026-10-002

验证：聚焦 44 passed / 0 failed · VS-02N 基线 9 套件 256 passed / 0 failed
语义：per-direction · artifact 自带声明式 criterion_status · verifier 独立重算 ·
      指纹/篡改拒绝 · min_samples 绑定（不可降门槛）· legacy artifact 不提升 ·
      缺 artifact / 缺 verification / 指纹不符 一律 fail-closed 到 NOT_RUN
```

### 2.2 已采纳的关键上游决策

| 决策 | 内容 |
|---|---|
| `DEC-VS02D` (`CHG-2026-09-071`) | R1 robustness / R2 replication / R3A 独立验证 共 14 参数；**R2-8 = Temporal only** |
| `DEC-VS02H` + `ADR-0517`(Accepted) | **PASS = CRITERION_SATISFIED**；producer 构造意义、边界验证意义；legacy = 仅兼容证据 |
| `DEC-VS02I` | D6 criterion wiring policy = Option B + 显式 `oos` 归属条款 |
| `DEC-VS02L` | 授权 M1-M3；F4 multiplicity 对账、F5 无 legacy allowance |
| `DEC-VS02S` / `T1` / `T2` | replication 数据范围 / 冻结窗口 / provider-requirement 绑定 / 实现授权 |
| `CHG-2026-10-002` | VS-02U closure 落盘 |

### 2.3 真实状态（实测）

```text
canonical run : data/foundation_runs/vs02c-h03-foundation
                (ResearchRun b50a4cbc… · BTC/USDT 现货 1h · 1000 bars · 2026-08-19T22:00Z→09-30T13:00Z)
LONG           CLAIMED / NOT_QUALIFIED
               {oos PASS · robustness NOT_RUN · replication NOT_RUN · multiplicity NOT_RUN}
SHORT          NOT_CLAIMED / NOT_QUALIFIED

Production Strategy Authority registry
  config/production/strategy_registry.json = {"kind":"production_strategy_registry","version":1,"records":[]}
REAL_TRADING_ELIGIBLE : 派生 FALSE（无 setter）· 真实订单 ZERO
EvidencePackage / CertificationDecision : 未产出
```

---

## 3. 当前阶段、卡点与待决策

**阶段:** VS-02U 已闭环。已完成两份**只读**前置分析（D-R4 Research Unit Admission Review、
H03 Identity Reconciliation Review）——**这两份当时只存在于聊天、未落盘**，新会话看不到，
需要时要求重新生成或另行授权落盘。

### 3.1 阻塞分类（禁止把 B 类包装成 A 类开发任务）

```text
A（能力缺失）
  A-1 真实 OMS 调用接线（VS-01D 边界之后）
  A-2 Evaluation → Evolution → 新 ResearchIntent 回路缺失

B（能力已有、证据缺失）
  B-1 replication 无 canonical 数据集 —— 冻结窗口 [2026-10-01T00:00Z, 2026-11-12T16:00Z)，
      最早 2026-11-12T16:00Z 才可实现（硬时间约束）
  B-2 robustness：H03 只有 1 个 PIT regime 分区 → NOT_RUN（DEC-VS02D §2 已判定）
  B-3 multiplicity：H03 = DECLARED；且没有 production caller 调用 write_criterion_verification
  B-4 / B-5 无 EvidencePackage、未跑 Certification
  B-6 Authority registry 为空（需 CERTIFIED + 人类 grant）
  B-7 D7 / attempt / venue / HITL 无真实授权记录
  B-8 ExecutionTruth / EconomicSample：零真实成交
  B-9 docs/system-knowledge 过期（头部写 VERIFIED_AT_HEAD 6068a87）

C（治理 / 语义）
  C-1 ★ D-R4：H03 无 Research Unit 身份 / LOCK（QUALIFIED 要求 lock 非空，现值为
      no_unit_lock.json 的 sha，而该文书明文声明"不是 LOCK、不是 admission"）
  C-2 ★ H03 身份分叉：2026-09-29 freeze 定义 H03 v1 = SOLUSDT Futures；但 VS-02B/C/D/U
      实际全部运行在 BTCUSDT **Spot** 上，共用字面量 H03-direct-no-unit
  C-3 oos_contract_ref 语义未决（AMB-004 evaluation-contract identity drift / AMB-005 label-hash 引用）
  C-4 Evaluation/Evolution 的 legacy optimizer 默认自动写配置路径需治理注意

D（已关闭）
  replay authority · dataset identity · closed-candle canonical admission ·
  H03 statistical contract v1(冻结) / v2(content fingerprint) · Claim plane(VS-02C 实判) ·
  VS-02H / VS-02I / VS-02L · VS-02U capability · StrategyDecision 唯一入口(VS-01A) ·
  C06 适配 · Frozen Zone
```

### 3.2 待人类决策（H03 Identity Resolution, HD-1..HD-9）

```text
HD-1 身份模型：A(H03=完整身份，含资产) / B(H03=hypothesis family，unit = family × scope) /
     C(其他：C1 仅脚手架 / C2 市场限定前缀 / C3 版本族 / C4 迁移映射表)
HD-2 未跟踪的 2026-09-29 freeze 是否采纳（既有先例判断：**未被采纳、不提供合法 lineage**）
HD-3 family_id 是否允许直接用 "H03"；unit id 命名约定
HD-4 既有 VS-02C/D/U 产物（挂 H03-direct-no-unit）的归属：继续有效 / 重新锚定 / 必须重跑
HD-5 registry H03 的最终地位（backlog 脚手架 vs 正式研究线）
HD-6 SOL futures 线处置
HD-7 h03-v1 / h03-v1b 共用同一 research_run_id (204d74ee…) 的冲突处置
HD-8 是否将 H03 身份分叉登记为 KNOWN-AMBIGUITIES 新条目
HD-9 本裁决与 D-R4 的先后顺序
```

---

## 4. 下一步建议与优先关注

```text
① 最优先（唯一真正阻塞其它一切的）：先裁决 HD-1 / HD-2
   理由：Research Unit 的 Tier 1 data_universe{market,venue,symbols} 是 **immutable**，
        身份未定前撰写 admission 文书可能造成不可回退的身份错误。
② 其次：D-R4 Research Unit Admission / LOCK
   需要 preregistration.md + admission.json + lock.json + Human Gate；
   docs/research 下已有 4 个 admission.json（2 个带 lock.json）作为先例。
③ 可并行（不阻塞、纯文档）：知识层与 ledger 准确性扫尾
④ 硬时间约束：replication 数据集在 2026-11-12T16:00Z 之前不可实现 ——
   在此之前不要启动 replication 测量（只能做准备工作）
⑤ 明确禁止：在 H03 身份未定前创建 unit / LOCK / admission；不要替人类选身份模型
```

---

## 5. 踩过的坑 / 被否定的方向 / 不可违反的约束

### 5.1 已踩的坑（务必避免重复）

```text
P1  git add -u / 整文件暂存会带入无关 WIP。
    实例：050e7bf 提交 CHANGE-LEDGER.md 整文件 → 除新行外还带入 8 行既有未提交行，
    其中 7 行的 Commit 列文字是 "not committed"，现已与实际不符。
    唯一合法更正方式：按 ledger usage rule **追加一行更正**，绝不改写历史行。
    ⇒ 一律逐文件显式 git add <path>；禁止 git add . / git add -A / git commit -am。

P2  全套 pytest 曾 >20 分钟不结束；`rtk pytest -q` 在无 TTY 时无法 Ctrl+C，
    最终按**精确 PID** 终止（不得按进程名 kill，会误杀用户进程）。
    其结果是 **UNKNOWN，不是通过**。

P3  rtk 包装会污染计数（git diff --name-only 计数被多计）→ 核对用裸 git。

P4  apply_patch 不接受未加前缀的空行（空行必须写成单独的一个 `+`）；长文本插入逐行 `+`；
    历史上曾把命令文本误粘进 patch 导致文档被污染。

P5  `rtk ls` / `rtk grep` 在本机失败 → 用 Get-ChildItem / rg；
    PowerShell 中 rg 的输出是字符串，`$_.Line` 为 null（需用 Select-String）。

P6  工作树有 19-20 项既有 WIP 与 149 项 untracked，**全部属于用户**，
    不得 reset / stash / clean / 覆盖。
```

### 5.2 被明确否定的方向

```text
X1  跨市场 replication（R2-8 = Temporal only）；不得创建 ETH 等跨市场 artifact
X2  提升 legacy run-defined artifact（如 cycle-agreement-v1）为 canonical；
    freeze §11.5「旧 run 永不转正」
X3  修改 qualification boundary / criterion 数量 / CRITERION_STATUSES /
    阈值（22 bps · 17 bps · n >= 50 · net > 0）
X4  把"能力已实现"当作"criterion PASS"；不得用代码制造 PASS
X5  把研究门（210 / Claim / Qualification / Candidate）当作生产执行前置
    （docs/system-knowledge/41：仅 CERTIFIED 经 Authority 间接生效）
X6  修改 contracts/ · identity/replay · statistical_contract.py · config/ · data/ · Frozen Zone
X7  擅自裁决 H03 身份、替人类选 Option B/C/D、创建 unit / LOCK / DEC / ADR / roadmap / Wave
X8  用 synthetic fill 伪造 EconomicSample（红线）
```

### 5.3 不可违反的约束

```text
Frozen Zone ZERO-DIFF（必须保持）：
  src/sigforge/layer5_execution · src/sigforge/core/config/binance_env.py ·
  src/sigforge/core/secrets · src/sigforge/application/live_preflight.py ·
  config/small_live · config/soak_demo

只读优先：任何写入前先确认授权范围；不确定就 STOP 并报告证据（不制造确定性）。
不 push（除非明确授权）。
```

---

## 6. 必读文档与路径（精简）

```text
规范 / 宪法
  D:\SigForge\AGENTS.md                                （工程规则 + CodeGraph / RTK 约定）
  docs/architecture/constitution.md
  docs/governance/2026-09-sigforge-development-constitution.md
  docs/governance/2026-09-research-qualification-and-planes.md    （Qualification / Certification 分面）

Research Unit 契约（D-R4 的直接依据）
  docs/governance/2026-09-research-unit-admission-contract-v1.md  （§2.2 两层身份 · §5 artifact · §6 immutable · §8 LOCK）
  docs/governance/2026-09-research-unit-artifact-schema-v1.md     （§4 admission · §5.5 identity_sha256 / lock_sha256）

本链条关键决策（全部已 materialize）
  docs/governance/2026-10-01-vs02d-qualification-criteria-decision.md
  docs/governance/2026-10-01-vs02h-qualification-semantic-boundary-decision.md
  docs/adr/0517-qualification-consumption-semantic-boundary.md    （Accepted）
  docs/governance/2026-10-01-vs02i-criterion-wiring-policy-decision.md
  docs/governance/2026-10-01-vs02l-implementation-authorization-decision.md
  docs/governance/CHANGE-LEDGER.md                                 （CHG-…-071 / -10-001 / -10-002）

VS-02U 证据链
  docs/system-reconstruction/12-vs02i/VS-02U-closure-record.md     （★ 先读这份）
  docs/system-reconstruction/12-vs02i/VS-02U-PREFLIGHT-AUDIT.md
  docs/system-reconstruction/12-vs02i/VS-02T2-replication-implementation-authorization.md
  docs/system-reconstruction/12-vs02i/VS-02T1-replication-window-decision.md
  docs/system-reconstruction/12-vs02i/VS-02S-replication-data-scope-approval.md

H03 身份问题（注意 git 跟踪状态）
  docs/governance/2026-09-29-h03-v1-contract-freeze.md             （★ UNTRACKED，未被采纳）
  docs/system-reconstruction/19-human-decision-package/DIRECTIONAL-CLAIM-H03-HUMAN-DECISION-PACKAGE.md
                                                                    （UNTRACKED，含 B1-a/b/c 选项菜单）
  docs/governance/KNOWN-AMBIGUITIES.md                              （AMB-004 / AMB-005）

边界与不变量
  docs/system-knowledge/41-research-to-production-boundary.md      （研究门 ≠ 执行前置）
  docs/system-knowledge/40-architecture-truth-matrix.md
  docs/system-knowledge/README.md                                  （⚠ 头写 VERIFIED_AT_HEAD 6068a87，已过期）

关键代码
  src/sigforge/application/directional_claim.py             （R1 / R2 artifact producers，:778-920）
  src/sigforge/application/qualification_result_verifier.py （registry :648 · verifier :489 · writer :682 · reader :709）
  src/sigforge/application/qualification_result_producer.py （criterion 分支 :136-155）
  src/sigforge/application/h03_event_claim.py               （HYPOTHESIS_ID / RESEARCH_UNIT_REF :60-61 · symbol 默认 "BTC/USDT" :276）
  src/sigforge/layer7_evolution/alpha/hypothesis_registry.py（H03 定义：资产无关）
  src/sigforge/application/futures_research_identity.py     （★ family 身份 + market scope 分离的既有先例）
  src/sigforge/contracts/qualification_result.py            （四 criteria + 身份独立性声明）
```

---

## 7. 一句话交接

```text
VS-02U 已把 replication 的**能力**补齐并闭环（050e7bf）；当前唯一真正的阻塞是
**治理类**的 H03 **身份分叉**与 **Research Unit 缺失**，两者互相咬合 ——
先由人类裁决 HD-1 / HD-2（H03 是完整身份还是 hypothesis family；未跟踪的 09-29 freeze
是否采纳），再谈 D-R4 的 admission / LOCK；在此之前不要写入任何 unit / LOCK / admission，
也不要启动 replication 测量（窗口最早 2026-11-12T16:00Z 才可实现）。
```
