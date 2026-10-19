# Current State 事实地图

## GREEN = 已实现+已验证+canonical

- L0/L1 身份/时钟/回放/eligibility；C06/C07/C08 fail-closed 脊柱；OMS 基础；D7 authorization；Certification entry（含 binding precondition HEAD）；STOP-7/HG-D-1/HG-C1-1/D-1 语义关闭。
- 证据：`codegraph status` Files 2180/Nodes 36k up-to-date；`pytest tests/test_certification_binding_entry.py` 19 passed（本轮实测）。

## YELLOW = 已设计/部分实现/未闭环

- Research->Evidence->Qualification->Candidate->Package->Certification->Authority：合约+store 全，缺 confidence producer 与 cost carrier 实现。
- EconomicSample 合约+lifecycle 聚合：fee NULL / funding/slippage NA 下仍可建 partial sample。
- R8 measurement-only + futures measurement（demarcation：no StrategyDecision/TradeIntent/C08/layer5）。

## RED = 阻断主线

- R1：canonical confidence 无 producer（C06 恒失败）。
- R2：17bps 无独立 Research-owned carrier 实现（HG-C1-1 仅方向）。
- R3：fee/slippage/funding 真实回灌未闭合（EconomicSample 完整可认证性受限）。
- R4：Evaluation 回环无 canonical 消费（EconomicSample->Research 断）。

## GRAY = Legacy/非 canonical/暂不需要

- legacy_adapter / intent_adapter fallback（confidence or 0.5）/ 旧 L1-L5 analyze-trade / freqtrade\(-native fallback 仅平仓\) / paper-shadow / workflow bridge / pilot / freqtrade/ 目录。

## BLACK = Unknown

- Evaluation canonical owner；5m cadence 是否进 whitelist（HG-1 {4h,5m} 待批）；FINDING-3（STOP-7 §10 OPEN 项）；未提交 11 modified 中 research_run_store/canonical.py 等是否引入新断点（需 diff 审）。

## 测试现实

- 948 测试文件（tests/test*.py）+ governance 23。覆盖：contract/identity/binding/fail-closed 强；runtime assembly（foundation offline）中；production assembly/真实 Binance truth/经济 truth 弱；“测试通过 != 主链成立”（主链卡在 confidence，非测试数问题）。
