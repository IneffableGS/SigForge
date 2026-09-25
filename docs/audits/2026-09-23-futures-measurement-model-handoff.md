# SigForge Futures Measurement Model Handoff

日期：2026-09-23  
审计类型：只读最终交接审计  
范围：Futures measurement-only runtime、治理边界、研究对象状态与安全状态

## 1. CURRENT STATE

| 项目 | 状态 | 当前事实 |
| --- | --- | --- |
| Research provenance | READY | 现有 `BM-EDGE-ROUNDTRIP-1` provenance、lock、dataset identity 与 binding 完整；其 market 仍为 Spot。 |
| Futures research identity | MISSING | 尚未创建独立 Futures research unit identity；不得复用或原地迁移 Spot identity。 |
| Futures authorization | HUMAN GATE | 现有 `BM-AUTH-1` 仍为 `BTC/USDT`、`ETH/USDT`、`maximum_notional=25`；不满足 USDT-M Futures 目标，需新授权。 |
| Measurement runtime | READY | `futures_measurement.py` 与 `futures_measurement_runtime.py` 提供 Frozen Zone 外的离线、measurement-only contract/runtime；默认 fail-closed。 |
| Arrival BBO | BLOCKED | `ARRIVAL_BBO_EXECUTION_PATH = BLOCKED_BY_FROZEN_ZONE`；执行路径 capture 未部署，不能声称已有 entry/exit durable binding。 |
| Real fill | NOT REACHED | 没有真实 order、ack、fill 或 exchange trade row。 |
| Fee provenance | MISSING | runtime 具备实际 commission provenance contract；当前没有真实 fill commission asset/trade mapping。 |
| Funding provenance | MISSING | runtime 具备 realized/`NONE_OBSERVED` contract；当前没有绑定到本研究 lifecycle 的真实 funding event。 |
| Flat verification | READY | runtime 提供 HEDGE position-side flat verifier；真实 Futures lifecycle 尚未执行，因此没有真实 flat proof。 |
| EconomicSample | READY | 仅允许 entry/exit fill、数量闭合、fee/funding、BBO、identity 与 flat verification 全部满足时形成 `COMPLETE` sample；当前未创建 sample。 |
| ResearchRun | NOT REACHED | `research_run_binding.json` 明确为 `NOT_PERSISTED_PENDING_REAL_SAMPLES`；没有 zero-sample canonical run。 |
| ResearchResult | NOT REACHED | 没有 sample-bearing ResearchRun，未生成 ResearchResult。 |
| ResearchEvidence | NOT REACHED | 未生成生产 ResearchEvidence。 |
| Qualification | NOT REACHED | 未进入 Qualification。 |
| Candidate | NOT REACHED | 未生成 Candidate。 |
| Certification | NOT REACHED | 未生成 CertificationDecision。 |
| Production Authority | NOT REACHED | 未生成或修改 Production Strategy Authority。 |
| StrategyDecision | NOT REACHED | Futures runtime 未接入 StrategyDecision。 |
| TradeIntent | NOT REACHED | Futures runtime 未接入 TradeIntent。 |
| C07/C08 | READY | 既有治理实现保持不变；本轮 runtime 未接入其生产执行 seam。 |
| `REAL_MEASUREMENT_AUTHORIZED` | HUMAN GATE | 当前仍为 `FALSE`；`submit_entry()` 在 false 时抛出 `REAL_MEASUREMENT_NOT_AUTHORIZED`。 |
| `REAL_TRADING_ELIGIBLE` | BLOCKED | 当前仍为 `FALSE`；本轮未改变，也不得由本任务提升。 |

审计基线：

```text
HEAD = e458222b53bb6f26913bd720153457ba437afb7e
BRANCH = master
HEAD...origin/master = 3 0
workspace = dirty/untracked content preserved
```

现有 Spot 对象仍明确声明：

```text
admission.json: data_universe.market = spot
preregistration.md: real execution spine = binance spot
BM-AUTH-1: BTC/USDT, ETH/USDT, maximum_notional = 25
```

因此当前 Spot `BM-EDGE-ROUNDTRIP-1` 没有被错误迁移为 Futures；Futures identity、
authorization 与 canonical account scope 仍缺失。

## 2. COMPLETED ENGINEERING

本阶段已完成的 Frozen Zone 外工程：

- `src/sigforge/contracts/futures_measurement.py`
  - `DECLARED` / `OBSERVED` / `DERIVED` / `UNKNOWN` provenance 分类。
  - USDT-M Futures scope、venue filter、账户快照、订单/确认/成交、fee、funding、HEDGE exit、flat verification 与 measurement identity contract。
- `src/sigforge/application/futures_measurement_runtime.py`
  - dependency-injected exchange client boundary。
  - Futures symbol/filter 与 BTC `minNotional >= 50` / ETH venue filter 校验。
  - account/order→ack→fill、duplicate/mismatch fill、fee/funding、HEDGE side mapping、flat verification 与 complete-only sample/sequence gate。
  - `REAL_MEASUREMENT_AUTHORIZED=False` 时 fail-closed；未连接 Production Strategy。
- `tests/test_futures_measurement_runtime.py`
  - deterministic offline coverage for the Futures contract/runtime boundaries。
- `tests/test_bootstrap_measurement_e2e.py`
  - 仅修复过期 test-only 日期 fixture；未放宽生产 authorization guard 或治理语义。

静态核验确认 Futures runtime 未导入或调用 Production Strategy、StrategyDecision、
TradeIntent、C07/C08 或 `layer5_execution`。

## 3. VERIFICATION

本轮实际运行：

```text
focused runtime/bootstrap files = 31 passed
expanded handoff-focused set = 74 passed
failed = 0
compileall = PASS
git diff --check = PASS
Frozen Zone diff = 0
```

扩展集合包含 Futures runtime、bootstrap e2e/governance 与 `test_m2_*.py`。旧交接材料
中的“217 focused tests passed”在本轮命令范围内无法复现；本报告采用本轮实际输出
`74 passed`，不沿用旧数字。

## 4. REMAINING WORK

按最短安全顺序：

1. **Human Gate：Futures research identity**  
   批准独立 USDT-M Futures research unit、canonical symbols、notional policy
   （BTC 至少 50 USDT）、window、attempt/sample cap 与 account scope；不得修改旧
   Spot identity。
2. **工程实现：真实 provenance 接线**  
   在不触碰 Frozen Zone 的前提下，由后续任务把已实现 runtime 与获批 Futures
   research-unit/authorization、account scope、实际 fee/funding、order/ack/fill、
   flat verification 接线。
3. **Frozen Zone Gate：arrival-BBO execution path**  
   如果要把 arrival BBO 与 submission/ack/fill 建立 durable execution-path binding，
   先取得独立 Frozen Zone Human Gate；本报告不实现、不绕过。
4. **Human Gate：`REAL_MEASUREMENT_AUTHORIZED`**  
   仅在 Futures identity、authorization、provenance 与 BBO gate 满足后，单独决定
   是否授权真实 measurement；不得自动开启。
5. **真实 measurement**  
   仅在明确授权后执行 bounded、非自动循环的真实 lifecycle；本轮未执行。
6. **Research canonicalization**  
   只有真实、完整、可审计的 sample 才能进入 sample-bearing `ResearchRun` /
   `CanonicalSequence`，再按既有主线推进 ResearchResult/Evidence/Qualification。
7. **后续 Research → Authority 主线**  
   继续遵守既有 Qualification → Candidate → Certification → Production Authority
   → StrategyDecision → TradeIntent → Policy/Risk/HITL → OMS → Binance → Execution
   Truth 主线；本轮未进入该路径。

## 5. NEXT MODEL INSTRUCTIONS

可直接复制以下启动指令：

```text
你接手的是 SigForge Futures measurement handoff，不要重新审计整个仓库，
不要重新设计 Research 架构，也不要重新设计 Futures measurement runtime。

当前事实：
- HEAD=e458222b53bb6f26913bd720153457ba437afb7e，branch=master，ahead origin/master 3。
- 已有 Frozen Zone 外的 futures_measurement contract/runtime 与 deterministic tests。
- 当前 Spot BM-EDGE-ROUNDTRIP-1 保持不变；不要原地迁移为 Futures。
- Futures research identity、Futures authorization、canonical account scope 尚未获批。
- ARRIVAL_BBO_EXECUTION_PATH=BLOCKED_BY_FROZEN_ZONE。
- REAL_MEASUREMENT_AUTHORIZED=FALSE；REAL_TRADING_ELIGIBLE=FALSE。
- 不要碰 Production Authority、StrategyDecision、TradeIntent、C07/C08 或 layer5_execution。
- 不要执行真实订单、撤单、开平仓、资金动作或真实 measurement。

下一步只从剩余 blocker 开始：
1. 等待/记录独立 Futures research-unit 与 authorization Human Gate；
2. 若需要 execution-path arrival-BBO，先走 Frozen Zone Gate；
3. 保持 REAL_MEASUREMENT_AUTHORIZED=false，直到另行获得明确授权。
```

## 6. HARD SAFETY STATE

```text
REAL_MEASUREMENT_AUTHORIZED = FALSE
REAL_TRADING_ELIGIBLE = FALSE
MAINNET ORDERS = NONE
FUNDS MOVEMENT = NONE
Frozen Zone = 0 diff
Production Strategy = NOT TOUCHED
ARRIVAL_BBO_EXECUTION_PATH = BLOCKED_BY_FROZEN_ZONE
```

本轮没有 commit、push、下单、撤单、开仓、平仓、转账、杠杆/保证金/持仓模式修改，
也没有生成 synthetic Research/Candidate/Certification/Authority artifact。

## 7. STOP

交接审计报告完成后停止。不得继续实现 arrival-BBO、启动真实 measurement 或修改
任何治理语义。
