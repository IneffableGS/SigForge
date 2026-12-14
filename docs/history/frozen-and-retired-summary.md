# 已冻结模块与已退役运维手册历史总结

> **文档角色**：提炼并替代已进入 `FREEZE-2026-11-05` 的 `docs/forecast/`（4 份）、已过时的 `docs/` 根目录零散说明（`binance-451.md`、`l7-retrain.md`、`platform-arm.md`）、早期架构指南 `docs/architecture/2026-08-25-current-architecture-guide.md`，以及 `docs/ops/` 中 19 份已退役或阶段性历史运维手册。

## 1. Evidence Freeze（`FREEZE-2026-11-05`，有效期至 `2027-01-31`）

依据 `docs/governance/2026-11-05-evidence-freeze-decision.md`（及 `CHG-2026-12-006`），以下模块**停止开发、不接入主线**，在到期前保留源码受治理边界保护，到期无正向证据后由所有者批准统一移除：

- **AI 决策与叙事管线**：`layer3_research/`、`layer3_scenario/`、`layer4_decision/`、`layer6_memory/`、`intelligence/`、`research_advisory/`、`plugins/`、`layer2_graph/`、`application/{decision_pipeline,profile_router,factory_cognitive}.py`、`application/strategy_engine/`。
- **无资格预测模型（原 `docs/forecast/` 安装文档已清理）**：`layer2_forecast/models/{kronos,chronos2,timesfm_runtime,timegpt,ml_direction,event_market,macro}.py`、`regime_router.py`、`regime_engine_v3.py`。
  - **例外**：HAR-RV 波动率风险模型（`layer2_forecast/volatility*.py`、`application/volatility_sizing.py`）**不在**冻结范围内。
- **未评估自适应与 Freqtrade 桥**：`layer7_evolution/bandit/`、`layer7_evolution/online_governance.py`、`layer7_evolution/alpha/{optimizer_run,decision_service}.py`、`freqtrade/`。

## 2. 已退役的运维流程与历史 Runbook 摘要（原 `docs/ops/` 清理 19 份）

| 历史主题 | 原覆盖范围 | 退役 / 替代原因 |
|---|---|---|
| **Classic Testnet & Native Soak 14d** | `native-shadow-testnet-live-runbook.md`、`native-soak-{14d,auto,daily-checklist,metrics,restart-drill}.md`、`pilot-p2-demo-runbook.md`、`pilot-p3-p4-mainnet-runbook.md` | Classic Testnet 已正式退役（fail-closed, rc=3）；14 天 Soak 阶段性演练已结束；故障日志 `native-soak-incident-log.md` 因被 `tools/ops/incident_collector.py` 引用而保留 |
| **BookTicker 7 天 Spike & NSSM / Phase 13** | `bookticker-{7-day-spike,forward-mainline,nssm-service}-runbook.md`、`phase13-long-running-ops.md`、`reboot-sleep-drill.md` | Phase 13 面板积累已正式退役（`HG-AUDIT-1025-10`）；BookTicker Spike 已结案；当前离线恢复与观察节点部署由 `docs/ops/offline-recovery.md` 与 `deploy/rc/README.md` 权威覆盖 |
| **旧模型治理与周期任务** | `ensemble-governance-runbook.md`、`model-governance-runbook.md`、`model-lifecycle-runbook.md`、`factor-pipeline-cron.md`、`experiment0-watcher-runbook.md`、`notification-layers.md` | 多模型集成与旧定时任务已被方向 A（组合孵化 + 受控研究工作台）及冻结决策替代；核心门禁仍保留 `model-admission-runbook.md`、`promotion-control-plane-runbook.md`、`hitl-gate-runbook.md`、`observability-runbook.md` |

## 3. 原 `docs/` 根目录零散说明归并要点

- **Binance 451 地域限制（原 `docs/binance-451.md`）**：CI 机房直连 `api.binance.com` 会触发 HTTP 451，因此联网测试标注 `@pytest.mark.network` 并在设置 `CI=1` 时自动跳过（详见 `CLAUDE.md`）。
- **Windows ARM64 环境（原 `docs/platform-arm.md`）**：ARM64 下 `chromadb`/`pyarrow` 缺少预编译 wheel，完整测试与服务使用 x64 `.venv`，ARM64 研究环境说明见 `docs/ops/arm64-research-env.md`。
- **L7 自动重训（原 `docs/l7-retrain.md`）**：对应 `ml-direction` 旧预测层定时重训，已随 `FREEZE-2026-11-05` 停止演进。
