import { defineMessages } from '../define';

export default defineMessages(
  {
    empty: '尚未运行命令。命令在页面内解释，不会启动系统进程。',
    title: 'SigForge 交互式 CLI',
    gateway: 'FastAPI 与 CLI 网关',
    placeholder: '输入命令（例如 sf analyze BTC/USDT）',
    send: '执行命令',
    analyze:
      '已请求后端决策管线分析 {symbol}（结果见 Pipeline 面板；无模型时后端 fail-closed）。\n[决策委员会] 当前共识：{stance}（Conviction：{conviction}%）。',
    askSummary: '[只读摘要 - {symbol}]\n委员会立场：{stance}。\nFunding / OI：本控制台不拉取，见行情面板。',
    askAudit: '已执行只读 Ask 摘要："{cmd}"',
    forecast:
      '后端预测（{symbol}，最近一次分析）：\n* 周期：{bars} 根 {tf} K 线\n* 趋势：{trend}\n* 预期收益：{ret} bps\n* 模型置信度：{conf}（启发式分数，不是校准概率）',
    alphaReport:
      'Alpha 生命周期台账中的假设计数（不代表门禁结论）：\n总数：{total}\nbacklog：{backlog} / validating：{validating} / passed：{passed}\nshadow：{shadow} / small_capital：{smallCapital} / production：{production}',
    opsGate: 'Safety State（后端 kill switch 状态）：{state}\n运行 python -m sigforge.governance check 获取门禁结论',
    unknown: '未识别的命令："{cmd}"。本控制台只是前端快捷面板，未向后端发送任何命令。',
  },
  {
    empty: 'No command run yet. Commands are interpreted in the page; no system process is started.',
    title: 'SigForge Interactive CLI',
    gateway: 'FastAPI & CLI Gateway',
    placeholder: 'Enter a command (e.g. sf analyze BTC/USDT)',
    send: 'Run command',
    analyze:
      'Requested a backend decision-pipeline analysis of {symbol} (see the Pipeline panel; the backend fails closed without a model).\n[Decision Council] Current consensus: {stance} (Conviction: {conviction}%).',
    askSummary: '[READONLY SUMMARY - {symbol}]\nCouncil stance: {stance}.\nFunding / OI: not fetched by this console, see the market panels.',
    askAudit: 'ReadOnly Ask summary executed: "{cmd}"',
    forecast:
      'Backend forecast ({symbol}, last analysis):\n* Horizon: {bars} × {tf} bars\n* Trend: {trend}\n* Expected return: {ret} bps\n* Model confidence: {conf} (a heuristic score, not a calibrated probability)',
    alphaReport:
      'Alpha hypothesis counts in the lifecycle ledger (not a gate verdict):\nTotal: {total}\nbacklog: {backlog} / validating: {validating} / passed: {passed}\nshadow: {shadow} / small_capital: {smallCapital} / production: {production}',
    opsGate: 'Safety State (backend kill switch status): {state}\nRun python -m sigforge.governance check for the gate verdict',
    unknown: 'Unrecognized command: "{cmd}". This console is only a frontend shortcut panel; nothing was sent to the backend.',
  },
);
