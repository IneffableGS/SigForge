# SigForge Current Technical Direction / Engineering North Star

* 日期：2026-08-30（UTC）
* 状态：**APPROVED（方向 B，三轨）→ WAITING_FOR_EXECUTION_PLAN**
* 性质：**简短方向纲要（North Star）**。不是 Master Execution Guide 的替代或
  扩写；不改写 Guide 治理骨架（§8 Research Stop Policy、§9 YAGNI、§11 Approval
  Gates、§12 Codex Protocol、§13 Definition of Done）。
* 依据：仓库真实状态 + M2 系列 evidence + First-Principles Technical Direction
  Reframe（brainstorming，已批准方向 B）。
* 生效边界：本文件记录方向与优先级；**不构成任何 acquisition / canonical /
  prereg / Discovery / OOS / 真实交易 / live drill / push/PR 授权**。

---

## 1. 三轨架构

### Track 1 — Production Reliability & Readiness

* 内容：
  1. **M1（P5）**：7×24h 连续 soak 收口（独立日检 + 独立 P5 verifier +
     Post-P5 Production Readiness Audit）；完全沿用既有批准与机制。
  2. **Production Hardening（candidate-independent）**：采用**既有 Production
     Gap Audit 的 A 类项**，不重新大审计。A 类项范围：
     * TCA close-fee / reduce-only `None` limitation 的最小工程修复（仅工程；
       不修改 Gate / evaluator / evidence semantics）；
     * restart/recovery 在目标 profile 下的 test/dry-run 证据补强；
     * monitoring / alerting contract 实现与 evidence；
     * live preflight 对当前目标 profile 的覆盖补强；
     * credential isolation 只读审计/验证（配置级）。
* **边界（明确排除）**：live kill / flatten / watchdog drills（需 sanctioned
  live execution，单独人工批准）；任何 Gate / evaluator / cost / evidence
  semantics 修改；任何真实交易。

### Track 2 — Research-to-Candidate

* 当前唯一 Research Unit：**M2（BBO）**，状态 `BLOCKED / SEMANTICS_UNRESOLVED`，
  外部条件 = CryptoHFTData 官方回复（M2-C 已提交待回复）。
* 后续链路（冻结语义不变）：M2-B 解决 → M2-J Dataset Contract 批准 →
  M2-K Acquisition → Dataset Integrity Gate → prereg → Discovery →
  Candidate Freeze → OOS → Research Evidence/Governance。
* **新 Research Unit 一律走 §8 人工批准**（独立 prereg + 明确失败终点 +
  独立 budget）；禁止事后调整参数/primary/window/symbol 以满足 N。

### Track 3 — Engineering Evidence Platform

* 内容：
  1. canonical dataset 工具链复用/完善（manifest / source hash / fingerprint /
     deterministic rebuild）；
  2. 独立 verifier 模式（runner 内存外重算、逐字段 delta、problems=[]）；
  3. **L0–L5 Evidence 模型推广**到各 canonical 数据集（L2≠L3≠L4；不得以基本
     不变量声称完整性）；
  4. **OI / basis 官方 archive 的 infra-only 采集工程**（确定性下载/校验/
     manifest/fingerprint）——**仅工程，不进入 Research**。
* **边界（明确排除）**：任何研究假设、feature 构造、prereg、Discovery；
  任何 OI/basis 研究使用须先经 §8 人工批准。

---

## 2. 依赖规则

* 三轨相互独立；**M2 外部阻塞不阻塞 Track 1 / Track 3**。
* Production Handoff / R4–R7 / REAL_TRADING_ELIGIBLE **仅依赖
  CERTIFIED_CANDIDATE**（与 M2 成败解耦；BBO 可能 Gate FAIL 而无 candidate）。
* Track 3 不依赖 Track 2；Track 2 的 M2 不依赖 Track 1/3。

## 3. Evidence-first（不变）

* 新 canonical 数据集一律 Model 2（source-object sha256 + manifest + canonical
  fingerprint）；offline rebuild 语义若改变 → PROPOSED CONTRACT CHANGE。
* L0–L5 声明：L0 metadata / L1 schema-parse / L2 book-state invariants /
  L3 event completeness / L4 source completeness / L5 independent cross-validation；
  **L2 ≠ L3 ≠ L4**；`event_time 单调 + bid<ask + qty≥0` 不是完整性证据。
* forward validation 只能证明 forward 窗口一致，不能证明历史完整性。

## 4. Gate / fail-closed（不变）

* Research Gate（n≥50、net>0、CI-low≥22bps）、Robustness、Replication、
  Certification、P1–P5、R2–R7、REAL_TRADING_ELIGIBLE 语义全部保持不变。
* 任何无法证明/无法调和 → `UNKNOWN / UNRESOLVED / FAIL-CLOSED`；不得自行
  放宽 fail-closed 或 update-id gap 校验。

## 5. M2 外部阻塞隔离

* M2-B 状态 = `WAITING_FOR_EXTERNAL_CONDITION`（官方回复），非研究失败。
* 等待期间 Track 1/3 正常推进；M2 不因等待而“冻结整个项目”。

## 6. Supersession 规则

* **废弃**：Binance 官方 bookTicker BBO 提案线（`d9ab514`、M2-A.2 相关）——官方
  daily archive 止于 2024-04，该路径不可行，标记 `SUPERSEDED`（不改原文件内容，
  只在新 evidence/报告中引用）。
* **待统一**：Master Guide §4/§5 中 M2 旧 contract 细节（R2 窗口 × 官方
  bookTicker）与 M2-A.3..J 新路径（CryptoHFTData API-first）——在 **M2-J 批准后**
  统一；本 North Star **不修改 Guide**。
* 旧 roadmap/plan（~90 份 06–07/2026）→ 只读 marking `SUPERSEDED/STALE`，不删除。

## 7. 当前优先级

```text
P0  M1 P5 完成（独立 verifier + Post-P5 Readiness Audit）——运行中、独立
P1  Track 1 Production Hardening（A 类项；逐项独立 execution plan）
P2  Track 2 M2：官方回复 → M2-B 解决 → M2-J 批准 → acquisition（gated）
P3  Track 3 Evidence Platform 卫生 + OI/basis infra-only 采集工程
P4  R4–R7 / REAL_TRADING_ELIGIBLE（仅 CERTIFIED_CANDIDATE 出现后）
```

## 8. 执行前置（当前不执行）

* 本 spec 生效后下一动作 = **逐轨 execution plan（writing-plans）**，每轨单独
  计划与批准；不自动启动任何 Track 1/2/3 工程。
* NO acquisition / NO canonical / NO prereg / NO Discovery / NO OOS /
  NO live drill / NO 真实交易 / NO push/PR / NO 修改 Master Guide、M2 contract、
  Gate/evaluator、P5、Frozen Zone、production code。

---

* 状态：**`TECHNICAL_DIRECTION_APPROVED → WAITING_FOR_EXECUTION_PLAN`**
