# WP-0.6 剩余 ADR + WP-0.7 Dual-Track / Provenance 设计

**日期:** 2026-07-18  
**状态:** 已落地  
**工作流:** brainstorming → writing-plans → 已执行  
**用户确认:** 范围 B + 文档拆分 A + 设计摘要一次确认

---

## 1. 目标

完成 ADR Bootstrap 0008–0012 Accepted，并发布 Dual-Track 与 Data Provenance 政策，满足 Roadmap E0.5 / E0.6 剩余项（Exit 签字属 WP-0.8）。

## 2. 交付物

| 路径 | 职责 |
|---|---|
| `docs/adr/0008-central-orchestrator.md` | 中心化 Orchestrator |
| `docs/adr/0009-analyze-vs-workflow.md` | Analyze vs Workflow |
| `docs/adr/0010-ubiquitous-language-core-terms.md` | 统一语言裁决 |
| `docs/adr/0011-benchmark-policy.md` | Benchmark 政策 |
| `docs/adr/0012-adr-and-phase-gates.md` | ADR 与阶段门禁 |
| `docs/architecture/dual-track-policy.md` | 双轨纪律全文 |
| `docs/architecture/data-provenance-rules.md` | 数据血统规则 |
| `docs/adr/README.md` | 0008–0012 → Accepted |
| 指针 | Language Pack / Constitution 短句 |

## 3. 非目标

- 改 `src/`；WP-0.8 Exit Report 正式签字页  
- 实现 parity 自动化或 DataGate 改造  

## 4. ADR 要点

见会话设计摘要：0008 拒 Swarm；0009 Analyze 主路径；0010→Language Pack；0011 只借原则；0012 门禁流程。

## 5. Dual-Track 必须含

主路径 / 旁路 / parity / live 禁止点 / 与 compare 关系。

## 6. Provenance 必须含

降级可观测；禁静默污染；交叉 ADR-0006 / DataGate。

## 7. 成功标准

1. README 0001–0012 全部 Accepted  
2. Dual-Track 与 Provenance 文件可独立执行叙述  
3. 无 `src/` diff  
