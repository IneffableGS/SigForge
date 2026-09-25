# RCS-15B HUMAN GATE PACKET

> **Type:** Human decision request packet (TYPE C — adoption requires a Human Gate)
> **Date (UTC):** 2026-09-25T11:05Z (local 19:05)
> **Baseline HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e` (unchanged)
> **Companion record:** `docs/research/rcs-15b/rcs-15b-closure-reconciliation.md`
> **Language:** 简体中文

本 packet 只提出决策，不代替 Human 决定，也不执行任何实现。
在下列决策作出之前，agent 的默认动作是 **HOLD**（不修复、不删除、不改 schema、不统一指纹、
不实现 DecisionArtifact、不推进 RCS-16）。

回复格式建议：`D-JEV-07 = T2`、`D-JEV-08 = QUARANTINE`，依此类推。

---

## D-JEV-07 — Temporal Contract Ruling (最优先，阻塞其余三项)

```text
问题      as_of 与 data_availability_timestamp 哪一个语义为 authoritative？
现状 FACT schema: as_of = "input data availability boundary; all input rows must have
                 availability <= as_of"；data_availability_timestamp = "when the last input
                 row became available"；rule = "availability <= as_of；received_time > as_of
                 => LOOK-AHEAD FAIL"
现状 FACT RCS-14c artifact 与 RCS-15 fixture 均存 as_of=2026-08-20T22:00Z /
         availability=2026-08-21T00:00Z（availability > as_of +2h）
现状 FACT forecast_artifact.py 只有 docstring，无任何比较/抛错；全仓唯一的 LOOK_AHEAD raise
         位于未授权的 jev_adapter.py:37
现状 FACT canonical 模块自己的测试用例 tests/test_forecast_artifact.py:44 也是
         availability = as_of + 1h（同一模式）
现状 FACT 两个指纹已冻结（state bbcb13d1… / forecast e928e215…），fixture 不得重生成
选项      T1 严格按 schema 文案 → artifact/fixture 的值错，需要新版本（指纹须先解冻）
          T2 as_of = 窗口 bar 标签时间，允许 availability > as_of → 改 schema 文案 + 新增区分
          T3 保留严格规则、上移窗口最后一行 → 需重算 input/forecast fingerprint
          T4 认定为未文档化的合法区分 → 需补文档 + T_entry 前可得性证据
影响面    rcs-14/forecast-artifact-schema.json · layer2_forecast/forecast_artifact.py ·
          tests/test_forecast_artifact.py · RCS-14c artifact · RCS-15 fixture ·
          rcs-15b 全部 state 证据 · 未来所有 ForecastArtifact → Jev 投影
在裁决前  "ForecastArtifact → Jev contract-ready" 不得声明；不修改任何 schema / 代码 / fixture
```

## D-JEV-08 — Unauthorized DecisionArtifact Implementation Disposition

```text
对象      src/sigforge/contracts/decision_artifact.py (7870 B)
          src/sigforge/layer2_forecast/jev_adapter.py (3661 B)
          tests/test_decision_artifact.py (5760 B)
现状 FACT PRESENT=YES · REFERENCED=YES(仅三者互相引用) · EXECUTED=YES
          (12:11:03 pyc：两模块 + pytest-tagged test pyc；nodeids 收录 11 条；
           lastfailed 记录其中 10 条失败) · PRODUCTION-INTEGRATED=NO
现状 FACT 静态缺陷：ruff F821 ×5（hashlib / canonical ×3 / st）；
          jev_adapter 的 question-schema 指纹口径（dae73821…）≠ 冻结 fixture（6aad7417…）
现状 FACT 同一时间那次 pytest 运行共 80 个失败（43 个文件），本组是单文件最大组
现状 FACT 违反 12:00 报告自述的 "DecisionArtifact production implementation = FORBIDDEN"
选项      KEEP-UNREFERENCED   保留、明确不引用（现状即此，零动作）
          DELETE              删除三文件（需 Human 明确授权；本轮未删）
          REWORK              按 D-JEV-09/10 批准后的规格重写（届时旧文件如何处置需一并说明）
          QUARANTINE          移入隔离目录/或加显式 "NOT FOR USE" 标记（需授权，涉及文件移动）
在裁决前  不删除、不恢复、不覆盖、不修复、不接入任何 import 路径
```

## D-JEV-09 — DecisionArtifact-v1 Production Implementation Authorization

```text
问题      是否授权 DecisionArtifact-v1 的 production 实现？
现状 FACT RCS-15B 只到 validation-schema 级（immutable envelope + fingerprints + model binding +
          forecast binding + question-schema binding = PASS）；仓库无既有 canonical 实现。
现状 FACT 本轮明确 NO IMPLEMENTATION / NO FIX / NO REFACTOR / NO TEST EXPANSION。
前置      D-JEV-10（指纹定义）与 D-JEV-11（存储策略）必须先定；D-JEV-08 决定旧文件去向。
选项      授权（需同时指定规格来源、canonicalizer、envelope 字段、测试范围）
          不授权（RCS-15B 保持 PROPOSAL；DecisionArtifact 继续只存在于研究文档）
注意      授权实现 ≠ 授权 Qualification integration（后者是 D-JEV-12）
```

## D-JEV-10 — Canonical Fingerprint Definition

```text
问题      request / response / decision 三类 fingerprint 分别用哪个定义？
现状 FACT Definition A = sha256(canonical(parsed body))，用于 03:58Z determinism-runs.json
现状 FACT Definition B = sha256(verbatim response bytes)，用于 07:44Z recovery 证据与 A/B/C.json
现状 FACT 两者都能被复现；彼此不可比、不可互检；跨会话混用（同一报告内并存）
现状 FACT HG-13 substrate（contracts/canonical_serialization.py）拒绝 float 并做 NFC，
          与 fixture canonicalizer（允许 float）不可互换
PROPOSAL  response_fingerprint = B（观察身份，免 canonicalizer 歧义）
          request_fingerprint  = A（请求由我们撰写，规范化更稳）
          decision_fingerprint = 显式声明 canonicalizer 的 envelope 指纹（不得混用两种）
          每个 envelope 同时存 definition 字符串 + 值（A/B/C.json 已如此）+ 指纹规则 schema_version
选项      采纳 PROPOSAL / 全用 A / 全用 B / 其它组合（由 Human 指定并写明理由）
在裁决前  不修改任何 canonicalizer、不回溯改写任何已记录 fingerprint
```

## D-JEV-11 — Immutable Evidence Storage Policy

```text
问题      是否允许 rerun？observation 如何命名？如何避免覆盖？
现状 FACT 第一批（07:42Z，235d5f9c…/82efbc18…/2f2e46f2…）的原始响应已被第二批覆盖，
          仅以散文指纹存留 → NOT VERIFIED
现状 FACT 机制：runner 写入固定文件名 {A,B,C}.json（无版本/时间/指纹入路径）
现状 FACT 非确定性结论不受影响（两批独立保留证据）
PROPOSAL  路径/文件名由 observation identity 派生，例如
            <root>/<request_fingerprint>/<response_fingerprint>.json
          以 exclusive-create 写文件（已存在即失败），rerun 只能新增不能替换；
          rerun 视为产生“新的 observation”，不是复现同一条历史响应；
          退役固定文件名 {A,B,C}.json 及其 runner（需单独授权）。
选项      采纳 PROPOSAL / 仅要求唯一命名 / 保留现状但显式声明“覆盖即丢失”
在裁决前  不修改 runner、不新建存储系统、不删除现有文件
注意      长期策略需同时接受代价：证据体积、retention、以及 provider 每次采样都产生新 observation
```

## D-JEV-12 — RCS-16 Qualification Integration

```text
问题      是否授权 RCS-16（Jev → Qualification integration）？
现状 FACT RCS-16 = NOT AUTHORIZED；无任何 governance record 授权
现状 FACT docs/governance 与 docs/audits 中不存在 Jev/RCS 的治理登记
前置      D-JEV-07 / 09 / 10 / 11 全部裁决 + JEV_* failure taxonomy 实现授权 + D-JEV-08 处置完成
选项      授权（需附范围与 Human Gate 形式）/ 不授权（默认）
不变量    Jev runtime validation ≠ Qualification integration；
          Jev observation ≠ ResearchEvidence；ResearchEvidence ≠ QualificationResult；
          Jev ≠ Qualification Authority
```

---

## 附：与本次收口相关的既有 register 条目（未修改）

```text
FACT  docs/governance/KNOWN-AMBIGUITIES.md AMB-002：CLOSED 研究线无运行时强制（程序性缓解）
FACT  docs/governance/KNOWN-AMBIGUITIES.md AMB-003：TradeIntent 无 timeframe
FACT  docs/governance/FORBIDDEN-SHORTCUTS.md #13「把未来能力写成当前能力」、
      #15「以符号存在冒充已验证运行路径」与本轮 §6 的未授权实现直接相关
IF AMB-style 登记被要求（例如"temporal rule 无实现"、"response fingerprint 定义二义"），
   本轮未写入 KNOWN-AMBIGUITIES.md —— 该 register 的写入属于 TYPE C 采用动作，需 Human 授权
```

## 附：本 packet 不授权的事项

```text
NO API · NO Research Run · NO LOCK · NO Candidate · NO Certification · NO Production
NO Qualification integration · NO DecisionArtifact implementation · NO schema change
NO Frozen Zone change · NO delete · NO commit · NO push
```
