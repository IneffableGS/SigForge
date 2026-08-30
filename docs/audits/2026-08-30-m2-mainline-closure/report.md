# M2 Mainline Closure & Downstream Impact Audit（2026-08-30）

* 模式：只读审计；无代码修改、无 M2 acquisition/build、无修复。
* 依据：M2 Final Execution Checkpoint（`97b33fd`）、Current Technical
  Direction（APPROVED，三轨 North Star）、仓库真实 import/数据依赖检查。

## 1. Executive Conclusion

**M2 正式收口为 `M2 = BLOCKED / FAIL-CLOSED`（独立 Research/Data-feasibility
track）。该结果不阻断当前 Production/Alpha 主线**：P5（Track 1）、Evidence
Platform（Track 3）、R3、Alpha lifecycle、execution/OMS、既有 canonical
datasets、既有 production gates、live safety chain、CERTIFIED_CANDIDATE 驱动的
Production Handoff 均与 M2 无硬依赖。

推荐：**Option A（M2 终结收口）**；若后续明确需要 BBO research，再单独提出
新的 **M2' contract（Option B）** 并走新的人工 Gate。

## 2. M2 Final State（事实锁定，不变）

```text
M2   = BLOCKED / FAIL-CLOSED
M2-J = APPROVED → NOT BUILDABLE（Latest-6M 契约不可满足）
M2-B = validator 已更新，unit re-validation PASS；真实窗口层 FAIL-CLOSED
锚点 = 窗口起点（2026-02-28）5 symbols 全部无 snapshot/checkpoint；
       最早锚点 ADA/LINK 2026-07-20、SOL/NEAR/UNI 2026-08-10
L2   = NOT_ACHIEVED；L3/L4/L5 = NOT_PROVEN
```

## 3. Contract Failure

CryptoHFTData `binance_futures` orderbook archive 在 Latest-6M 窗口内
~78–89% 小时无 book-state 锚点，diff stream 无法从空簿重建（官方亦确认）。
按契约纪律：不缩小窗口、不换源、不用 Binance 补洞、不从空簿伪造 →
**契约不可满足 → FAIL-CLOSED**（证据：`2026-08-30-m2-final-closure/`）。

## 4. Mainline Dependency Matrix

| Mainline | M2 依赖 | 证据 |
| --- | --- | --- |
| R3 / R3 window | **NO-DEPENDENCY** | R3 为 OHLCV+funding 研究（H-FUNDREV/H-LIQX/H-VOLX 均 CLOSED）；`data/r3_window` 为 klines/funding；无 BBO 输入 |
| P5（M1 soak） | **NO-DEPENDENCY** | `pilot_soak_daily_check.py` + `pilot` 模块独立；P5_IN_PROGRESS，qualifying=[08-28,08-29]，与 M2 无共享数据 |
| Alpha lifecycle | **NO-DEPENDENCY** | layer7 研究路径不 import `orderbook_bbo` |
| Production Alpha | **NO-DEPENDENCY** | production 执行/alpha 使用既有 canonical OHLCV/pilot 数据 |
| Candidate / promotion | **NO-DEPENDENCY** | 仅依赖 `CERTIFIED_CANDIDATE`；North Star §2 明确“BBO 可能 Gate FAIL 而无 candidate” |
| execution / OMS | **NO-DEPENDENCY** | layer5 无 BBO import |
| 既有 canonical datasets | **NO-DEPENDENCY** | cryptohftdata long-window / r3_window / orderflow 与 BBO 分离 |
| 既有 production gates | **NO-DEPENDENCY** | evaluator/gate/preflight 不消费 BBO |
| live safety chain | **NO-DEPENDENCY** | kill/flatten/watchdog/preflight 与 M2 无关 |
| M2 BBO research 自身 | **RESEARCH-ONLY** | 唯一受影响的是 Track 2 自身 |

代码证据：全仓库仅 `orderbook_bbo.py`、`bbo_canonical_build.py` 及其测试
引用 BBO 链路；`src/`、`scripts/` 中无其他生产模块 import。

## 5. R3 / P5 / Alpha Impact

* **R3**：无影响——R3 窗口与研究家族均为 OHLCV/funding 基，已 CLOSED；M2 BBO
  从未是其输入。
* **P5**：无影响——P5 继续独立运行（day-0 2026-08-28T14:43:25Z；08-30..09-03
  待日检；PASS 需 7 qualifying days + 独立 verifier）。
* **Alpha / Production**：无影响——Production Handoff / R4–R7 /
  REAL_TRADING_ELIGIBLE 仅依赖 CERTIFIED_CANDIDATE；M2 成败与其解耦。

## 6. Engineering Findings（仅评级，不修复）

| Finding | 评级 | 说明 |
| --- | --- | --- |
| F1: checkpoint → 前一小时尾部导致 raw-order disorder | **FUTURE-M2'-ONLY** | 只影响 M2 BBO 真实锚定小时重放；对当前主线非阻塞 |
| F2: 锚定小时需排序后校验链 + 跨小时 book carry | **FUTURE-M2'-ONLY** | 仅当 M2' 重新构建锚定子集时才需要 |

两者均 **NON-BLOCKING**（对 Production/Alpha 主线）；不构成当前修复义务。

## 7. Options A/B/C/D（决策分析，不执行）

| 路线 | 主线影响 | 工程成本 | 数据风险 | 可达 Evidence Level | 是否值得继续 | 需改 Contract/Master Guide | 需新人工 Gate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A. M2 终结 | 无 | 低（收口文档） | n/a | 维持 NOT_PROVEN | **是（收口）** | 否 | 是（批准收口） |
| B. 新 M2'（anchor-available subset 窗口） | 无 | 中（排序修复+book carry+新契约+3 周×5 symbols acquisition） | 链仍依赖 provider checkpoint；窗口非 6M | L2（条件性，锚定子集）；L3/L4/L5 NOT_PROVEN | 仅在明确需要 BBO research 时 | **是（新 M2' contract）** | **是** |
| C. 请求官方 backfill checkpoint | 无 | 低-中（外部依赖/等待） | provider 本地生成 checkpoint，历史 backfill 可能不可行 | 取决于是否获得锚点 | 不确定 | 是（如窗口变化） | 是 |
| D. 新数据源 | 无（research-only） | 高（新源审计+E2E） | 视 source | 视 source | 另行评估 | 是（新 contract） | 是 |

## 8. Recommended Decision

**A（立即）**：M2 作为独立 Research/Data-feasibility track 以
`FAIL-CLOSED` 收口；不阻断 Track 1/3 与 Production 主线。**B（条件性未来）**：
若后续明确需要 BBO research，再以新窗口/锚点感知语义提出 M2' contract 并走
新的人工 Gate；C/D 仅作为显式替代方案，需新契约批准。

## 9. Required Human Gate

1. 批准 M2 正式收口（`M2 = BLOCKED / FAIL-CLOSED`，Research track 终结）；
2. 确认 Track 1（P5）与 Track 3 继续按既有计划推进；
3. 记录：若未来需要 BBO research → 新 M2' contract（新窗口/新 Gate）。

## 10. Explicit Non-Actions

未修改 Master Guide / Current Technical Direction / Gate / evaluator / P5 /
canonical build / acquisition / validator / 测试；未新增 M2' contract；未改变
任何 live / acquisition / canonical / prereg / Discovery / OOS 状态；未 push/PR。

## 11. Verification（真实输出）

* `git status` / HEAD `97b33fd`（master，ahead 64，未 push）
* `pytest tests/test_orderbook_bbo.py tests/test_bbo_canonical_build.py`
  → **41 passed**（M2 单元基线不变，本轮 0 代码改动）
* Frozen Zone / Master Guide / CTD / Gate/evaluator / `data/r3_window` /
  P5 continuity：**0 diff**；staged：**0**；USER WIP 原样
