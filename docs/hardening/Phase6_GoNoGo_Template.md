# Phase 6 Go/No-Go Decision Document

> **用途**：进入 Small Capital Live 实盘前的书面批准文件。
> 使用 `sig-forge admin live-gate BTC/USDT --save` 生成 Gate 证据包附件后填写本文档。

---

## 基本信息

| 字段 | 内容 |
|---|---|
| 决策日期 | |
| 决策人 | |
| 审查周期 | （e.g. 2026-07-28 ~ 2026-08-28，30天观察窗） |
| 交易对/品种 | |
| 初始资金上限 | （Hard Rule: 未扩大前维持书面批准值） |
| Gate 证据包文件 | Phase6_Gate_Evidence_YYYYMMDD_HHmmss.md |

---

## 前置条件核查

| Phase | 验收状态 | 备注 |
|---|---|---|
| Phase 1 — Execution Truth | [ ] PASS / [ ] FAIL | |
| Phase 2 — Safety Control Plane | [ ] PASS / [ ] FAIL | |
| Phase 3 — Risk Management | [ ] PASS / [ ] FAIL | |
| Phase 4 — Operational Reliability | [ ] PASS / [ ] FAIL | |
| Phase 5 — Research Trust | [ ] PASS / [ ] FAIL | |
| live-preflight 技术就绪 | [ ] PASS / [ ] FAIL | |

---

## live-gate 验收结论

> 将 `admin live-gate --json` 的 verdict 填入此处。

- **Verdict**: [ ] GO  [ ] NO-GO  [ ] CONDITIONAL
- **FAIL 项数**:
- **WARN 项数**:
- **SKIP 项数**:

---

## 观察窗约束（Go / Conditional 专用）

| 约束 | 值 |
|---|---|
| 观察窗长度 | 天 |
| 最大单日亏损 (DailyLoss Stop) | % |
| 最大持仓规模 | |
| Kill Switch 测试完成 | [ ] 是 / [ ] 否 |
| 无解释 Truth/Risk 事故 | [ ] 是 / [ ] 否（事故记录见附件） |

---

## No-Go 条件（任一触发即立即停止）

- [ ] Truth 准确率低于配置阈值且未修复
- [ ] 风险模块（DailyLoss / StopLoss）未能正常拦截
- [ ] Kill Switch 无响应
- [ ] 出现未解释的仓位/成交差异
- [ ] 观察窗内累计亏损超过批准上限

---

## 决策

| | |
|---|---|
| **最终决策** | [ ] GO  [ ] NO-GO  [ ] CONDITIONAL（附条件见下方） |
| 附加条件 | |
| 下次复审日期 | |
| 签字/确认 | |

---

## 变更记录

| 日期 | 变更 | 原因 |
|---|---|---|
| | | |

---

*本文档归档于 docs/hardening/，依据 Production Hardening Roadmap v2 Hard Rule 4：未完成 Phase 6 Go，不得扩大资金。*
