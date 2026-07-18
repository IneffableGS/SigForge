# ADR-0204: Plugin Host Architecture

- Status: Accepted
- Date: 2026-07-18
- Phase: 2
- Relates: ADR-0011, ADR-0201
- Source: `docs/architecture/SigForge_Target_Architecture.md` §8
- Addresses: GAP-013（多 Registry / Plugin 生命周期未统一�?
## Context

SigForge 已有多处 registry（Research cognition、Forecast models、Data sources、Workflow nodes、Tools 等），扩展点丰富但生命周期与权限不统一，长期会导致：重复发现机制、权限旁路、循环依赖、以及「为抄外部项目塞进超级插件」的身份风险。`architecture.mdc` 要求 **Plugin Everything**，但必须有中枢治理�?
## Decision

采用统一 **Plugin Host Architecture**�?
1. **Plugin Everything�?* 新能力优先以插件扩展（Data/Model/Agent/Risk/Execution 等），而非�?Orchestrator 或引擎内核硬编码�? 
2. **唯一 Host�?* 负责发现、注册、版本、权限、生命周期、健康、审计；旧多 registry 收敛�?Host 适配层后废弃�? 
3. **Plugin SDK�?* BasePlugin、Manifest Schema、Contract Validator、Event Publisher、Logger、Metrics、Config Loader、Lifecycle Hook�? 
4. **Compatibility�?* Plugin / Engine / Contract / Dependency 版本兼容管理�? 
5. **Sandbox Tier�?* Tier0 计算 · Tier1 只读数据 · Tier2 外部 Adapter · Tier3 **禁止交易决策权限**�? 
6. **Dependency Resolver�?* 依赖图、拓扑加载、环检测�? 
7. **Plugin Catalog（预留）�?* metadata、risk level、usage metrics�? 

红线：插�?**�?* Hard Risk 放行权�?*�?* OMS 真相权�?*�?* Broker 旁路；引擎校验插件输出合同�?
## Alternatives Considered

| 选项 | 结论 | 原因 |
|---|---|---|
| 继续�?Registry 并存 | 拒绝作为目标�?| 权限与生命周期不可统一（GAP-013�?|
| 无插件、全内核扩展 | 拒绝 | 违反 Plugin Everything；内核膨胀�?God Object |
| 任意代码热加载无 Manifest | 拒绝 | 安全与审计不可接�?|
| 插件拥有下单/改风控权 | 拒绝 | 破坏 Policy / OMS 边界�?ADR-0002 精神 |
| 整库引入外部插件生态形�?| 拒绝 | ADR-0011；SigForge 主体 |

## Consequences

- **正面�?* 扩展可治理；依赖环可检；与四平面引擎绑定清晰�? 
- **负面�?* Host/SDK 建设成本；迁移期双轨 registry；过度插件化可能增加间接层（须用「引擎保边界」约束）�? 
- **纪律�?* 新增能力默认先问「能否做�?Plugin」，再问「是否改内核」�?
## Phase Applicability

目标�?Phase 2�? 重点落地；Phase 1 可不�?Host，但新扩展不得再发明第三套互不相认的 registry 权威�?
## Review Trigger

- 新增独立 registry 且不接入 Host
- 插件拟覆�?Risk Reject 或直�?Broker
- Dependency 出现环且提案「允许环�?