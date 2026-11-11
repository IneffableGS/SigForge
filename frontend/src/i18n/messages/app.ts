import { defineMessages } from '../define';

export default defineMessages(
  {
    trading: {
      cockpit: '合约',
      council: '决策合议',
      execution: 'OMS',
    },
    research: {
      overview: '研究主线',
      factors: '因子库',
      discovery: '因子挖掘',
      validation: '假设与验证',
      evidence: '证据与认证',
      literature: '量化核心论文库',
    },
    models: {
      experiments: '模型实验',
      backtests: '策略构建与回测',
      strategies: '孵化运行',
      runs: '运行明细',
      attribution: '交易归因',
      channels: '执行通道与风控',
    },
    governance: {
      simulation: '受控模拟与意图真相',
      audit: '审计记录',
      alerts: '告警记录',
    },
    positions: {
      titleDemo: '活跃持仓（Binance Demo 账户）',
      titleMainnet: '活跃持仓（Binance 只读账户）',
      openCount: '{n} 笔持仓',
      empty: '当前无持仓。',
      unreadable: '账户持仓不可读（主网只读密钥未认证，或读不到 Demo 账户状态），无法显示持仓。',
      size: '规模：{size} @ {price}',
      close: '到 OMS 平仓',
      openDesk: '打开执行台（OMS）',
    },
    footer: {
      workbenches: '工作台：总览 | 交易台 | 因子与假设研究 | 模型与策略 | 治理 | 市场数据 | 设置',
      tagline: '确定性策略与执行真相',
    },
  },
  {
    trading: {
      cockpit: 'Contracts',
      council: 'Decision Council',
      execution: 'OMS',
    },
    research: {
      overview: 'Research Main Line',
      factors: 'Factor Library',
      discovery: 'Factor Discovery',
      validation: 'Hypotheses & Validation',
      evidence: 'Evidence & Certification',
      literature: 'Quant Literature Library',
    },
    models: {
      experiments: 'Model Experiments',
      backtests: 'Strategy Construction & Backtests',
      strategies: 'Incubation Desk',
      runs: 'Run Detail',
      attribution: 'Trade Attribution',
      channels: 'Execution Channels & Risk',
    },
    governance: {
      simulation: 'Controlled Simulation & Intent Truth',
      audit: 'Audit Log',
      alerts: 'Alert Log',
    },
    positions: {
      titleDemo: 'Active Positions (Binance Demo account)',
      titleMainnet: 'Active Positions (Binance read-only account)',
      openCount: '{n} open',
      empty: 'No open positions.',
      unreadable: 'The account positions are not readable (the mainnet read-only key is not authenticated, or the Demo account status cannot be read); positions cannot be shown.',
      size: 'Size: {size} @ {price}',
      close: 'Close in OMS',
      openDesk: 'Open Execution Desk (OMS)',
    },
    footer: {
      workbenches: 'Workbenches: Overview | Trading Desk | Factor & Hypothesis Research | Models & Strategies | Governance | Market Data | Settings',
      tagline: 'Deterministic Policy & Execution Truth',
    },
  },
);
