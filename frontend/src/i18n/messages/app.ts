import { defineMessages } from '../define';

export default defineMessages(
  {
    trading: {
      cockpit: '合约',
      council: '决策合议',
      execution: 'OMS',
    },
    research: {
      pipeline: '研究流水线',
      evidence: 'Alpha 验证与证据',
      scorecard: '假设登记簿',
      lifecycle: '假设生命周期',
      literature: '量化核心论文库',
      screening: '研究筛选',
    },
    models: {
      strategies: '策略运行台',
      runs: '运行明细',
      attribution: '交易归因',
      evaluation: '模型评估',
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
      workbenches: '工作台：总览 | 交易驾驶舱 | 研究实验室 | 模型与策略 | 治理 | 市场数据 | 设置',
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
      pipeline: 'Research Pipeline',
      evidence: 'Alpha Validation & Evidence',
      scorecard: 'Hypothesis Registry',
      lifecycle: 'Hypothesis Lifecycle',
      literature: 'Quant Literature Library',
      screening: 'Research Screening',
    },
    models: {
      strategies: 'Strategy Desk',
      runs: 'Run Detail',
      attribution: 'Trade Attribution',
      evaluation: 'Model Evaluation',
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
      workbenches: 'Workbenches: Overview | Trading Cockpit | Research Lab | Models & Strategies | Governance | Market Data | Settings',
      tagline: 'Deterministic Policy & Execution Truth',
    },
  },
);
