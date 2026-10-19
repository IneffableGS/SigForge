# Baseline and HD Closure Report — 2026-10-13

## 基线(起止)

| 项 | 开始 | 结束 |
|---|---|---|
| HEAD / branch | `139eef6ea6…` / `master` | 相同 |
| tracked dirty | 39 | 39 |
| untracked | 320 | 327(+7 本目录文档) |
| staged | 0 | 0 |
| Frozen Zone | 0 触碰(本轮 E2 授权写入除外,见 E2 报告) | 同 |
| manifest | 未动 | 未动 |

## HD 收口

- **HD-07(IMPLEMENTED+TESTED,正式签署待有权主体):** R1 regime 权威实现(RegimeEngineV3 由同一决策时点 MarketSnapshot 派生);空 snapshot fail-closed(REGIME_UNDETERMINED);真实引擎消费 verified(ranging→OPEN_LONG→持久化→回读;unsupported regime→REJECT 零持久化)。测试:test_hd07_regime_integration.py 3/3。
- **HD-08(语义收口完成,E2 见独立报告):** free/total 语义已区分并实现(free=available_balance_usdt;total=新增权威接口);UNKNOWN fail-closed;free 不再隐式替代 total(用户决策 1.2 落实)。
- **HD-09(IMPLEMENTED+TESTED):** coordinator 唯一编排入口;幂等(重复编排→同 ID/单行);拒绝路径零持久化;legacy 绕行被 C07 拒绝(test_m07_d)。
- 正式批准状态:三项 **OPEN/未 APPROVED**(等待签署记录;技术实现完成 ≠ 领域语义批准)。
