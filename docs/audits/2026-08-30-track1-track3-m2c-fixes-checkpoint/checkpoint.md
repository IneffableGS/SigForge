# Track 1/3 Fixes + M2-C Contract Change — Execution Checkpoint（2026-08-30）

## 1. Scope（人工批准，2026-08-30）

* A1: MEDIUM-1 — OMS reduce-only close fee 解析（复用 dict-fee/cost 语义，
  fee 与 fill_price 解耦，UNKNOWN→None）
* A2: MEDIUM-2 — official_metrics fixture ZIP 确定性序列化
* A3: LOW-1 — shared evidence.py 补齐 `build_manifest` / `verify_rebuild(args)`
* A4: LOW-2 — golden fingerprint regression（硬编码，不重新生成）
* B: M2-C PROPOSED CONTRACT CHANGE 批准（仅 evidence）+ 新建独立
  M2-B validator 任务（**未执行**）
* LOW-3/4/5：仅保留 audit findings，未处理

## 2. Commits（master，未 push）

| Commit | 内容 |
| --- | --- |
| `6ec6f71` | fix(exec): decouple reduce-only close fee parsing from fill truth |
| `c5df443` | fix(research_data): deterministic fixture ZIP serialization |
| `da4245b` | feat(research_data): complete shared build_manifest + verify_rebuild(args) |
| `b11055f` | test(research_data): pin golden fingerprint regressions |
| `3ea2e06` | m2c: approve contract change (evidence only) + create M2-B validator task |

## 3. Tests / evidence（真实输出）

* Targeted（12 文件）：**80 passed**
* Flaky 稳定性：`test_official_metrics_cli.py` 连续 4 次 **全过**；
  CLI 指纹 3 次跨秒运行 **全等**：`9d3e339a…2535`
* 全仓库回归：**4873 passed, 13 skipped, 3 deselected, 3 failed**
  * 3 failed 全部为 chromadb 测试（`test_memory_chroma.py` ×2、
    `test_research_engine.py` ×1）；隔离重跑 **6/6 passed** → 全量环境 flaky，
    与本轮改动无文件交集（未改 chroma/memory/research_engine 路径）
* Golden 指纹：
  * official_metrics fixture：`9d3e339a5246d437802a394fac4e76320e415bf53cab434df8de41590aa82535`
  * orderflow 字面量 manifest：`39aeb5eab3d4ed2769bd0e191d72741021912316bc5d73b72475a58e97e335b1`

## 4. Frozen / Governance diff

* Frozen Zone / Master Guide / Current Technical Direction /
  `layer7_evolution/research/{evaluator,validation,gate}` / `data/r3_window` /
  P5 continuity / `scripts/pilot_soak_daily_check.py`：**0 diff**
* M2-B validator（`orderbook_bbo.py`）：**未触碰**
* M2-J / Master Guide：**未修改**
* USER WIP 3 件：原样，未 stage/commit；无 staged；未 push/PR

## 5. M2-B / M2-J 状态

* M2-B：`BLOCKED`（contract change 已批准并记录，validator 更新任务
  `m2b_validator_update_task.md` 已创建但 **NOT EXECUTED**）
* M2-J：`PROPOSED_NOT_APPROVED`
* 下一人工 Gate：`WAITING_FOR_HUMAN_APPROVAL_TO_RUN_VALIDATOR_UPDATE`

## 6. 仍未 PROVEN 的 completeness claims

* L3 event completeness（全量事件接收/落盘）：**NOT_PROVEN**
* L4 source completeness（per-symbol/hour 证书）：**NOT_PROVEN**
* L5 independent validation：**NOT_PROVEN**
* `event_time 单调 + bid<ask + qty>=0` 升级为完整性证据：**禁止**

## 7. 遗留 audit findings（本轮未处理）

* LOW-3 `assert_not_completeness_claim` 语义惰性
* LOW-4 TCA 计划措辞 `realized_fee_bps` vs 实现 `fee_usdt`
* LOW-5 `official_metrics_capability_run.py` 默认真实下载模式建议显式授权
* 观察：`test_oflow_dataset_manifest_deterministic` 的 zip 写入仍含时间戳
  （同秒通过，跨秒潜在 flaky）——不在本轮批准范围
