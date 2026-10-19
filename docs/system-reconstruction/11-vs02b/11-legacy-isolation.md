# Legacy Isolation

- research_foundation_run.py 的 import 边：AST 断言无 analyze/trade/workflow/freqtrade/shadow/legacy_adapter/paper/serve（T13）。
- layer7 依赖仅为 canonical-run 既有函数（pipeline/validation/registry），非 legacy trade 输出。
- claim plane（evaluate_claim）未消费——避免了“legacy 输出→canonical artifact” shortcut；代价是 INSUFFICIENT（诚实）。
- H-BBO-CD 等 unit 进程未碰；registry H03 只读消费。
