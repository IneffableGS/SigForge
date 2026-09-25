# H07a Registration — Evidence Checkpoint

> **Type:** Governance registration checkpoint（仅 H07a draft→approve；未改代码/配置/凭据；未采集数据；未做任何 IC/验证；未 commit/push）
> **Date:** 2026-08-11
> **HEAD:** `cd98e47`（Wave K 收口后；本 checkpoint 不产生新 commit）
> **前置:** [2026-08-11-p0-a-hypothesis-discovery.md](./2026-08-11-p0-a-hypothesis-discovery.md)（Rank 1 = H07a 推荐）＋ 用户批准指令

---

## 1. 注册事件（Lifecycle Ledger）

```text
alpha_lifecycle.db lifecycle_events id=7
hypothesis_id : H07
from_status   : "" -> backlog
timestamp     : 2026-08-11T02:07:06.515639+00:00
event         : draft_approved
author_of_record: human-operator
```

## 2. H07 完整合同（冻结，注册后未修改）

```text
hypothesis_id        : H07
name                 : Cross-Sectional 24h Momentum
source               : ret_24h
source_type          : factor
symbol               : BTC/USDT（factor 路径不消费 symbol，沿用 H06 约定）
expected_direction   : long
effective_regime     : all
falsifiable_ic_range : (-0.02, 0.02)
invalidation_condition: Normalized IC inside [-0.02,0.02] or wrong-side
                         for 200+ OOS samples (OOS counted from registration timestamp)
description          : Cross-sectional 24h momentum (ret_24h, long): daily-horizon
                       momentum continuation across the Binance spot universe;
                       falsifiable via cross-sectional IC vs 4h forward returns;
                       OOS accumulates only after registration.
rationale            : Pre-registered per P0-A discovery review 2026-08-11;
                       frozen contract; independent from H06 (4h momentum) horizon;
                       direction from momentum literature prior, not from observed ICs.
status               : backlog
```

## 3. data_cutoff / OOS 起点

- **data_cutoff = OOS 起点 = 注册时间戳 `2026-08-11T02:07:06.515639+00:00`**。
- 任何 OOS 窗口只允许使用该时间戳之后的 4h bar（与 H06/phase13 的 post-approval 语义一致，3×210≈630 ts 目标）。
- 注册前的全部历史 panel（phase10/phase13）仅可作 IS/选择期，**严禁当 OOS**。
- 本次未计算任何 IC；未产生任何 `alpha_validation` 证据行（见 §5）。

## 4. 执行路径（draft → approve，未越界）

```text
sig-forge alpha draft BTC/USDT --source ret_24h --direction long --regime all
    "--ic-range=-0.02,0.02" --invalidation "..." --name "Cross-Sectional 24h Momentum"
    --description "..." --rationale "..." --author human-operator --data-dir data --json
→ DR-20260811T020659-cd6702 保存（V1 contract ok；memory collision=none）

sig-forge alpha approve DR-20260811T020659-cd6702 --author human-operator --data-dir data --json
→ action=approved, hypothesis_id=H07
```

只读验证：`restore_from_ledger` 可恢复 H07（contract round-trip 一致）；`data/alpha_drafts.json` 注册后为空（draft 已移除，Ledger 为唯一真相）。

## 5. 零副作用核验（注册前后）

| 项 | 值 | 说明 |
| --- | --- | --- |
| `factor_panel_phase13.db` factor_ic | 0（未变） | 未计算新 IC |
| `factor_panel_phase10.db` factor_ic | 66（未变） | 历史研究数据，未触碰 |
| `alpha_validation` 证据行（root/small_live/soak） | 0 / 0 / 0 | 未产生任何验证证据 |
| evaluation_entries（root/small_live/soak） | 121 / 13 / 27（未变） | 未写入评估 |
| git tracked diff | 仅既有 soak 文档 M + audits/plans untracked | 注册未产生源码改动 |
| Frozen Zone diff（layer5/credentials/preflight/small_live/soak_demo） | 空 | 零接触 |
| commit/push | 未执行 | 等你指令 |

## 6. 明确未做的事（纪律核对）

- 未修改代码/配置/凭据；未注册 H07b/H07c；未修改 H01–H06；未做 sign-flip。
- 未查看/计算任何新的 IC、scorecard、validation 结果（注册前已完成冻结）。
- 未进入 P0-A implementation；未实现 `expected_edge_bps` 注入；未进入 P0-B/C/D/E。
- 未启动 orderbook / funding / OI 数据采集；未启动任何新数据管线。
- 未把 IS 当 OOS；未按任何结果调整方向或阈值。

## 7. 下一步（等你指令，非本次执行）

1. H07 的 OOS 累积需要一个与 phase13 同构的 campaign（从 2026-08-11T02:07:06Z 起逐 4h bar 累积 panel，目标 630 post-registration ts ≈ 105 天）。
2. 在此之前可做的只读/设计工作：把 H07 纳入 cycle 验证编排（复用 `alpha validate` / claim 机制）的方案设计。
3. 任何 validation 首次运行前需你批准；首次运行只允许在注册时间戳之后的数据上计 OOS。
