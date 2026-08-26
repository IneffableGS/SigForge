# H-XSEC-4H Multiplicity Review

- 日期：2026-08-27（Asia/Shanghai）
- 性质：Phase 1。对整个 H-XSEC-4H 9-cell family 做正式 multiplicity review。
- 不修改 Gate / evaluator / evidence semantics / 22bps / 50 samples；不发明新
  certification threshold；不升级任何 cell。

## 1. 事实核对（11 项审查）

1. **9 cells 是否全部预注册？** 是。`docs/research/2026-08-27-h-xsec-4h-preregistration.md`
   （IMMUTABLE，commit `61a5d77`）冻结 k∈{6,12,24} × h∈{6,12,24} = 9 cells，
   top-3/bottom-3 等权，无 threshold / regime filter / 其他参数。
2. **预注册是否发生在 OOS 之前？** 是。预注册文档先于 Round-1 脚本运行写入；
   dataset fingerprint 在运行前冻结并校验一致（`1a2d41e4…`）。
3. **是否存在任何额外未记录尝试？** 否。Round-1 仅 `scripts/h_xsec_4h_discovery.py`
   一次性运行 9 cells；无其他信号构造、无其他 k/h/top-N、无参数搜索痕迹。
4. **是否发生参数选择？** 否。k/h/top-N 全部来自预注册；OOS 未参与选择。
5. **是否存在 repeated OOS？** 否。每个 cell OOS 只评估一次
   （`discovery_results.json` 中每 cell 一份 oos 结果）。
6. **是否存在 selection bias？** 已记账。9 cells 全部执行、全部报告，8 个 FAIL
   全部可见；只有 k24-h24 机械通过三条件。
7. **是否存在隐藏失败 cell？** 否。`discovery_results.json` 含全部 9 cells 的
   in_sample / oos / degraded / cost_stressed / certification_reasons。
8. **k24-h24 是否因为结果最好才被选择？** 作为评审对象：是（唯一机械 eligible）。
   作为「发现」：否——它只是 replication 候选，未被描述为 Alpha。
9. **multiplicity metadata 是否真实反映 tests_conducted=9？** 是。
   9 cells 均带 `MULTIPLICITY_CORRECTION_REQUIRED`；
   `governance.multiplicity = {tests_conducted: 9, correction_required: true}`。
10. **现有认证 Gate 是否允许 mechanical eligibility 在 multiplicity review 未完成时
    继续？** 现有 Gate（`certify_candidate`）本身不自动读取 multiplicity；multiplicity
    是研究证据层记账。本评审明确：mechanical eligibility ≠ certification
    eligibility ≠ CERTIFIED_CANDIDATE。
11. **当前 evidence 是否足以支持 Candidate，还是只能支持 replication？**
    只能支持 replication。见第 3 节证据等级。

## 2. 层级区分（严格分开，不得混用）

| 层级 | 定义 | 本家族当前状态 |
| --- | --- | --- |
| raw cell eligibility | 机械三条件（CI low ≥22、n ≥50、net >0） | k24-h24 = TRUE（仅此 1 cell） |
| family-level statistical evidence | multiplicity-corrected / adjusted family evidence | **未建立**（9 项测试未做 adjusted 检验，correction required） |
| replication eligibility | raw eligible + 预注册/报告/multiplicity 记账完整 | k24-h24 = TRUE（可进入 Phase 2） |
| certification eligibility | replication PASS + robustness OK + research gate 复查 | 待 Phase 2/3 确定 |
| certified candidate | 仅经正式 production evidence path | FALSE（当前无 certified AlphaEvidence） |

机器可读结论：`docs/audits/2026-08-27-h-xsec-official-evidence/multiplicity_review.json`

## 3. 结论

- 9-cell family multiplicity 被正确记录（tests_conducted=9，correction_required=true）。
- 单一 cell（k24-h24）不能被错误升级为 Alpha；其 evidence level =
  **replication_eligibility**（fail-closed）。
- Candidate 状态保持 fail-closed：`CERTIFIED_CANDIDATE = NONE`、
  `REAL_TRADING_ELIGIBLE = FALSE`。
- 进入 Phase 2（Independent Replication）的条件满足。

## 4. 约束声明

未修改 Gate / evaluator / cost / evidence semantics / Frozen Zone / USER WIP；
未执行真实交易；未 push。
