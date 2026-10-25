# HG-NOTIFY-EMAIL-1026 — Data-source health alerts by e-mail

> **Type:** Governance decision record (materialization of a session-level owner decision) + implementation authorization
> **Date (UTC):** 2026-10-26
> **Change Ledger:** CHG-2026-10-027
> **Status:** **APPROVED** — owner decision, 2026-10-26, verbatim: “不推送飞书，推送邮箱” (answer to: should data-source failures be pushed immediately, which needs a notification-policy change), followed by “参考……进行QQ邮箱的SMTP配置”.
> **approved_by:** IneffableGS (repository owner). Drafted by an AI assistant, which only records the decision.
> **Amends:** the notification policy of `docs/governance/2026-09-20-notification-human-gate-decision.md` (D3 policy-owned priority; operational → P3 while the mapping is open) for one event type only.

## Decision

1. `data.source_health` events in state `down`, `degraded` or `healthy` (an external data source entering DEGRADED / DOWN, or recovering to OK, as detected by `scripts/ops/probe_source_health.py`) are **P2** (immediate). The evidence rule still applies: without `evidence_ref` the event is P3.
2. Every other operational event keeps the existing fail-closed P3 rule; no other mapping is closed by this record.
3. These alerts go to **e-mail only** (no Feishu). The e-mail channel is `EmailChannelAdapter` (SMTP, standard library), configured by the `smtp` section of `data/notifications/config.json` on the settings page; it follows the same dispatcher path (policy → dedup → delivery ledger).
4. The settings-page e-mail test only connects and logs in; it sends nothing (a test event is P3 and the policy has no bypass).

## Configuration (QQ Mail)

Server parameters pre-filled: `smtp.qq.com`, port 465, implicit TLS, channel disabled. The owner enters the QQ address as user name, the QQ Mail **authorization code** (not the account password) as password, the recipients, and enables the channel. For QQ the sender is always the login account (QQ rejects other From addresses).

## Out of scope (unchanged)

Signal-state rules (HOLD / OPEN / reversal), the 0.60 admission threshold, Feishu delivery for other events, any trading, risk or authority semantics.
