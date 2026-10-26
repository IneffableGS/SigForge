# 21 — TradeIntent → Execution（§16）

> VERIFIED_AT_HEAD · HEAD `6068a87`

链：生产执行授权（D7）→ 决策→意图适配器（C06）（sole owner；30+ 拒绝码；Provenance v2 + authorization_id；strategy_source=None）
→ 意图闸门（C07）（逆解析 + 授权 linkage + id）→ 执行权限（C08）（生产模式强制 gate；委托 pipeline）
→ canonical_submission（gate→reserve→propose→confirm→mark；VS-01C）
→ OMS.execute_intent/execute_command（唯一边界；调用方仅 pipeline 内部）
→ BinanceExchange（幂等 clientOrderId；resolve_fill 真实 fee；reduce-only close 带验证）
→ record_fill（provenance 透传）→ ExecutionTruthStartup + reconciliation。

- VS-01A/B/C PASS；VS-01D STOP-BEFORE-ORDER（零 foundation 实物时诚实停止；demo ping 通）。
- Replay 保护：意图闸门 resolve + adapter-verify 双层查 ledger；消费后重放死在意图闸门。
- 失败语义：OMS 拒 → ABORTED（消费掉单次 attempt）；重试需新 human auth（无安全 retry 即 BLOCKED）。
- 真实下单条件（§30-Q18）：persisted canonical Decision + 有效的生产执行授权 + 准入链全过 + attempt 可用 + venue 就绪 + 人类批准（demo/real 按 env 隔离；mainnet 另需 --confirm-live）。
