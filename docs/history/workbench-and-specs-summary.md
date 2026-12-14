# 2026-06 至 2026-11 产品规格与工作台实施历史总结

> **文档角色**：提炼并替代 `docs/superpowers/` 下 16 份已完成或已过时的阶段性计划（`plans/`）、早期规格（`specs/`）及 HTML 静态原型。
> **承重保留说明**：以下 2 份被代码/配置直接引用的规格文件保留原路径不动：
> - `docs/superpowers/specs/2026-08-27-cryptohftdata-adapter-design.md`（被 `src/sigforge/research_data/cryptohftdata.py` 引用）
> - `docs/superpowers/specs/2026-11-13-divergence-reversal-study-design.md`（被 `config/research/studies/2026-11-13-divergence-reversal.json` 引用）

## 1. 已退役 / 被替代的早期设计规格（2026-06 – 2026-08）

- **`2026-06-22-sigforge-strategy-v2.md` & `2026-06-23-l2-prediction-engine-design.md`**：早期单币 AI 策略与 L2 预测引擎设想（含 ml-direction / 多 Agent 辩论）。其中无证据预测模型与 AI 辩论管线已于 `2026-11-05` 纳入 `FREEZE-2026-11-05` 冻结待移除；HAR-RV 波动率模型保留并活跃。
- **`2026-08-07-binance-multi-env-credential-isolation-audit.md`**：Binance 多环境凭据隔离设计已完整固化于 `src/sigforge/core/config/binance_env.py`（Frozen Zone）与 `src/sigforge/core/secrets/`（Frozen Zone），classic testnet 已正式退役（fail-closed, rc=3）。

## 2. 已落地的前端与研究工作台演进（2026-10 – 2026-11）

以下计划均已在当前 React 前端（`frontend/`）与 FastAPI bridge（`src/sigforge/api/bridge_*.py`）中落地实现，现状由 [DESIGN.md](../../DESIGN.md) 与 [PRODUCT.md](../../PRODUCT.md) 权威维护：

1. **前端基座与治理诚实性（`2026-10-21` P0–P3）**：
   - 建立五工作台结构（Trading & OMS Cockpit、Research & Hypothesis Lab、Models & Compute、Governance & Audit、Settings & Channels）。
   - 确立轻亮白底精密仪器视觉系统与 “Truth before comfort” 约束（缺失值显示 `--`，状态永不伪装 `PASS`）。
2. **研究与策略工作台及提案闭环（`2026-11-10` – `2026-11-11`）**：
   - 落地 `bridge_research_catalog`（只读研究目录）、`bridge_factor_proposals`（因子提案与停筛）、`bridge_research_authoring`（假设录入、策略/日内/ML/深度序列/挖掘/Holdout/StatArb 7 类一次性受控探索）。
   - 确立“不读未来收益预检 → 所有者二次确认 → 单并发低优先级子进程运行一次 → 自动写入 `exploration_ledger.jsonl`”的防过拟合闭环。
3. **三项治理提案实施计划（`2026-11-04`）**：`cert-v2` 分层认证、冻结单元序列评估修订与月度统一币种标准均已落地，见 [refactor-and-open-issues-summary.md](refactor-and-open-issues-summary.md)。
