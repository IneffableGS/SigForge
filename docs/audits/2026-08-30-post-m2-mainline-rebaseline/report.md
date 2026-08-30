# Post-M2 Mainline Re-baselining Audit（2026-08-30）

* 模式：只读架构审计；无代码/治理文档修改。
* 依据：HEAD `2593b32` 真实仓库状态、Master Execution Guide（APPROVED）、
  Current Technical Direction（2026-08-30）、M2 closure 链
  （`97b33fd`/`a399569`/`2593b32`）、Track 1/3 checkpoints、P5 state、
  Alpha/Candidate 状态 evidence。

---

## Part 1 — Repository Reality

### Git / Frozen / WIP

* HEAD `2593b32`（branch `master`，ahead origin/master 64，未 push）；staged=0。
* USER WIP 3 件原样（`e2e_report.json`、`native-soak-incident-log.md`、
  `chd_build_canonical.py`）；untracked 为既有集合。
* Frozen Zone（Master Guide、CTD、h-xsec closure、evaluator/validation/gate、
  `data/r3_window`、P5 continuity）：0 diff。

### 关键 commits（近 50）

* M2 closure 链：`97b33fd`（final execution closure）→ `a399569`（mainline
  closure/impact）→ `2593b32`（approved closure）。
* M2-B/M2-C：`2cd34c8`（validator pu-chain 更新）、`a1767d1`（official reply
  review）、`995b2d2`（validator re-validation evidence）。
* Track 1/3 执行：`92fe1c1`（双 plan）→ Track 3 `4b61286..f9e0807`（evidence
  platform + OI/basis infra）→ Track 1 `33701ed..02496c0`（hardening）→
  `fb83dad`/`f70534e`（双 checkpoint）→ `52bcdcc`（fixes checkpoint）。
* 治理：`c663ca6`（Master Guide APPROVED）、`8087e21`（CTD/North Star）。
* M2 前期：`d9ab514`（bookTicker sizing，SUPERSEDED）、`f69852b`（API-first
  feasibility）、`86075f2`（Phase1+Phase2 FAIL-CLOSED）、`f6cf291`（M2-J
  candidate PROPOSED）等。

### Track / Phase / System 状态

| 项 | 状态（证据） |
| --- | --- |
| P5 | `P5_IN_PROGRESS`；day-0 `2026-08-28T14:43:25Z`；qualifying [08-28,08-29]；pending [08-30..09-03]；target 09-04（`p5_continuity_state.json`） |
| Track 1 Hardening | `HARDENING COMPLETE / P5 PENDING_TIME_WINDOW`（`track1-execution-checkpoint`） |
| Post-P5 Readiness | `INCOMPLETE`（2/7 qualifying；`post-p5-production-readiness-audit/audit.json`） |
| Track 2 / M2 | `M2 = BLOCKED / FAIL-CLOSED`（`m2-approved-closure`）；M2' 未创建 |
| Track 3 / Evidence Platform | `COMPLETE`（31 tests；shared evidence/verifier/L0-L5/OI-basis infra-only；`track3-execution-checkpoint`） |
| Alpha lifecycle | 11 个 Research Unit 全部 CLOSED/REJECTED（R3、R4、wave2c、SOL-6h、H-XSEC×2、H-FUNDREV、H-VOLX、H-LIQX、H-OFLOW、M2） |
| Candidate / promotion | `CERTIFIED_CANDIDATE = NONE`；`REAL_TRADING_ELIGIBLE = FALSE` |
| Production readiness | P1–P4 spine LIVE VERIFIED（`p5_pilot_readiness.json`）；R2 COMPLETE；R3 COMPLETED-NO-CANDIDATE；R4–R7 NOT REACHED |
| Execution / OMS | layer5 OMS/truth/recovery/close-fee 修复（TEST VERIFIED；无真实交易） |
| Safety control plane | preflight 全旗、alerting contract、restart/recovery dry-run、credential isolation（TEST VERIFIED；live drill REQUIRES_SANCTIONED） |
| Evidence infrastructure | `research_data/evidence.py`、`verify.py`、`official_metrics.py`、orderflow finalize 共享指纹 |
| 数据能力 | OHLCV/funding（cryptohftdata long-window / r3_window / production_alpha）、orderflow aggTrades 1159/1159、OI/basis infra-only、BBO（closed）、bookTicker（superseded） |

---

## Part 2 — Architecture Re-baseline

1. **SigForge 当前是什么系统**：一套 evidence-first、fail-closed、frozen-contract
   治理下的加密交易研究→生产就绪系统：冻结治理层（Guide/Gates/CTD）+ Research
   Plane（预注册研究单元，当前 11 个全部关闭）+ Production Plane（P5 连续性、
   OMS/执行脊柱、安全控制）+ Evidence Platform（横切工具）。当前无
   CERTIFIED_CANDIDATE、无真实交易。
2. **当前真正 Production Mainline**：Track 1 —— P5 连续 soak 日检（08-30..09-03）
   → 独立 verifier（problems=[]）→ Post-P5 Production Readiness Audit；
   Production Hardening 已完成。它是一条“连续性+就绪”主线，不是交易主线。
3. **Research / Production 边界**：Research = prereg → Discovery → Gate →
   Robustness → Replication → Certification → `CERTIFIED_CANDIDATE`；Production =
   P1–P5 脊柱 + 安全 + Handoff（R4–R7，仅 Candidate 出现后 + 人工 Live
   Authorization）。边界由 `CERTIFIED_CANDIDATE` 与既有 Gate 强制执行；Research
   失败不跨边界。
4. **Production hard dependencies**：P5 连续性证据、执行脊柱（OMS/truth/
   recovery/flat/safety）、credential isolation、preflight、alerting、evidence
   完整性、frozen Gate 语义。**不包含** M2/BBO。
5. **Optional research capabilities**：BBO（closed）、OI/basis（infra-only）、
   orderflow（数据完整但 H-OFLOW 已 closed）、未来任何需批准的新 family。
6. **Candidate → CERTIFIED_CANDIDATE → Handoff 真实主链**：Research Unit prereg
   → Discovery（primary Gate n≥50 / net>0 / CI-low≥22bps）→ Robustness →
   Replication → Certification machinery → `CERTIFIED_CANDIDATE` → M4 Handoff /
   R4–R7 → 人工 Live Authorization。当前无候选，链在治理层存在但休眠。
7. **当前真正 North Star**：2026-08-30 CTD 三轨（Track 1 Production Reliability；
   Track 2 Research-to-Candidate gated；Track 3 Evidence Platform）+ P0–P4 优先级。
   M2 closure 后 Track 2 唯一单元关闭 → Track 2 休眠。
8. **已完成/关闭/废弃/superseded**：completed=P1–P4、R2、canonical OHLCV/
   funding、orderflow 数据、Track 3；closed=11 个 Research Unit（含 M2）；
   superseded=bookTicker BBO 线（`d9ab514`）、M2-A.2 storage 线、旧 06–08/2026
   roadmap/design（North Star §6 已 marking 规则）。
9. **仍具 current guidance 意义的文档**：Master Execution Guide（frozen 治理骨架；
   §4 M2 描述已过时）、CTD 2026-08-30（原则有效；Track 2 状态过时）、Track 1/3
   plans + checkpoints、P5 continuity state、production alpha contract 文档。
10. **已成 historical record 的文档**：M2 全系列（M2-A..M2-J + closure）、
    bookTicker sizing、alpha landscape audit（快照）、旧 design/roadmap
    （06–08/2026）、2026-08-30 旧 CTD（若被新 CTD 取代）。

---

## Part 3 — Current Technical Direction Assessment

审计对象：`docs/superpowers/specs/2026-08-30-sigforge-current-technical-direction.md`
（未修改）。

* **仍然有效（architectural principle）**：三轨独立；Production Handoff / R4–R7 /
  REAL_TRADING_ELIGIBLE 仅依赖 `CERTIFIED_CANDIDATE`（与 M2 成败解耦）；L0–L5
  与 L2≠L3≠L4；Gate/fail-closed 不变；supersession 规则；Track 3 不依赖 Track 2。
* **已过时（状态）**：Track 2 “M2 BLOCKED / SEMANTICS_UNRESOLVED /
  WAITING_FOR_EXTERNAL_CONDITION”；“M2-B 解决 → M2-J 批准 → acquisition”的
  待执行链；§7 P2 优先级（M2 acquisition gated）已无对象。
* **与 M2 closure 后真实状态不一致**：§5 “M2 外部阻塞隔离（等待官方回复）”
  ——实际为 FAIL-CLOSED 终结（非等待）；§1 Track 2 现状行——已由 closure 记录取代。
* **仍可作为 architectural principle**：research capability failure must not
  block production（目前为隐式，需在新 CTD 显式化）；evidence/gate/contract
  作为横切治理。
* **只能作为 historical decision record**：CTD 中 M2 当前状态/等待描述、P2
  优先级、以及作为 2026-08-30 时间点的三轨快照本身。
* **缺失**：Research Capability Admission Gate；Track 2 休眠定义；candidate-less
  主线的明确定义；M2 closure 先例；evidence platform 作为横向层。
* **是否应创建新 CTD**：**是**（post-closure re-baseline）。
* **旧 CTD 如何保留**：作为 v1/历史决策记录保留原文件（不删、不改），新 CTD
  以新文件（v2）发布并显式 supersede 旧 CTD 的当前方向角色。

---

## Part 4 — Mainline Redefinition（A NOW / B NEXT / C LATER / D CLOSED / E BLOCKED / F DEFERRED）

| 项 | 分类 | 说明 |
| --- | --- | --- |
| Track 1 / P5 | **A NOW** | 08-30..09-03 日检窗口 + 独立 verifier + Post-P5 Readiness（时间关键，不可等） |
| Track 3 / Evidence Platform | **A NOW / D** | 已批准 plan 执行 COMPLETE（D）；作为横切使能（A/B）持续复用 |
| Production readiness | **A NOW** | Hardening 完成；Post-P5 readiness audit 待 7 日 |
| Alpha lifecycle | **D CLOSED / E BLOCKED** | 现有 11 单元全部关闭；新单元需人工批准（E） |
| Candidate certification | **E BLOCKED（休眠）** | 无候选；链在治理层存在 |
| Production Handoff（R4–R7） | **F DEFERRED** | 仅 CERTIFIED_CANDIDATE 出现后 |
| Live safety | **B NEXT** | TEST VERIFIED；live drill 需 sanctioned 批准 |
| Research capabilities（OI/basis） | **B NEXT（infra）→ 研究使用需 Gate** | infra 已就绪；research 使用需 §8 批准 |
| M2 | **D CLOSED** | FAIL-CLOSED 收口 |
| Future M2' | **F DEFERRED** | 新 contract + 新 Gate；当前不创建 |
| 其他研究路线（liquidation/cross-venue） | **C LATER** | DATA_MISSING；仅在有数据契约后评估 |

---

## Part 5 — New CTD Design（仅大纲，不写正文）

建议结构（按真实状态重组，非机械照搬）：

1. Executive Direction —— 当前阶段=production readiness 主线；research 休眠；
   evidence platform 横切。
2. Current Reality（2026-08-30 快照）—— P5、11 closed research units、M2
   closure、CERTIFIED_CANDIDATE=NONE。
3. Architectural Principles —— 显式：“research capability failure must not
   block production”；CERTIFIED_CANDIDATE 为 Handoff 唯一上游；evidence/gate/
   contract 横切；fail-closed；frozen governance。
4. Production Mainline —— P5 → verifier → Post-P5 Readiness →（休眠）Handoff。
5. Research / Production Boundary + Research Capability Admission Gate（propose
   → feasibility → contract freeze → prereg → discovery → close；M2 为先例）。
6. Evidence Model（L0–L5；L2≠L3≠L4）。
7. Alpha Lifecycle & Candidate Chain（休眠定义）。
8. Current Roadmap（A–F 分类，见 Part 4）。
9. Current Gates & Frozen Zones（不复制 Master Guide 正文，只引用）。
10. Decision Log（M2 closure、bookTicker superseded、Track 3 complete…）。
11. Definition of Done（阶段级）。
12. Immediate Next Actions（P5 日检；Post-P5 audit；CTD 批准后执行 Track 1/3
    剩余项；不启动新 research unit）。

---

## Part 6 — Key Architecture Questions

1. **M2 失败是否改变总体架构**：否——M2 是“research capability failure 不阻断
   production”的首次实证，验证而非改变既有解耦。
2. **是否将“research capability failure must not block production”上升为正式
   principle**：**是**（写入新 CTD；当前仅隐式）。
3. **是否把 Research Plane 设计为可插拔能力**：**是**——capability admission
   gate + 生命周期（propose/feasibility/contract/prereg/discovery/close）。
4. **是否把 CERTIFIED_CANDIDATE 作为 Production Handoff 唯一上游资格**：**是**
   （既有治理已如此；新 CTD 重申，无其他路径）。
5. **是否把 Evidence Level / Gate / Contract 作为横切治理层**：**是**——evidence
   platform 已建（Track 3），新 CTD 显式化为横向层。
6. **当前是否还有类似 M2 的路线可能错误成为主线 blocker**：无活跃对象；风险在
   治理漂移（Master Guide §4 仍把 M2 列为“唯一 Research Unit”——frozen 不改；
   OI/basis 若误作 research 可能重蹈）→ 由 admission gate 防止。
7. **是否需要统一 Research Capability Admission Gate**：**是**（建议在新 CTD
   定义；能力建设≠主线依赖）。
8. **Production Mainline 是否可简化成一条明确链路**：**是**——P5 连续性 →
   Post-P5 Readiness →（休眠）Candidate → Handoff；其余为 research/evidence
   platform 支撑。

---

## Part 7 — Final Conclusions

1. 旧 CTD 是否仍具 Current Guidance 意义：**部分**——原则/边界/证据/治理部分
   有效；Track 2/M2 状态部分过时（历史）。
2. 是否应创建新 CTD：**是**。
3. 新 CTD 正式名称建议：`docs/superpowers/specs/2026-08-30-sigforge-current-technical-direction-v2.md`
   （旧文件保留为 v1/历史）。
4. 新 CTD 核心问题：post-M2 re-baseline；Track 2 休眠；research capability
   admission gate；显式“research 失败不阻断 production”；candidate-less 主线；
   evidence platform 横切；防未来 M2 式 blocker。
5. 新 CTD 与 Master Guide 边界：Guide=frozen 治理骨架（阶段 M1–M4、Gate、stop
   policy、DoD、frozen zones，不随 re-baseline 修改）；CTD=living 技术方向
   （当前架构/原则/路线/边界，可在 re-baseline 时更新替换）。
6. 新 CTD 与 North Star 边界：旧 CTD 即当前 North Star；新 CTD 成为新 North
   Star（方向角色 supersede；旧文件保留为决策记录）。
7. 新 CTD 与 Roadmap/Sprint 边界：CTD=方向与边界（why/where）；roadmap/sprint
   plan=具体任务/时序（what/when，如 Track 1/3 plans）；CTD 不得变成 backlog。
8. 推荐新 CTD 大纲：见 Part 5（12 节，按真实状态重组）。
9. 先写 CTD 还是先继续 Track 1/3：**先继续 Track 1（P5，时间关键、独立运行）与
   Track 3（已 COMPLETE）**；新 CTD 作为并行设计批准项（P5 日检不等 CTD；CTD
   不阻塞 P5；任何新 research unit 必须等 CTD 批准后的 admission gate）。
10. 当前唯一最重要 Human Gate：**P5 收口 Gate**——7 个 qualifying UTC 日全部
    PASS + 独立 verifier `problems=[]` + Post-P5 Production Readiness Audit
    （09-04 后）；其后才可能讨论任何 production 推进。
