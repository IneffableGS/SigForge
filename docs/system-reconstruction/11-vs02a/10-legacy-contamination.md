# Legacy Contamination（§15）

- analyze/trade/serve/workflow：LEGACY DEPENDENCY（功能路）——产出 L2→L4 决策与 paper/shadow，不进 canonical Qualification；风险：新人误作 research 输入。
- freqtrade：LEGACY（执行备选），非 canonical execution path。
- legacy_adapter / intent_adapter fallback：LEGACY（canonical adapter 已隔离：STRATEGY_DECISION 源返 None）。
- research_pipeline.py:228 等 alpha measure/claim 链：EXPERIMENTAL→LEGACY 待确权——claim plane 输出真实但 plane 归属未在 canonical 侧复用；属“legacy research output → canonical qualification”潜在 shortcut，当前无生产调用故为风险而非事实污染。
- 结论：无已发生的跨域污染（ importer 审查：canonical 左半边模块不 import legacy trade 路径）；最大风险是 criterion artifacts 若贪快用 legacy 输出冒充——VS-02B 必须禁。
