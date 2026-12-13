# SigForge System Knowledge Base（总入口）

> Knowledge Status: VERIFIED_AT_HEAD · HEAD `6068a87` · 2026-09-28
> 用法（Future Codex Operating Protocol，§22）：读 AGENTS.md → 读本页 →
> 按任务层读对应文档 → 对 HEAD 做增量验证 → 架构变化同步更新本层。

1. SigForge 是什么：Crypto Alpha OS（分析+alpha 闭环+受控执行），见 01。
2. System Map：00（三主线：Research / Production / Governance）。
3. Research 主线：10→15（数据→replay→run→测量→证据→claim→qualification→certification）。
4. Production 主线：20→21（authority→decision→intent→准入链→OMS→venue→truth）。
5. Governance 主线：30（门）+ 32（不变量）+ Frozen（11）。
6. Canonical knowledge：本目录全部（freshness 头为准）；VS-0x 过程文档仅历史。
   本目录以规范名称行文，首次出现时括注历史代号（D7/D8/C06–C08、L1/L2 等）；
   代号与规范名称的对照见 `docs/architecture/naming-conventions.md` §3。
7. 当前 HEAD：`6068a87`（每份文档头有 Last verified HEAD）。
8. 最后验证：2026-09-28（ warmed by VS-01A~VS-02C.1 实跑实测）。
9. 已知 gaps：claim 数据规模（panel 10×210）/ admission 进程 / Evaluation 回环 / cruise（40）。
10. Future Codex：先读知识层再看代码；只验证任务相关事实；变化同步更新； milestones commit；先验证后断言。
11. 量化方法论图谱（方法 → 代码 → 状态）：`QUANT-METHODOLOGY-CATALOG.md`（HEAD `c7eac71`，2026-10-22）。

## 20 问速查（§30）

初衷/全路径/主线/边界/Run/Evidence/Claim/10/210/210≠下单前提/Qualification/
Candidate/Certification/ fills/Authority/Decision/授权与准入链/下单条件/不阻塞项/
执行前提 → 见 01/10/11/12/13/14/15/20/21/41（CRITICAL 答案：NO，证据 41）。

## Research-only vs Production（§31 纪律）

缺实现 ≠ 架构要求。210/Claim/Qualification/Candidate/Certification 状态只约束
Research→Certification 路；执行前提见 41 穷举。证据不足写 UNKNOWN。

## 2026-12-13 增量入口

上方旧版知识快照按各页日期使用。跨框架依据见[六框架及前期演进归档](../audits/2026-12-12-frameworks/README.md)，当前工作树、检验和已知缺口见[本轮阶段验收](../audits/2026-12-13-iteration.md)。运行边界见[恢复与部署前检](../ops/offline-recovery.md)，长期取舍见 [ADR-0518](../adr/0518-research-observation-and-recovery.md)。能力状态以 [PRODUCT](../../PRODUCT.md) 和 [DESIGN](../../DESIGN.md) 的分项日期为准。

[日内增量验收](../audits/2026-12-13-intraday.md)覆盖双窗口动量、配对资金费日历、HAR-RV 概率、增量盘口回放和授权重启测试。其[机器索引](../audits/2026-12-13-intraday-verification.json)以前一轮未提交工作树为基线。

[本地运行与实源验收](../audits/2026-12-13-runtime.md)更新研究候审、公共采集、组合模拟、Linux 回归与版本基线。上文阶段结果按当时版本保留。
