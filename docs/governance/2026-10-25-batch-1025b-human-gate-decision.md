# HG-BATCH-1025B — Owner approvals for the follow-up engineering batch

> **Type:** Governance decision record (materialization of a session-level owner decision) + implementation authorization
> **Date (UTC):** 2026-10-25
> **Change Ledger:** CHG-2026-10-026
> **Status:** **APPROVED** — owner decision, 2026-10-25, verbatim:
> “1、可选的新能力都批准执行。 2、已批准、排队中的工程全部批准执行。注意全部完成后再进行全量测试。 3、同意一个 v2 的 4h 面板回填加每日积累，最好增加 1h 和 1d的面板；目前只改电源设置，暂时还没有另外的主机和VPS；成交数据补缺口，你想办法解决，我全权授权你；冻结区里的旧配置你觉得该怎么做，我全权授权你执行；同意你对ETF 数据"过期"规则的修改；目前只有我本人用，暂时不太需要关心前端 API key 是否暴露的问题。 4、ARM64 环境约束文件，同意锁成一致。 5、增加 OI-11 L2 模型的预测能力，如果你也不确定如何做，可以开进行规划、建议。 6、尝试去解决OI-14 analyze 延迟问题。”
> **approved_by:** IneffableGS (repository owner). Drafted by an AI assistant, which only records the decision.
> **Out of scope (unchanged):** protected thresholds (22/50/200/35/3) and `PRODUCTION_MIN_EDGE_BPS`; D7 / C06–C08 / HITL; P5 continuity chain; `EXPERIMENT0_REAL_EXECUTION_ENABLED`; any real order; promotion stages; any Frozen Zone path other than the two named below.

## Approved work

| # | Item | Scope / boundary |
| --- | --- | --- |
| 1 | HG-BORROW-1025 item 2: regime state board | Research/advisory display with invalidation conditions and a warm-up state; never authorizes an intent. |
| 2 | HG-BORROW-1025 item 3: Hyperliquid wallet positioning | Point-in-time collector of public data; a pre-registered hypothesis before any use. |
| 3 | Source health: passive recording of real fetch outcomes | Covers keyed sources without reading credentials; observation only. |
| 4 | Optional capabilities: data-gap report, source-health notifications, source health in analyze reports | Observation and notification only (notifications grant no authority). |
| 5 | Universe v2 factor panels (4h, plus 1h and 1d): backfill + daily accumulation | Panels bound to `binance_spot_v2`; the retired v1 phase13 panel and its evidence are untouched. |
| 6 | Trade-data gap fill | Fill stream gaps from Binance public historical data, labelled with their source, never mixed silently with live rows. |
| 7 | Stale configs in the Frozen Zone | Owner granted full authority. Executed: the dead Bitcoin Magazine RSS URL is replaced by `/feed` in `news_feeds` only, in `config/small_live/sigforge.yaml` and `config/soak_demo/sigforge.yaml` (exception `HG-BATCH-1025-FZ` in `config/governance.yaml`) and in the non-frozen `config/pilot/` and `config/research/experiment0/` configs (not lock-bound). No other key changed. |
| 8 | ETF flow staleness counted in weekdays | `max_age_days` value unchanged (3). |
| 9 | ARM64 constraints: pin `curl_cffi` to the main environment's version | — |
| 10 | OI-11: improve L2 predictive skill, or plan it | A new model enters the default fusion only after `scripts/research/l2_long_history_eval.py` shows skill; promotion stages are not raised by this record. |
| 11 | OI-14: reduce analyze latency | No gate or threshold change. |

Not pursued (owner): a second always-on host / VPS; session authentication for the frontend (single local user).
