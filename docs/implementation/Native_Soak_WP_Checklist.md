# Native Soak — WP Checklist

**Plan:** `docs/superpowers/plans/2026-07-20-native-shadow-testnet-live.md`
**Spec:** `docs/superpowers/specs/2026-07-20-native-shadow-testnet-live-design.md`（Status: Accepted + Ops Safety patches）
**Runbook:** `docs/ops/native-shadow-testnet-live-runbook.md`（唯一升档手册）

## Non-claim（先声明）

本方案 **不**宣称：production live readiness、PnL 正确性、Freqtrade 作为主执行路径或 StrategyPort。
Human HITL（testnet/live 开仓类）为**运营要求**，非自动化 Golden。升档必须 HITL；不宣称 Production Ready。

---

## Work packages

| WP | Title | Status | Key commit |
|----|-------|--------|------------|
| A1 | TradingMode.DRY_RUN + allow_real_order 强制 false | Complete | `4f6303e` |
| A2 | build_dry_run_app | Complete | `614fa7b` |
| A3 | pipeline dry_run submit deny | Complete | `1270d97` |
| A4 | CLI `--shadow-dry-run`（≠ 单次 `--dry-run` 预检） | Complete | `1f6eb16` |
| B1 | FT fill-ingest → `ft_shadow_alpha`（不写升档 live_alpha） | Complete | `a763d3b` |
| B2 | Native OMS fill → `live_alpha`（`native_alpha_projection_v0`，默认 OFF） | Complete | `1d5d7f8` |
| B3 | Native live_alpha sample quality assessor | Complete | `3c19922` |
| B4 | sample_progress valid 计数 + ops_gate ratio warning | Complete | `4f770d4` |
| C1 | P0 Emergency latch（kill_switch + promotion_locked） | Complete | `ecc4945` |
| C2 | 分阶段 ops_gate + CLI `--phase` | Complete | `a545aed` |
| C3 | Capital Thin Limits settings | Complete | `db28d14` |
| C4 | soft-block live + phase2_no_go（testnet 不饿死） | Complete | (含于 C2/C3) |
| D1 | Native Runbook | Complete | this WP |
| D2 | Native Soak WP Checklist | Complete | this WP |
| D3 | P0 FT runbook 降级 + 链接 | Complete | this WP |
| D4 | 最终回归门 | Complete | this WP |

---

## Feature flags（`execution.*`，默认 OFF）

| Flag | WP | 说明 |
|------|-----|------|
| `native_alpha_projection_v0` | B2 | Native fill → live_alpha 投影 |
| `emergency_gate_v0` | C1 | P0 Emergency latch |
| `ops_gate_phases_v0` | C2 | 分阶段 ops_gate（OFF 时旧单一 verdict） |
| `capital_thin_limits_v0` | C3 | Capital Thin Limits |

**Rollback:** 关对应 flag / demote mode；**不删除** EventStore / Ledger / OMS Fill 历史事实。FT kind 变更保留（避免再污染升档样本）。

---

## Promotion Checklist（升档前逐项，Hard）

见 `docs/ops/native-shadow-testnet-live-runbook.md` §5（全文）。摘要：

- [ ] Emergency CLEAR + `promotion_locked=False`（人工确认放开）
- [ ] Phase 1 go（Dry Run ≥3d、adapter 禁真单可测、HITL/Kill/stale 演练、`build_testnet_app` 重建）
- [ ] Phase 2 go（soak ≥14d、valid_samples ≥50、Capital Thin Limits 已配、`build_live_app` 重建、独立 live Key + IP 白名单）
- [ ] Position Sync（Promotion Mandatory，无 opens_blocked）
- [ ] MVP flags 仅开本档所需，其余 OFF 可回滚

---

## 回归命令

### WP-B 回归

```bash
pytest tests/test_fill_ingest_ft_shadow_alpha.py \
       tests/test_native_alpha_projection.py \
       tests/test_sample_quality.py \
       tests/test_sample_progress_valid.py \
       tests/integration/test_wp_g01b_golden_chain.py -q
```

### WP-C 回归

```bash
pytest tests/test_emergency_gate.py \
       tests/test_ops_gate_phases.py \
       tests/test_capital_thin_limits_settings.py \
       tests/test_live_mvp_flags_default_off.py \
       tests/integration/test_wp_g01b_golden_chain.py -q
```

### 最终 Exit 回归门（D4）

```bash
pytest tests/integration/test_wp_g01b_golden_chain.py \
       tests/integration/test_pew_exit_smoke.py \
       tests/test_pew0_intent_wiring.py \
       tests/test_pew1_outcome_wiring.py \
       tests/test_live_mvp_flags_default_off.py \
       tests/test_trading_context_dry_run.py \
       tests/test_dry_run_factory.py \
       tests/test_sample_quality.py \
       tests/test_ops_gate_phases.py \
       tests/test_emergency_gate.py -q
```

---

## Global Constraints（held）

- 单脊椎；Flags 默认 OFF；可一键回滚；不删 EventStore / Ledger / Fill 事实
- G01-B / PEW T0 每 WP 保持绿；禁 glue / bus forge
- 不新增 Risk Engine / Emergency Service / Phase3 / Runner / Dashboard
- 不改 OMS / RiskGuard / ApprovalPolicy 核心合同（仅扩展枚举、配置键、闩、投影过滤）
- 唯一成交真相：`OMS.record_fill()`
- 双轨 Analytics：Native → `live_alpha`（升档）；Freqtrade → `ft_shadow_alpha`（可选 Shadow，不参与升档）
