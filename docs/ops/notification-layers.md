# SigForge Notification Layers（WP-06 文档收口）

> 更新：2026-08-07。本文档记录当前三套通知实现的职责边界与最小公共契约，
> **不做代码合并**。N3 与 N1 的 Feishu client 重复为已知项（见下文）。

## 最小公共契约（文档级，非强制接口）

```text
deliver(message) -> {"ok": bool, ...}
  - 失败 MUST 写日志（绝不静默，WP-04/05 已强制）
  - 失败 MUST NOT 影响交易状态（不重试执行、不修改 Truth/Safety）
  - 任何通知通道 MUST NOT 绕过 RiskGuard / ApprovalPolicy / OMS
```

## N1 — Production notification path

- 模块：`src/sigforge/notifications/feishu.py`（`FeishuNotifier`）+ `feishu_app.py`（`FeishuAppClient`）
- 职责：交易/分析/告警/审批消息的**生产投递**；WP-04 已加入失败日志；WP-05 watchdog 告警复用
- 调用方：`api/app.py`、`application/alerts/watch_service.py`、`cli/analysis.py`、`cli/admin.py`、`scripts/ops/watchdog.py`
- 配置：`FEISHU_APP_ID/SECRET/CHAT_ID` 或 `LARK_WEBHOOK_URL`（`ProviderEnvSettings`）

## N2 — Ops / observability / audit plane

- 模块：`src/sigforge/layer5_execution/ops/notifier.py`（`Alert` / `NullNotifier` / `FileNotifier`）
- 职责：执行面运营告警（truth / safety / heartbeat / api-failure）的结构化告警与审计落盘；
  `OpsReliabilityService` 通过 `ops_alerts_v0` flag 门控投递，审计始终开启
- 调用方：`OpsReliabilityService`、tests
- 边界：N2 是 ops 平面抽象，不直接发飞书；如需飞书投递由上层适配

## N3 — Soak / operational tooling

- 模块：`tools/ops/notify.py`（`OpsNotifier`）+ `tools/ops/notify_config.py`
- 职责：soak/批处理通知（Feishu 应用机器人 / webhook / SMTP）；独立于 `src/sigforge`
- 调用方：`scripts/ops/daily_check.py`、`scripts/ops/restart_drill.py`、`scripts/ops/preview_feishu_dashboard.py`
- 配置：env（`FEISHU_*`、`SOAK_FEISHU_WEBHOOK`、`SOAK_SMTP_*`）
- **已知重复（future consolidation candidate）**：`OpsNotifier._tenant_access_token` /
  `_send_feishu_app` / `_send_feishu_webhook` 与 N1 的 `FeishuAppClient` / `FeishuNotifier`
  语义重复，配置源不同；**本轮不合并**，仅在需要时通过 adapter 收敛（需单独批准）

## 职责边界规则

```text
N1 = 生产交易/审批/告警消息投递
N2 = 执行面运营告警与审计
N3 = soak/批处理工具通知
禁止：任何通知通道直接下单 / 绕过风控 / 修改交易状态
```
