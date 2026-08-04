# EP1 Phase 8 Implementation Plan — real PIT regime label pipeline

> **Status: Draft for Review — v0.1**
> **Freeze:** `docs/adr/0510-pit-regime-label-pipeline.md` v0.2 Approved（AD-1..AD-8；HR-1/HR-2/HR-3；D1..D8 全部 A；D7 强化）· `docs/implementation/EP1_Phase8_Issue_Breakdown.md` v0.1（6 issues；8 条边界断言 L1..L8）
> **评审点（本计划冻结六项实现决策）：**
> ① `DataQuery.since` 默认 None → 现有 7 处构造点零变化（L1）；
> ② `FearGreedSource` 历史序列 limit=N（≤365），limit=1 行为不变（L5）；
> ③ 标注管线 = 日线 OHLCV 回放（since=ts-lookback）+ fg(ts) → RegimeEngineV2 → `RegimeLabelStore.upsert` 增量幂等；PIT 窗口只用 `data[:ts]`（HR-1 / L2）；标注失败不落表、无 fallback / 无 future 回填 / 无 unknown 条目（D7 / L3）；
> ④ 独立 CLI `sf alpha regime label`，无调度器（HR-3 / L8）；
> ⑤ `--regime-label-db` 装配 label_provider；无参数 → None → 非 all 切片退化全样本、验证不失败（HR-2 / L6）；
> ⑥ 判定语义零改动：scorecard / governance / policy / lifecycle / validation_runner 判定路径不变（L7）。
> **范围:** `layer1_data/models.py`（DataQuery.since）+ `layer1_data/sources/ohlcv.py`（since 传参）+ `layer1_data/sources/social.py`（fg 历史）+ `layer7_evolution/alpha/regime_label.py`（标注管线扩展）+ `cli/alpha.py`（regime label 子命令 + --regime-label-db）+ 测试 + 文档。

## 1. 实施总则
- **PIT 安全（HR-1 / L2）**：标注只用 `data[:ts]`；`detect_training_regime` / `data[:end]` 不进入生产标注链。
- **无 fallback（D7 / L3）**：标注失败不落表；表只含真实 PIT label；未知 ts 不存在 → label_provider None → 切片排除；不生成 fallback / unknown 条目。
- **Label > Validation（HR-2 / L6）**：标注失败只改变可用样本集合；验证判定语义不变；离线不毁轮。
- **CLI > Scheduler（HR-3 / L8）**：只实现独立 CLI；不引入调度器。
- **唯一数据层扩展点（AD-2 / L1）**：OHLCV 历史经 `DataQuery.since`；默认 None 零影响。

## 2. 里程碑与相位
| Phase | 内容 | Issues | 规模 | 退出 Gate |
|---|---|---|---|---|
| P0 | 基线确认 + 范围基线 | — | S | 定向基线全绿（Phase 7 行为未动） |
| P1 | DataQuery.since → fg 历史 → 标注管线 | I1, I2, I3 | M | 数据层回归 + 增量幂等/PIT/无 fallback 单测全绿 |
| P2 | CLI 子命令 + --regime-label-db 注入 | I4, I5 | M | CLI 端到端（注入/离线）+ 注入回归全绿 |
| P3 | 测试矩阵 + 退出门 + 文档 + 合入 | I6 | S | L1..L8 断言 + 双退出门 + 定向回归全绿 |

## 3. 相位实施明细
### P0 — 基线确认
- **动作:** 定向测试基线（regime_sliced_validation / round_validation_hook / validation_runner / cli_experiment / cli_alpha_validate / generic_ic_measurement）+ B3 退出门 + EP1 生产接线门；记录基线；还原时间戳漂移产物。
- **范围基线:** 记录 `git diff --name-only` + `git status --short`，冻结：P1–P3 结束后变更文件限制在 `layer1_data/models.py` / `layer1_data/sources/ohlcv.py` / `layer1_data/sources/social.py` / `layer7_evolution/alpha/regime_label.py` / `cli/alpha.py` / 新增测试 / 文档，不得触碰 scorecard / governance / policy / lifecycle / validation_runner 判定路径。
- **验收:** 基线全绿。

### P1 — 数据层 + 标注管线（I1 → I2 → I3）
- **I1 (S)：DataQuery.since + CcxtOHLCVSource 传参**
  - `DataQuery` 增加 `since: int | None = None`（ms 时间戳）；`CcxtOHLCVSource.fetch` 传 `query.since` 给 `fetch_ohlcv`（第 3 参数）。
  - 现有 7 处构造点零改动。
  - **验收:** since=None 行为与现状逐位一致（I1 回归测试）；since 传参拉取窗口正确。
- **I2 (S)：FearGreedSource 历史序列**
  - `FearGreedSource` 支持 `?limit=N`（N<=365）历史拉取；返回 (date, value) 序列；limit=1 行为不变。
  - **验收:** limit=1 回归；limit=N 返回 N 条；日期序冻结。
- **I3 (M)：标注管线（增量幂等）**
  - `regime_label.py` 扩展：`annotate_regime_labels(store, symbol, *, ts_list, ohlcv_provider, fg_provider, label_version="pit_v1")`：
    - 逐 ts：`since = ts - lookback_days`（70 日线）→ ohlcv_provider(symbol, since, ts) 返回"截至 ts"窗口 → `fg(ts)`（序列中日期<=ts 最后一条）→ MarketSnapshot(ohlcv, fear_greed_index=fg) → RegimeEngineV2 → dominant_regime → upsert。
    - 增量：跳过已有 label_version 的 ts（L4）。
    - 失败 ts 不落表（L3）；fg 缺失 → event_risk=0（L5）。
  - ohlcv_provider / fg_provider 为注入接口（生产实现接 CcxtOHLCVSource+since / FearGreedSource；测试注入）。
  - **验收:** 增量幂等（重复零新增）；PIT 窗口断言（只用 data[:ts]）；fg 缺失不 fallback；失败不落表。
### P2 — CLI + 注入（I4 → I5）
- **I4 (S)：CLI `sf alpha regime label`**
  - 新增子命令：`--symbol`（默认 BTC/USDT）/ `--since` / `--until` / `--label-db` / `--lookback-days`（默认 70）。
  - 增量标注；失败返回非零退出码 + 已标注保留；报告标注/跳过/失败计数。
  - **验收:** CLI 端到端（注入 provider 或离线 mock）；退出码语义；幂等。
- **I5 (S)：`--regime-label-db` 注入**
  - `experiment run` / `sf alpha validate` 增加 `--regime-label-db`；装配 `RegimeLabelStore.label_provider(symbol)` → `make_validate_hook(label_provider=...)`。
  - 无参数 → label_provider=None → 非 all 切片退化（全样本），验证不失败。
  - **验收:** 注入后 regime 假设按 label 切片；无参数时与 Phase 7 行为一致。
### P3 — 测试矩阵 + 退出门 + 文档（I6）
- **动作:** L1..L8 断言落地（含 PIT / 无 fallback / 增量幂等 / 离线退化 / 判定零改动）；双退出门复跑；`docs/implementation/EP1_Phase8_Implementation_Log.md`；ADR-0510 标记 Implemented。
- **验收:** `git diff --name-only` 仅冻结文件；门全绿。

## 4. 测试执行顺序
1. **P0 基线**（先于一切实现）：定向基线 + 双退出门。
2. **P1**：I1 数据层回归 → I2 fg 历史 → I3 标注管线（增量幂等/PIT/无 fallback）。
3. **P2**：I4 CLI → I5 注入 + 回归。
4. **P3**：L1..L8 矩阵 + 双退出门 + 定向回归 + 合入。
5. **不跑完整 pytest**（网络/LLM/ccxt 挂起约束——手选定向文件；网络依赖测试用注入/mock）。

## 5. 风险与缓解
| 风险 | 等级 | 缓解 |
|---|---|---|
| DataQuery.since 影响现有调用 | 高 | 默认 None + I1 回归（7 处构造点零变化断言） |
| 标注管线依赖网络（ccxt/alternative.me） | 高 | ohlcv_provider/fg_provider 注入抽象；测试注入；生产接线真实源 |
| fg 历史限 365 天 | 中 | fg 缺失 → event_risk=0（不 fallback，L5）；ohlcv 仍标注 |
| ccxt fetch_ohlcv since 分页/边界 | 中 | 日线窗口 70 天 1 页；since 语义测试 |
| 注入装配破坏既有 CLI | 中 | --regime-label-db 可选；无参数 → None → Phase 7 行为逐位一致 |
| 判定语义被连带改动 | 高 | L7 + 零改动清单（scorecard/governance/policy/lifecycle/validation_runner 判定） |

## 6. 定义完成（EP1 Phase 8 DoD）
- [ ] P0 基线确认（定向 + 双退出门）
- [ ] I1：DataQuery.since + CcxtOHLCVSource 传参（默认 None 零变化，L1）
- [ ] I2：FearGreedSource 历史序列（limit=1 行为不变，L5）
- [ ] I3：标注管线（日线回放 + fg(ts) + 增量幂等 + PIT 窗口 + 无 fallback，L2/L3/L4）
- [ ] I4：CLI `sf alpha regime label`（独立子命令，无调度器，L8）
- [ ] I5：--regime-label-db 注入 label_provider（无参数退化不毁轮，L6）
- [ ] I6：L1..L8 测试矩阵 + 双退出门 + Implementation Log + ADR-0510 标记 Implemented
- [ ] 零判定改动：scorecard / governance / policy / lifecycle / validation_runner 判定路径未触碰（L7）

## 7. EP1 Phase 8 之后（记录，不在本期）
- news PIT 查询（`NewsArchive.before`，后置独立子项）。
- 定时/调度标注（HR-3 defer；ADR-0507 AD-3）。
- 跨 regime 聚合（B2 Knowledge Graph context 维度）。
- `validate_step` / `ics_provider` / `provider_for` 最终删除评审（零删除纪律退出条件）。