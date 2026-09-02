# T6-R — Decision-Level Reproducibility Convergence（CLOSURE Evidence）

> Date: 2026-09-02 · commits: `9b50e3c`(P1) → `038fd7a`(P2) → `d5ff792`(P3) → 本文件(P4)

## Contract decision（P1）

canonical provenance authority = `DecisionProvenance v2`，经 factory decision-creation
stamp 唯一写入。VERIFIED：code/config/deps/regime（既有）；本 Wave 接线：
input_snapshot_hash + model_artifact_hash（真实、deterministic、非新采集）；
dataset_identity / feature_version = EVIDENCE MISSING / deferred（不伪造）。
缺失 identity 禁止 None→""/0/fake/current-env；历史 immutable；不回溯补值。

## Canonical chain

`decision inputs(snapshot/artifacts/settings) → factory build_provenance_v2 →
DecisionProvenance v2 → TradeIntent → decision_ledger TRADE_INTENT（immutable）`

## Fields 状态

- VERIFIED：code_version/config_hash/dependency_fingerprint/regime_version
- WIRED：input_snapshot_hash（decision-time snapshot 输入 canonical hash；
  exclude metadata/captured_at；同输入同 hash、异输入异 hash、None→None）、
  model_artifact_hash（manifest 同源：artifact 目录 file→sha 图 canonical hash；
  目录不可用→None；明确为 **artifact-directory identity，非 selected-model identity**）
- PARTIAL/EVIDENCE MISSING：dataset_identity（universe fingerprint=scope identity，
  不冒充完整 input-dataset）、feature_version（无显式版本；config/code 不冒充）
- per-decision model-selection = NOT VERIFIED（未实现，记录）

## Consumer / audit semantics（P3）

`provenance_status(block)`：UNKNOWN（无/全空）→ PARTIAL（≥1 真实 identity 但缺
required）→ REPRODUCIBLE（required 全齐，含 dataset/feature）。当前 dataset/feature
缺失 → **任何当前 decision 不得标 REPRODUCIBLE（恒 PARTIAL）**；不把 PARTIAL 升级；
“能重跑”≠“能证明当时输入”。最小 semantics 函数 + 测试，未制造无谓 consumer。

## Tests / Regression

- T6-R 契约 6 passed（snapshot 确定性/敏感/None、字段无 fake、missing 记录、
  status PARTIAL/UNKNOWN、source guard）
- consolidated regression **76 passed / 0 failed**（provenance×5/manifest/c4/fusion/
  p0/regime/t1pnl/outcome/evaluation/t3b）
- governance 8/8（dead_code 18 未增）；`git diff --check` PASS

## Boundary

Frozen Zone / layer5 / live_preflight / P5 / config / safety / Gate / threshold /
certification / execution authority：**0 diff**；无 bypass flag；无 scheduler；
test_wave2a 未改；USER WIP 未动；零 staged。

## Historical-data boundary

旧 decision/OUTCOME 行 immutable；旧行无 v2 identity → PARTIAL/UNKNOWN（不回溯）；
新行在 creation 时写入真实 identity。

## Remaining NOT VERIFIED / EVIDENCE MISSING / Deferred

- 完整 input-dataset identity（deferred capability）
- 显式 feature versioning（deferred）
- per-decision model-selection provenance（NOT VERIFIED）
- 完整生产 E2E reproducibility 判定（随 deferred 能力落地）

## 最终裁决

**T6-R = CLOSED**：decision creation 已接入真实 snapshot 与 artifact identity；
缺失 identity 保持 PARTIAL/EVIDENCE MISSING 不伪造；reproducibility status 语义统一；
历史 immutable；边界 0 diff；无 scope leakage。
