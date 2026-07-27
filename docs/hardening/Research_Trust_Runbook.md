# SigForge Research Trust Runbook (Phase 5)

| 字段 | 值 |
|---|---|
| **Plane** | Research Trust (Phase 5) |
| **Scope** | 回测可信度标签、walk-forward 验证、研究门禁 |

---

## 1. 扩资 Checklist（必须满足才可加仓）

| 条件 | 要求 |
|---|---|
| 回测可信度标签 | 至少 `INDICATIVE`（所有字段填写完整）|
| walk-forward 通过 | `passed=True`（mean_win_rate ≥ 0.5，std ≤ 0.2）→ 标签升为 `TRUSTED` |
| 禁止 | `UNVERIFIED` 的回测结果**不得**作为加仓唯一证据 |

## 2. walk-forward CLI 用法

```bash
sig-forge walk-forward BTC/USDT --train 100 --test 50 --step 25 --bars 400
sig-forge walk-forward BTC/USDT --json   # JSON 输出
```

输出字段：`symbol`、`windows`（窗口数）、`mean_win_rate`、`std_win_rate`、`passed`、`trust_label`。

## 3. BacktestDisclosure 字段填写规范

| 字段 | 说明 | 示例 |
|---|---|---|
| `assumptions` | 回测假设列表 | `["zero slippage", "full fill"]` |
| `live_gap` | 与 Live 的定性差距 | `"回测无滑点；Live 实际滑点约 0.05%"` |
| `slippage_model` | 滑点模型 | `"zero"` / `"fixed_bps:5"` / `"pct:0.001"` |
| `funding_included` | 是否含资金费率 | `False` |
| `partial_fill_model` | 部分成交模型 | `"full"` / `"none"` |
| `data_period` | 数据时间范围 | `"2024-01-01/2026-01-01"` |

## 4. research_trust_v0 门禁开关

- `research_trust_v0=False`（默认）：观察模式，门禁不生效。
- `research_trust_v0=True`：`ctx.research` 必须填写 `assumptions`/`live_gap`/`data_period`，
  否则 alpha_gate 拒绝并写 audit。
- **CLOSE 豁免**：alpha_gate 本身不影响平仓意图（CLOSE 走 RiskGuard）。