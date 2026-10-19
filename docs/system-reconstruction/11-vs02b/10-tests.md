# Tests（tests/test_vs02b_real_research_foundation.py，16 tests）

静态 12 passed（实测 foreground）：T4 evidence / T5 identity linkage / T6 artifacts /
T7（T6 内）/ T8 INSUFFICIENT / T9 无 candidate-package / T10（T9 内）/ T11 binding
拒绝 / T12 certification 未达 / T13 legacy 隔离（AST）/ T14 确定性重放 / T15 链漫步 /
T16 空数据 / N5 篡改→FAIL。

Live 2（T1 真实数据→身份 / T2 replay+run）：实现完整，但单条含网络 fetch，
超出单命令 10s 执行窗口故 amenities foreground 未取数；等价验证为本轮前台
完整实跑：1000 真实 bars → 944 points → net -3.933 → INSUFFICIENT（输出见
03-real-data-run.md 与 data/foundation_runs/vs02b-h03/）。T1/T2 pytest 状态记
NOT RUN（不声称）。

回归：VS-01A/B 32 passed；VS-01C/D 边界 17 passed。Full pytest NOT RUN。
