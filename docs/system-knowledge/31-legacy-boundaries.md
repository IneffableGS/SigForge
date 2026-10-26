# 31 — Legacy Boundaries（§18）

> VERIFIED_AT_HEAD · HEAD `6068a87`

- CANONICAL：准入链（决策→意图适配器 / 意图闸门 / 执行权限，C06/C07/C08） / 生产执行授权（D7）/ claim plane 函数 /qualification producer/registry/OMS 边界。
- LEGACY：analyze/trade/serve/workflow/freqtrade/paper/shadow/legacy_adapter/intent_adapter fallback/bench-ep1 脚本/H-BBO-CD（unit 进程）。
- EXPERIMENTAL：orderbook/BBO、5m cadence、R8 measurement-only。
- FIXTURE：tests/（隔离）。SYNTHETIC：bench 输出（禁入 measured）。
- 可复用算法：_edge_stats、IC 计算、MA 规则思想（方法层，非输出）。
- 可复用数据：公开 klines（重拉，非旧输出）； universe 文件（只读）。
- 可复用 contract：EvaluationLedger 存储格式、panel DB schema（读）。
- 绝不能作 canonical producer：legacy_adapter、intent_adapter fallback、analyze 输出、paper/shadow truth、bench/injected。
