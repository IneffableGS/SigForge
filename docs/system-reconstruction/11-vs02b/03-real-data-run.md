# Real-Data Run（H03 / BTC/USDT 1h / 1000 bars）

- Source：CcxtOHLCVSource(testnet=False, spot) 公开 klines（只读、无 auth、无订单）。
- Dataset：`data/foundation_runs/vs02b-h03/dataset/bars.jsonl`（1000 行）+ manifest。
- Run：HISTORICAL_REMEASUREMENT，run_id 50ce0726…（content-addressed）。
- OOS：944 points（MA20/50 规则，prob 1.0/0.0，horizon 6，regime 按 vol 中位）。
- Evidence：net -3.933bps，ci_low -14.895，n=497（long leg），type RESEARCH_OOS_EDGE。
- 结论：MA-crossover 在本窗口未跑赢成本——诚实负结果，正是系统要能表达的。
