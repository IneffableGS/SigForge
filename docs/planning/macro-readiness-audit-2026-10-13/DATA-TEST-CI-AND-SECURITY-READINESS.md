> `DRAFT — NOT APPROVED — PHASE 1 AUDIT OUTPUT`

# Data, Test, CI and Security Readiness — 2026-10-13

## 数据与可复现性

- 身份绑定链完整:DatasetIdentity→ResearchRun(lock)→CanonicalSequence→Evidence→Package→Binding(测试覆盖 33+14 项);
- 时区:全链 UTC(Z/iso);
- **缺口:** 真实数据采集未发生;substrate fixture 为合成(诚实标注);
- 离线可验证:全部门禁逻辑、适配器、store、引擎拒绝路径;
- 需真实数据:C 级以上验证、生产级样本研究。

## 测试/CI

- 规模:**1058 个 test 文件**;本会话验证的 A/B 核心 18 文件 153 passed(本轮复验);
- CI:历史审计(2026-10-10)同 SHA 89 失败×2 矩阵 + 依赖锁缺失(AUDIT_REPORTED,远端现状 UNKNOWN);
- 分层:单元(合同/producer)→ 隔离集成( coordinator/store)→ E2E(未运行,需授权);
- 失败分类:既有 root-cause register 仍有效;本轮 153 套件无失败;
- 质量门槛建议:合同 fail-closed 测试为合并门槛;CI 修复(DEV-00)为一切前置。

## 安全与运维(Frozen Zone 静态核验)

- 密钥:`core/secrets/`(Frozen);凭证经 env(`_credential_source_present` 只查存在性,不读值);
- HITL:C08 强制(production_auto_confirm_forbidden;pending intent 二次读取防替换);
- OMS:唯一 truth 面(Frozen);
- 恢复:ExecutionTruthStartup / compensation queue(幂等);
- **静态可判:** fail-closed 语义、边界隔离、幂等结构;
- **需隔离验证:** 真实重连、部分成交、重启恢复、对账——本轮未执行。

## 本轮零测试执行声明

本阶段为只读审计:未运行任何测试(§7 规则);153 为上轮真实执行记录(本轮以文件存在性+内容核验替代)。
