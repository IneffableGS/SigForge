# UI 国际化说明与术语表

## 用法

- 组件：`const { t, formatTime, formatDateTime } = useI18n();`，`t('namespace.key', { param })`。键有 TS 类型检查，写错即编译失败。
- 非 React 代码（utils / hooks 里生成的文案）：`translate(key, params)`，按当前语言生成；组件仍需调用 `useI18n()` 才会在切换时重渲染。
- 新增文案：在 `messages/<namespace>.ts` 的 `defineMessages(zh, en)` 中**同时**写中英文（英文缺键或多键都是编译错误），新命名空间需在 `messages/index.ts` 注册。
- 占位符写作 `{name}`，两种语言必须使用同一组占位符（`__tests__/i18n.test.ts` 校验）。
- 守护测试会扫描 `src/` 下除 `i18n/`、测试与生成代码之外的源码，出现中文字符即失败；英文硬编码靠代码评审。

## 不翻译的内容

- 后端返回的数据（理由、说明、新闻标题、错误 detail）、交易对、ID、哈希、文件路径、命令行。
- 机器可读状态码与枚举：`LONG/SHORT`、`BUY/SELL`、`HALTED/NORMAL/UNKNOWN`、`PASS/FAIL`、`CLAIMED/FALSIFIED`、审计级别 `INFO/GATE/...` 与平面 `Cognition/Policy/...`。
- 指标名与通用缩写：RSI、MACD、EMA、ATR、IC、IC_IR、DSR、PSI、KS、OOS、bps、APR、OI、PnL、HITL、OMS、TradeIntent、Kill Switch、Gross Edge、PortfolioEngine。
- 数值格式：金额、百分比、bps 等一律沿用 `utils/math.ts` 的固定 `en-US` 格式，与界面语言无关；时间统一为 24 小时制。

## 术语对照

| English | 简体中文 |
| --- | --- |
| Execution Truth / OMS truth | 执行真相（文案中保留 "OMS truth"） |
| Economic truth | 经济真相 |
| Production execution authorization | 生产执行授权 |
| Production execution eligibility | 生产执行资格 |
| Human approval / HITL | 人工批准 / 人工介入（HITL） |
| Decision Council / seat | 决策委员会 / 席位 |
| Consensus stance / conviction | 共识立场 / 信心水平 |
| Market regime | 市场状态 |
| Net edge / Gross edge | 净 Edge / Gross Edge（毛优势） |
| Claim gate | 声明闸门 |
| Preregistration | 预注册 |
| Certification / qualification | 认证 / 资格审查 |
| Walk-forward / purge / embargo | Walk-forward / Purge / Embargo（保留原文） |
| Deflated Sharpe Ratio | 缩减夏普比率（DSR） |
| Falsification | 证伪 |
| Alpha decay | Alpha 衰减 |
| Circuit breaker | 熔断 |
| Emergency flatten | 紧急平仓 |
| Simulated / paper account | 模拟账户 |
| Mark / index price | 标记价格 / 指数价格 |
| Funding rate | 资金费率 |
| Open interest | 持仓量（OI） |
| Basis | 基差 |
| Isolated leverage | 逐仓杠杆 |
| Notional | 名义价值 |
| Margin | 保证金 |
| Slippage | 滑点 |
| Stop loss / take profit | 止损 / 止盈 |
| Fill | 成交 |
| Universe (trading / research) | 交易池 / 研究池（标的池） |
