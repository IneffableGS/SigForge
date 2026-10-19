# Decision Status and Authorization — HD-07/08/09(2026-10-13)

## 1. 正式编号与映射(以权威登记文件核实)

| 决策包 | HD | 原始问题 | 状态(本轮前) |
|---|---|---|---|
| D-14 | HD-07 | Market snapshot 权威 provider/scope 契约 | OPEN / owner UNKNOWN |
| D-15 | HD-08 | Risk snapshot 权威 provider/provenance | OPEN / owner UNKNOWN |
| D-16 | HD-09 | composition owner 指定 | OPEN / owner UNKNOWN |

映射来源:`human-decision-packet.md`(D-14/15/16 行)、`human-decision-register.md`(HD-07/08/09 行)、`approval-decision-register.md`(PAD-15/16/17)。**与本轮核验一致。**

## 2. 正式签署机制判定(情况 B)

仓库治理证据:
- `human-approval-record-template.md`:要求 APPROVER_IDENTITY/AUTHORITY_BASIS/范围/时间/撤销语义,未填写不构成批准;
- `approval-decision-register.md`:PAD-15/16/17 RESULT 全 UNKNOWN;
- `human-decision-register.md`:HD-07/08/09 owner UNKNOWN,无具名权威;
- 仓库不存在"当前会话用户指令即正式签署"的治理条款。

**判定:情况 B。** 用户本轮已明确表达三项方案选择(A/A/A),登记为**已表达的决策意向**;正式 HD/PAD 签署待补:
1. 审批人身份与权限依据;
2. 按模板填写签署记录(引用本目录实施证据);
3. 在 `approval-decision-register.md` 对应 PAD 行回填 RESULT(由有权主体)。

## 3. 用户方案意向登记(未批准,已实施部分见 IMPLEMENTATION 文档)

- HD-07:方案 A——复用 MarketSnapshot/AnalyzeService 管线,经 `build_market_context` 构造。
- HD-08:方案 A——由既有账户权威来源构造 RiskContext,不引入平行风险权威,不发明限额。
- HD-09:方案 A——coordinator 为唯一正式编排入口。

## 4. 未决(签署时需用户补充)

- 审批人身份/权限依据(三项);
- HD-07:regime 权威来源(现有合同未定义——见 IMPLEMENTATION 文档"阻塞项");
- HD-08:equity 口径与组合 exposure 聚合范围。
