# H07 OOS Accumulation Campaign — Readiness / Campaign Design Checkpoint

> **Type:** Read-only architecture & execution-plan audit（未触发 validation；未计算 IC；未写 evaluation/alpha_validation；未采集新数据；未改代码/配置/数据库/凭据；未注册其他 hypothesis；未碰 Frozen Zone；未 commit/push）
> **Date:** 2026-08-11
> **HEAD:** `cd98e47`
> **对象:** H07（Cross-Sectional 24h Momentum，ret_24h / long / all / [−0.02,0.02]，2026-08-11 注册）

---

## 0. 结论（Verbatim）

```text
Data-accumulation mechanics : PASS（phase13 模式可原样承载 H07 的数据侧）
Claim-plane OOS enforcement : PASS（ClaimSubmission.data_cutoff 强制 cutoff）
Campaign execution (validation trigger) : BLOCKED（尚无可用的 post-cutoff 样本；
    raw `alpha validate` 因子路径无 cutoff 过滤 → 禁止现在触发）
Cycle provenance for claim   : BLOCKED（无 ADVANCED cycle 事件，H07 无 killed 回退）
Overall                      : STOP（按设计不可立即执行；等 post-cutoff 数据 + 最小未来实施项）
```

---

## 1. OOS Cutoff（唯一）

- **data_cutoff = OOS 起点 = `2026-08-11T02:07:06.515639+00:00`**（H07 Lifecycle Ledger creation event）。
- panel ts 语义 = 4h bar **起始**时间；只有 `ts > cutoff` 的 bar 是 OOS 合格样本。
- 首个 OOS 合格 ts = `2026-08-11T04:00:00+00:00`（该 bar 于 08:00Z 收盘）；当前 post-cutoff 样本数 = **0**。
- cutoff 前全部历史 bar/panel = 仅 IS/选择期，**严禁**作为 H07 OOS。

---

## 2. 现有机制逐项审计（能否原样承载 H07）

| 机制 | 现状 | 对 H07 的结论 | 缺口 |
| --- | --- | --- | --- |
| `scripts/phase13_accumulate.py`（OHLCV 增量 + panel 重建 + readiness） | 单假设硬编码风格：`APPROVAL_TIMESTAMP=H06`，写死 `ohlcv_history_phase13.db` / `factor_panel_phase13.db` / `phase13_accumulation_status.json`；`compute_readiness` 已支持 `--approval-timestamp` 参数 | **数据侧可承载**：同一 4h bar 追加循环继续写同一 DB，H07 cutoff 后的 bar 自然累积；**追踪侧需参数化**（H07 自己的 readiness 状态） | 需最小实施：按 hypothesis 参数化 cutoff/状态文件（或新增 H07 追踪器） |
| `layer2_factor/panel.py`（factor+forward 构建，PIT） | factor(ts) 只用 ts 前已收盘 bar；ret_24h=close(ts−4h)/close(ts−28h)−1；forward=(ts,ts+4h]；缺 bar 记录不合成；无未来回填 | **PASS**：与 H07 语义完全一致 | 无 |
| `alpha validate`（run_validation） | factor 路径 `factor_ic_series_with_returns` 用 `list_timestamps(limit=210)`（最近 210 ts），**无 cutoff 过滤** | **BLOCKED（原样）**：现在运行会把 pre-cutoff IS 混入窗口 | 需最小实施：cutoff 过滤的测量触发（见 §8） |
| `oos_split`（35 天窗口，每窗口 ≥200 样本，≥3 窗口） | 从 `data_cutoff+1天` 起切连续窗口 | **PASS**：claim 平面强制 cutoff | 无 |
| `cycle_boundary`（PERSIST-3） | 需要 `cycle_db` 的 ADVANCED 事件，或 hypothesis killed 事件回退；两者当前都不存在 | **BLOCKED**：claim 会 NOT_CLAIMED(missing_cycle_provenance) | 需最小实施：逐窗口 `alpha cycle advance` 写入 cycle_events |
| `claim_evidence`（REAL-PROV） | 要求 measured `alpha_validation` 行 + universe contract + panel ≥10 symbols/≥210 ts/4h + trace 可解析 | **PASS（机制）**：H07 claim 满足条件时可用（现在无 evidence 行 → injected_evidence_only） | 依赖验证触发（§8） |
| `claim_verdict`（ClaimPolicy） | sample_n_min=200、ic_ir_min=0.30、hit_rate_min=0.52、stability_min=0.60、min_oos_cycles=3 | **PASS（机制）** | 无 |

**结论**：现有机制在“数据侧 + claim 平面”可承载 H07；在“验证触发 + cycle 演进”两处存在缺口，**不能原样立即执行**。

---

## 3. H07 OOS Panel 形成设计（增量，禁止 cutoff 前数据作 OOS）

```text
[持续] 每个 4h bar 收盘（BAR-1）→ OhlcvHistoryStore.append（现有 phase13 循环，同一 DB）
   → build_factor_panel（PIT：仅用 ts 前收盘 bar；写 factor_values + forward_returns）
   → H07 OOS 合格判定：bar.ts > 2026-08-11T02:07:06.515639Z
   → 计入 H07 post_cutoff_ts_count
```

约束：
- 只追加、只重建既有 DB；不新建“H07 专用历史回填”（历史数据已有，且是 IS）。
- readiness 追踪 = 复用 `compute_readiness(distinct_ts, H07_approval_ts)` 语义（`--approval-timestamp` 已支持），但**本轮不写状态文件**（写 = 未来实施项）。
- 任何 validation 触发前，窗口必须**只由 post-cutoff ts 组成**（见 §8 过滤要求）。

---

## 4. Universe / Venue / Symbol / Horizon / PIT / Sample 一致性

| 维度 | H06/phase13（现状） | H07（目标） | 一致 |
| --- | --- | --- | --- |
| Universe | `binance_spot_v1`（20 symbols，19 有数据），fingerprint 973815b94920 | 同（研究期） | ✅ |
| Venue | spot（`binance`，market_type=spot） | 研究期同；production 需 futures panel 复验（两阶段） | ✅（分阶段） |
| Symbol | BTC/USDT（factor 路径不消费 symbol） | BTC/USDT | ✅ |
| Factor | ret_4h/ret_24h/vol_24h | ret_24h（已在 panel） | ✅ |
| Forward horizon | 4h（`forward_returns.horizon='4h'`） | 4h（与 H07 合同一致） | ✅ |
| PIT | factor 只用 ts 前收盘 bar；forward=(ts,ts+4h]；缺 bar 记录；无未来回填 | 同 | ✅ |
| Sample counting | 每 ts 一个横截面 IC 样本；窗口 ≤210 ts | 同 | ✅ |

---

## 5. 逐 Cycle Validation 触发条件（设计，不触发）

每个 OOS 窗口（= 210 个 post-cutoff ts ≈ 35 天）收盘后：

1. **窗口完整性**：该窗口内 post-cutoff ts ≥ 200（IC 样本地板）→ 可进入测量；<200 → 跳过（no verdict）。
2. **Cutoff 过滤**：测量仅用 `ts > data_cutoff` 的 panel ts（未来实施项，见 §8）；不满足则 FAIL-CLOSED，不产生 scorecard/verdict。
3. **Cycle 演进**：窗口完成后 `alpha cycle advance`（未来实施项）写入 `alpha_cycle.db` 的 ADVANCED 事件，作为该窗口的 cycle 身份。
4. **验证运行**：`alpha validate H07`（或 claim 流程）在该窗口数据上产出 scorecard + gate verdict + `alpha_validation`（measured）证据。
5. **Claim**：≥3 个完整 cycle 后，提交 `ClaimSubmission(data_cutoff=2026-08-11T02:07:06Z, window_end=..., universe_version=binance_spot_v1, fingerprint=973815b94920, panel_db=...)` → `claim_verdict`。

**本轮不触发任何条件（样本数=0；禁止运行 validation）。**

---

## 6. 200 / 210 / 630 语义与最早合法验证时间

| 数字 | 语义 | 来源 |
| --- | --- | --- |
| **200** | 单窗口/单 cycle 的最低 IC 样本数（判据地板）：`ValidationPolicy.judgment_min_samples=200`、`ClaimPolicy.sample_n_min=200`、`oos_split/cycle min_samples=200` | `policy.py` / `claim_policy.py` / `oos_split.py` |
| **210** | 单测量窗口的 panel ts 数（`SourceSpec.window_days=210`，`REQUIRED_WINDOW_DAYS=210`）；210×4h=840h≈35 天，与 `OOS_WINDOW_DAYS=35` 一致；claim 面板最低 ts 数=210 | `spec.py` / `phase13_accumulate.py` / `claim_evidence.py` |
| **630** | 3×210 = 3 个独立窗口所需的 post-cutoff ts 总数（`REQUIRED_TOTAL_POST_APPROVAL_TS`；`min_oos_cycles=3`） | `phase13_accumulate.py` / `claim_policy.py` |

**最早合法验证时间**：

- 首个 OOS 合格 ts：2026-08-11T04:00Z（收盘 08:00Z）。
- 首个完整 210-ts 窗口：cutoff 后约 35 天 → **约 2026-09-15**。
- 判据地板 200 样本：约 33.3 天 → **约 2026-09-13**（该窗口可给出 backlog/insufficient 或判定，取决于测量）。
- Claim 级（3 独立窗口/cycle）：630 ts ≈ 105 天 → **约 2026-11-24**（前提：cycle 演进按窗口推进）。

---

## 7. IS 混入 H07 OOS 风险审计

| 风险点 | 是否存在 | 说明 / 缓解 |
| --- | --- | --- |
| Raw `alpha validate H07`（现在） | **是（高）** | factor 路径取“最近 210 ts”，其中绝大多数为 pre-cutoff IS → scorecard 混合；**禁止现在触发**。缓解：cutoff 过滤测量（§8）或 claim 平面窗口重导出。 |
| phase13 panel 共享 DB | 是（中） | 同一 DB 同时含 H06/H07 cutoff 前后的 bar；readiness 计数按各自 approval 过滤（机制正确），但任何“latest N ts”测量都不区分 → 必须显式按 H07 cutoff 过滤。 |
| forward_returns 预计算 | 是（低） | panel 中 pre-cutoff ts 的 forward 已存在；被 cutoff 过滤排除后不会进入 H07 窗口。 |
| Claim 平面 | 否（机制正确） | `ClaimSubmission.data_cutoff` + `split_oos_windows(cutoff+1天)` + `partition_by_boundaries` 强制 OOS-only；selection-before-cutoff 检查在 verdict 流程内。 |
| `compute_readiness` | 否 | `ts > approval` 严格过滤（H07 传 H07 时间戳）。 |

---

## 8. 最小未来 Implementation Scope（不实施，仅报告）

1. **H07 追踪器/参数化**：把 phase13 式累积扩展为按 hypothesis 参数化（cutoff、状态文件），或新增只读 H07 readiness 报告（复用 `compute_readiness`；不新建数据管线）。
2. **Cutoff 过滤的验证触发**：为 factor 测量路径增加“仅用 `ts > data_cutoff` 的 panel ts”语义（如 `list_timestamps` 增加 since/after 参数，或 run_validation 接受 factor since_iso）；窗口内 post-cutoff ts <200 → fail-closed（不产出 verdict）；**不得改变 H06/既有语义**（默认行为不变）。
3. **Cycle 演进**：逐窗口调用现有 `alpha cycle advance` 写入 `alpha_cycle.db` ADVANCED 事件（claim 前置）。
4. **Claim 编排**：≥3 完整 cycle 后提交 H07 ClaimSubmission（data_cutoff=注册时间戳）。
5. **回归**：H06 相关测试 + claim/oos/cycle 测试全绿；Frozen Zone 零 diff。

**以上全部等待你批准后另行实施；本轮零写入。**

---

## 9. Evidence Log（本轮只读操作）

- 源码：`phase13_accumulate.py`（`compute_readiness`/`--approval-timestamp`/write-guards）、`layer2_factor/panel.py`（PIT 语义）、`oos_split.py`（窗口/≥200/≥3）、`cycle_boundary.py`（ADVANCED/terminal 回退）、`claim_policy.py`（200/0.30/0.52/0.60/3）、`claim_verdict.py`、`claim_evidence.py`、`validation_runner.py`、`measure.py`、`spec.py`、`policy.py`。
- 数据（只读）：`alpha_lifecycle.db`（H07 注册事件 id=7）、`factor_panel_phase13.db`（732 ts / 19 syms / 4h / forward=4h，factor_ic=0）、`phase13_accumulation_status.json`（latest_closed_bar=2026-08-10T20:00Z，post_approval=33 for H06）。
- 未执行：任何 `alpha validate` / IC / scorecard / claim / cycle 写操作；未写 evaluation/alpha_validation；未采集数据。
