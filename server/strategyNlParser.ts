import { GoogleGenAI } from '@google/genai';
import {
  computeSpecDiff,
  INDICATOR_CATALOG,
  STRATEGY_SPEC_SCHEMA_VERSION,
  SUPPORTED_SYMBOLS,
  SUPPORTED_TIMEFRAMES,
  validateStrategySpec,
  type ClarificationQuestion,
  type ConditionClause,
  type ConditionGroup,
  type ConditionNode,
  type CrossSectionalFactorDef,
  type ExplicitAssumption,
  type IndicatorDef,
  type SpecDiffEntry,
  type StrategySpecV1,
  type SupportedTimeframe,
  type UnsupportedRequest,
  type ValidationReport,
} from './strategySpecDsl';

export type ParserMode = 'gemini_interactions' | 'deterministic_local_parser';

export interface ParseStrategyResponse {
  parserMode: ParserMode;
  llmConfigured: boolean;
  llmModel: string | null;
  llmError: string | null;
  spec: StrategySpecV1;
  validation: ValidationReport;
  needsClarification: boolean;
}

export interface ModifyStrategyResponse {
  parserMode: ParserMode;
  llmConfigured: boolean;
  llmModel: string | null;
  llmError: string | null;
  spec: StrategySpecV1;
  diffs: SpecDiffEntry[];
  changeSummaryZh: string;
  validation: ValidationReport;
}

export interface BacktestDiagnosisInput {
  runId: string;
  specHash: string;
  totalReturnPct: number;
  annualizedReturnPct: number;
  benchmarkReturnPct: number;
  excessReturnPct: number;
  maxDrawdownPct: number;
  sharpe: number;
  sortino: number;
  calmar: number;
  tradeCount: number;
  winRatePct: number;
  payoffRatio: number | null;
  profitFactor: number | null;
  avgHoldingBars: number;
  turnoverRatio: number;
  costDragPctOfGross: number | null;
  totalFeeUsdt: number;
  totalSlippageUsdt: number;
  netFundingUsdt: number;
  liquidationCount: number;
  cost2xReturnPct: number | null;
  cost2xSharpe: number | null;
  isReturnPct: number | null;
  oosReturnPct: number | null;
  isSharpe: number | null;
  oosSharpe: number | null;
  wfPositiveFolds: number;
  wfTotalFolds: number;
  paramSensitivityRangePct: number | null;
  worstRegimeName: string | null;
  worstRegimeReturnPct: number | null;
  bestRegimeName: string | null;
  bestRegimeReturnPct: number | null;
}

export interface DiagnosisSuggestion {
  id: string;
  titleZh: string;
  hypothesisZh: string;
  evidenceZh: string;
  instruction: string; // Can be sent directly to /api/strategy-builder/modify
}

export interface BacktestDiagnosisResponse {
  parserMode: ParserMode;
  llmConfigured: boolean;
  llmModel: string | null;
  llmError: string | null;
  overallAssessmentZh: string;
  keyFindingsZh: string[];
  overfittingRisksZh: string[];
  suggestions: DiagnosisSuggestion[];
  caveatZh: string;
}

const GEMINI_MODEL = 'gemini-4-hydrogen';

function getGeminiClient(): GoogleGenAI | null {
  const apiKey = (process.env.GEMINI_API_KEY || '').trim();
  if (!apiKey) return null;
  return new GoogleGenAI({
    apiKey,
    httpOptions: { headers: { 'User-Agent': 'aistudio-build' } },
  });
}

export function isGeminiConfigured(): boolean {
  return Boolean((process.env.GEMINI_API_KEY || '').trim());
}

// ---- Symbol, Timeframe & Numeric Extraction Helpers ----

const SYMBOL_ALIAS_MAP: Record<string, string> = {
  BTC: 'BTCUSDT',
  BITCOIN: 'BTCUSDT',
  比特币: 'BTCUSDT',
  ETH: 'ETHUSDT',
  ETHEREUM: 'ETHUSDT',
  以太坊: 'ETHUSDT',
  SOL: 'SOLUSDT',
  SOLANA: 'SOLUSDT',
  BNB: 'BNBUSDT',
  XRP: 'XRPUSDT',
  DOGE: 'DOGEUSDT',
  AVAX: 'AVAXUSDT',
  LINK: 'LINKUSDT',
  ADA: 'ADAUSDT',
  SUI: 'SUIUSDT',
  NEAR: 'NEARUSDT',
  LTC: 'LTCUSDT',
};

const DEFAULT_CS_UNIVERSE = [
  'BTCUSDT',
  'ETHUSDT',
  'SOLUSDT',
  'BNBUSDT',
  'XRPUSDT',
  'DOGEUSDT',
  'AVAXUSDT',
  'LINKUSDT',
];

function extractSymbols(prompt: string): { symbols: string[]; explicit: boolean } {
  const upper = prompt.toUpperCase();
  const found = new Set<string>();
  for (const [alias, sym] of Object.entries(SYMBOL_ALIAS_MAP)) {
    if (alias.length <= 4 && /^[A-Z]+$/.test(alias)) {
      const re = new RegExp(`(^|[^A-Z0-9])${alias}(USDT)?([^A-Z0-9]|$)`);
      if (re.test(upper)) found.add(sym);
    } else if (prompt.includes(alias) || upper.includes(alias)) {
      found.add(sym);
    }
  }
  for (const sym of SUPPORTED_SYMBOLS) {
    if (upper.includes(sym)) found.add(sym);
  }
  if (found.size > 0) return { symbols: Array.from(found).slice(0, 12), explicit: true };
  return { symbols: ['BTCUSDT'], explicit: false };
}

function extractTimeframe(prompt: string): { timeframe: SupportedTimeframe; explicit: boolean } {
  const p = prompt.toLowerCase();
  if (/(15\s*m|15\s*分|十五分)/.test(p)) return { timeframe: '15m', explicit: true };
  if (/(4\s*h|4\s*小时|四小时)/.test(p) && !/(4\s*h|4\s*小时).*(过滤|确认|大周期|趋势过滤)/.test(p)) {
    return { timeframe: '4h', explicit: true };
  }
  if (/(1\s*d|日线|每日|日频|daily)/.test(p) && !/(日线|1d).*(过滤|大周期)/.test(p)) {
    return { timeframe: '1d', explicit: true };
  }
  if (/(1\s*h|1\s*小时|小时线|小时级|hourly)/.test(p)) return { timeframe: '1h', explicit: true };
  if (/(4\s*h|4\s*小时|四小时)/.test(p)) return { timeframe: '4h', explicit: true };
  return { timeframe: '1h', explicit: false };
}

function extractHigherTimeframeFilter(prompt: string, execTf: SupportedTimeframe): SupportedTimeframe | null {
  const p = prompt.toLowerCase();
  if (/(日线|1\s*d).*(过滤|确认|大周期|多头|趋势)/.test(p) && execTf !== '1d') return '1d';
  if (/(4\s*h|4\s*小时|四小时).*(过滤|确认|大周期|多头|趋势)/.test(p) && (execTf === '15m' || execTf === '1h')) {
    return '4h';
  }
  return null;
}

function extractUnsupportedRequests(prompt: string): UnsupportedRequest[] {
  const res: UnsupportedRequest[] = [];
  const checks: Array<{ re: RegExp; clause: string; reasonZh: string; reasonEn: string }> = [
    {
      re: /(推特|twitter|x平台|社交媒体|新闻情绪|舆情|马斯克|reddit|telegram)/i,
      clause: '社交媒体/新闻舆情数据',
      reasonZh: '当前离线量化回测引擎仅接入 Binance 历史 K 线与已结算资金费，未挂载新闻或社交媒体舆情数据源。',
      reasonEn: 'Social media / news sentiment feeds are not connected to the historical backtest engine.',
    },
    {
      re: /(链上|鲸鱼地址|巨鲸|glassnode|nansen|defillama|tvl|交易所流入流出|mev)/i,
      clause: '链上地址与资金流数据',
      reasonZh: '当前引擎未接入历史链上转账/地址标签数据库，不支持基于链上鲸鱼信号的回测。',
      reasonEn: 'Historical on-chain whale / wallet flow datasets are not available in the backtest engine.',
    },
    {
      re: /(期权|隐含波动率|gamma|delta对冲|deribit|最大痛点|skew|期权曲面)/i,
      clause: '期权曲面与希腊字母因子',
      reasonZh: '当前未挂载历史 Deribit 期权链与隐含波动率曲面，无法进行期权因子回测。',
      reasonEn: 'Historical options chains and implied volatility surfaces are not attached.',
    },
    {
      re: /(l3|逐笔委托|冰山单|盘口挂单撤单|高频|毫秒|1秒|tick级|做市挂单队列)/i,
      clause: '高频 Tick / L3 盘口微观结构仿真',
      reasonZh: '当前历史回测基于 15m/1h/4h/1d 已收盘 K 线，不支持 L3 订单簿排队、毫秒级高频或冰山单仿真。',
      reasonEn: 'Historical backtesting operates on 15m-1d closed OHLCV bars, not L3/tick microstructure queues.',
    },
    {
      re: /(自动实盘|直接下单|自动实盘交易|绕过审批|接管实盘|自动平仓实盘)/i,
      clause: '自动实盘下单/交易执行授权',
      reasonZh: '依据 SigForge 铁律，自然语言策略构建严格限定于离线研究与模拟回测，严禁接入实盘执行或绕过人工审批。',
      reasonEn: 'Natural language strategy builder is strictly offline research-only and cannot authorize live trading.',
    },
  ];
  for (const c of checks) {
    if (c.re.test(prompt)) {
      // Determine whether user also provided valid price/indicator logic; if not, mark blocking
      const hasSupportedSignal = /(均线|ema|sma|rsi|macd|布林|bollinger|atr|波动率|动量|趋势|突破|唐奇安|成交量|资金费|funding|均值回归|横截面|z-?score|标准差|多因子)/i.test(prompt);
      const isLiveExecRequest = c.clause.includes('实盘');
      res.push({
        clause: c.clause,
        reasonZh: c.reasonZh,
        reasonEn: c.reasonEn,
        blocking: !hasSupportedSignal || isLiveExecRequest,
      });
    }
  }
  return res;
}

function parseNumberMatch(prompt: string, regex: RegExp, fallback: number, min: number, max: number): { value: number; explicit: boolean } {
  const m = prompt.match(regex);
  if (m && m[1]) {
    const n = Number(m[1]);
    if (Number.isFinite(n) && n >= min && n <= max) return { value: n, explicit: true };
  }
  return { value: fallback, explicit: false };
}

function extractMaPeriods(prompt: string): { fast: number; slow: number; explicit: boolean } {
  // Match patterns like "10日和30日均线", "EMA(12, 26)", "20/60均线", "快线10慢线50"
  const pairMatch = prompt.match(/(?:ema|sma|ma|均线)[^\d]{0,8}(\d{1,3})\s*(?:日|周期|根|期)?\s*(?:和|与|\/|,|、|上穿|突破|交叉)[^\d]{0,8}(\d{1,3})/i);
  if (pairMatch) {
    const a = Number(pairMatch[1]);
    const b = Number(pairMatch[2]);
    if (a >= 2 && b >= 3 && a !== b) {
      return { fast: Math.min(a, b), slow: Math.max(a, b), explicit: true };
    }
  }
  const chineseFastSlow = prompt.match(/短期?[^\d]{0,6}(\d{1,3})[^\d]{0,12}长期?[^\d]{0,6}(\d{1,3})/);
  if (chineseFastSlow) {
    const a = Number(chineseFastSlow[1]);
    const b = Number(chineseFastSlow[2]);
    if (a >= 2 && b >= 3 && a !== b) return { fast: Math.min(a, b), slow: Math.max(a, b), explicit: true };
  }
  return { fast: 12, slow: 36, explicit: false };
}

function extractRiskParams(prompt: string): {
  stopLossPct: number | null;
  stopLossAtrMult: number | null;
  takeProfitPct: number | null;
  takeProfitAtrMult: number | null;
  trailingStopPct: number | null;
  maxHoldingBars: number | null;
  maxLeverage: number;
  maxDrawdownCircuitBreakerPct: number | null;
  assumptions: ExplicitAssumption[];
} {
  const assumptions: ExplicitAssumption[] = [];
  let stopLossPct: number | null = null;
  let stopLossAtrMult: number | null = null;
  let takeProfitPct: number | null = null;
  let takeProfitAtrMult: number | null = null;
  let trailingStopPct: number | null = null;
  let maxHoldingBars: number | null = null;

  const atrStopM =
    prompt.match(/(\d+(?:\.\d+)?)\s*(?:倍|x|×)\s*atr[^\d，,。；;、]{0,6}(?:固定)?(?:止损|stop)/i) ||
    prompt.match(/(?:止损|stop\s*loss)[^\d，,。；;、]{0,6}(\d+(?:\.\d+)?)\s*(?:倍|x|×)\s*atr/i);
  if (atrStopM) stopLossAtrMult = Math.min(10, Math.max(0.5, Number(atrStopM[1])));

  const atrTpM =
    prompt.match(/(\d+(?:\.\d+)?)\s*(?:倍|x|×)\s*atr[^\d，,。；;、]{0,6}(?:固定)?(?:止盈|take\s*profit)/i) ||
    prompt.match(/(?:止盈|take\s*profit)[^\d，,。；;、]{0,6}(\d+(?:\.\d+)?)\s*(?:倍|x|×)\s*atr/i);
  if (atrTpM) takeProfitAtrMult = Math.min(20, Math.max(0.5, Number(atrTpM[1])));

  const trailM =
    prompt.match(/(\d+(?:\.\d+)?)\s*%\s*(?:的)?(?:移动止损|追踪止损|移动止盈|追踪止盈|trailing(?:\s*stop)?)/i) ||
    prompt.match(/(?:移动止损|追踪止损|移动止盈|追踪止盈|trailing(?:\s*stop)?)[^\d，,。；;、]{0,6}(\d+(?:\.\d+)?)\s*%/i);
  if (trailM) trailingStopPct = Math.min(30, Math.max(0.5, Number(trailM[1])));

  const pctStopM =
    prompt.match(/(\d+(?:\.\d+)?)\s*%\s*(?:的)?(?:固定)?(?:止损|stop\s*loss)/i) ||
    prompt.match(/(?<!移动|追踪)(?:固定)?(?:止损|stop\s*loss)[^\d，,。；;、]{0,6}(\d+(?:\.\d+)?)\s*%/i);
  if (pctStopM && stopLossAtrMult === null) stopLossPct = Math.min(40, Math.max(0.5, Number(pctStopM[1])));

  const pctTpM =
    prompt.match(/(\d+(?:\.\d+)?)\s*%\s*(?:的)?(?:固定)?(?:止盈|take\s*profit)/i) ||
    prompt.match(/(?<!移动|追踪)(?:固定)?(?:止盈|take\s*profit)[^\d，,。；;、]{0,6}(\d+(?:\.\d+)?)\s*%/i);
  if (pctTpM && takeProfitAtrMult === null) takeProfitPct = Math.min(150, Math.max(1, Number(pctTpM[1])));

  const holdM = prompt.match(/(?:最多持仓|最大持仓|最大持有|持有不超过|hold(?:ing)?\s*max)[^\d，,。；;、]{0,6}(\d{1,3})\s*(?:根|周期|bar|小时)/i);
  if (holdM) maxHoldingBars = Math.min(300, Math.max(2, Number(holdM[1])));

  const levM = prompt.match(/(\d+(?:\.\d+)?)\s*(?:倍|x)\s*(?:杠杆|leverage)/i) || prompt.match(/(?:杠杆|leverage)[^\d]{0,6}(\d+(?:\.\d+)?)/i);
  const maxLeverage = levM ? Math.min(10, Math.max(1, Number(levM[1]))) : 2;
  if (!levM) {
    assumptions.push({
      field: 'risk.maxLeverage',
      value: '2x',
      reasonZh: '未指定杠杆上限，默认采用保守研究杠杆 2x（维持保证金率 0.5%）。',
      reasonEn: 'Max leverage not specified; defaulted to conservative 2x (0.5% maintenance margin).',
    });
  }

  const ddM = prompt.match(/(?:最大回撤|回撤熔断|drawdown)[^\d]{0,8}(\d+(?:\.\d+)?)\s*%/i);
  const maxDrawdownCircuitBreakerPct = ddM ? Math.min(60, Math.max(3, Number(ddM[1]))) : 20;
  if (!ddM) {
    assumptions.push({
      field: 'risk.maxDrawdownCircuitBreakerPct',
      value: '20%',
      reasonZh: '默认开启 20% 组合最大回撤研究熔断保护，防止极端尾部失真。',
      reasonEn: 'Default 20% max drawdown circuit breaker enabled for risk containment.',
    });
  }

  return {
    stopLossPct,
    stopLossAtrMult,
    takeProfitPct,
    takeProfitAtrMult,
    trailingStopPct,
    maxHoldingBars,
    maxLeverage,
    maxDrawdownCircuitBreakerPct,
    assumptions,
  };
}

// ---- Deterministic Bilingual Quantitative NL Parser ----

export function parseStrategyDeterministic(rawPrompt: string): StrategySpecV1 {
  const prompt = rawPrompt.trim();
  const lower = prompt.toLowerCase();
  const id = `sb_${Date.now().toString(36)}`;
  const assumptions: ExplicitAssumption[] = [];
  const clarifications: ClarificationQuestion[] = [];
  const unsupportedRequests = extractUnsupportedRequests(prompt);

  const symInfo = extractSymbols(prompt);
  const tfInfo = extractTimeframe(prompt);
  const riskInfo = extractRiskParams(prompt);
  assumptions.push(...riskInfo.assumptions);

  // Detect strategy archetype
  const isCrossSectionalMeanRev =
    /(横截面|截面|多币种组合|组合均值回归|偏离.*均值.*标准差|cross[- ]?sectional|stat(?:istical)?\s*arb|配对|统计套利)/i.test(prompt) &&
    /(均值回归|偏离|标准差|sigma|z-?score|回归|反转|mean[- ]?reversion)/i.test(prompt);

  const isMultiFactorPerp =
    /(多因子|multi[- ]?factor)/i.test(prompt) ||
    (/(趋势|动量|momentum|trend)/i.test(prompt) && /(资金费率|funding)/i.test(prompt));

  const isCrossSectional = isCrossSectionalMeanRev || isMultiFactorPerp || /(横截面|截面排序|top.*bottom|做多前.*做空后|分位多空)/i.test(prompt);

  // Default execution settings (strictly causal)
  const lookbackBars = tfInfo.timeframe === '1d' ? 360 : tfInfo.timeframe === '4h' ? 540 : 600;
  assumptions.push({
    field: 'execution.costs',
    value: '手续费 4 bps/边 + 滑点 2 bps + 价差 1 bp',
    reasonZh: '未指定交易成本假设，默认采用 Binance 永续 Taker 4 bps、滑点 2 bps 与半价差 1 bp，并计入真实历史资金费。',
    reasonEn: 'Transaction costs defaulted to Binance perpetual taker 4 bps + 2 bps slippage + 1 bp spread with real funding.',
  });

  if (!tfInfo.explicit) {
    assumptions.push({
      field: 'timeframe',
      value: tfInfo.timeframe,
      reasonZh: `未明确指定 K 线周期，默认采用 ${tfInfo.timeframe}（近 ${lookbackBars} 根已收盘 K 线）。`,
      reasonEn: `Bar timeframe not specified; defaulted to ${tfInfo.timeframe} (${lookbackBars} closed bars).`,
    });
  }

  // Case A: Cross-Sectional Portfolio (Mean Reversion OR Multi-Factor)
  if (isCrossSectional) {
    const symbols = symInfo.explicit && symInfo.symbols.length >= 4 ? symInfo.symbols : DEFAULT_CS_UNIVERSE;
    if (!symInfo.explicit || symInfo.symbols.length < 4) {
      assumptions.push({
        field: 'symbols',
        value: `${symbols.length} 个主流 USDT 永续 (${symbols.slice(0, 4).join('/')}等)`,
        reasonZh: '横截面组合至少需要 4 个合约计算截面均值与分位，已默认载入 8 个高流动性 Binance USDⓈ-M 永续合约。',
        reasonEn: 'Cross-sectional portfolios require >=4 contracts; defaulted to 8 liquid Binance USDT-M perpetuals.',
      });
    }

    const factors: CrossSectionalFactorDef[] = [];
    let mode: 'ZSCORE_MEAN_REVERSION' | 'MULTI_FACTOR_RANK' = 'MULTI_FACTOR_RANK';
    let zscoreEntry = 2.0;
    let name = '多因子永续合约组合策略';
    let category: StrategySpecV1['category'] = 'multi_factor';
    let intentZh = '';
    let intentEn = '';
    let hypothesisZh = '';
    let hypothesisEn = '';

    if (isCrossSectionalMeanRev) {
      mode = 'ZSCORE_MEAN_REVERSION';
      category = 'mean_reversion';
      const zMatch = parseNumberMatch(prompt, /(\d+(?:\.\d+)?)\s*(?:个|倍)?\s*(?:标准差|sigma|σ|z)/i, 2.0, 0.5, 4.0);
      if (/两\s*(?:个|倍)?\s*标准差/.test(prompt)) {
        zscoreEntry = 2.0;
      } else {
        zscoreEntry = zMatch.value;
      }
      const lbMatch = parseNumberMatch(prompt, /(?:过去|近|lookback)[^\d]{0,6}(\d{1,3})\s*(?:根|小时|期|bar|日)/i, 24, 3, 168);
      if (!lbMatch.explicit) {
        assumptions.push({
          field: 'crossSectional.lookbackBars',
          value: `${lbMatch.value} bars`,
          reasonZh: '未指定收益率计算回看窗口，默认采用 24 根 K 线收益率计算横截面偏离度。',
          reasonEn: 'Return lookback window not specified; defaulted to 24 bars for cross-sectional Z-score.',
        });
      }
      factors.push({
        id: 'cs_ret_z',
        kind: 'cs_return_zscore',
        weight: -1.0, // Negative weight: short positive outliers, long negative outliers
        lookbackBars: lbMatch.value,
        sourceQuote: '资产收益率偏离横截面均值超过标准差阈值时均值回归',
      });
      name = `横截面 ${zscoreEntry}σ 收益率均值回归组合`;
      intentZh = `在 ${symbols.length} 个 USDT 永续合约中计算 ${lbMatch.value} 根 K 线收益率的横截面 Z-Score，当偏离超过 ±${zscoreEntry}σ 时反向构建做空超涨/做多超跌的均值回归组合。`;
      intentEn = `Compute ${lbMatch.value}-bar cross-sectional return Z-score across ${symbols.length} USDT perpetuals; enter contrarian long/short legs when deviation exceeds ±${zscoreEntry}σ.`;
      hypothesisZh = '加密永续合约短期相对收益的极端截面偏离往往源于流动性冲击或情绪过冲，随后存在向截面均值收敛的统计倾向（需扣除双边换手成本验证）。';
      hypothesisEn = 'Extreme short-horizon cross-sectional return deviations often overshoot due to liquidity shocks and partially mean-revert net of turnover costs.';
    } else {
      // Multi-factor perpetual strategy (Trend + Momentum + Funding / Volatility)
      const hasTrend = /(趋势|均线|trend|ema)/i.test(prompt);
      const hasMom = /(动量|收益|momentum)/i.test(prompt);
      const hasFunding = /(资金费|funding|carry|套息)/i.test(prompt);
      const hasVol = /(波动率|低波|atr|volatility)/i.test(prompt);

      if (hasTrend || (!hasMom && !hasFunding && !hasVol)) {
        factors.push({
          id: 'cs_trend',
          kind: 'cs_trend_ema_ratio',
          weight: 0.4,
          lookbackBars: 48,
          fastBars: 12,
          slowBars: 48,
          sourceQuote: '趋势因子（EMA 快慢线偏离强度）',
        });
      }
      if (hasMom || (!hasTrend && !hasFunding)) {
        factors.push({
          id: 'cs_mom',
          kind: 'cs_momentum',
          weight: 0.35,
          lookbackBars: 24,
          sourceQuote: '动量因子（24 周期滚动收益横截面排序）',
        });
      }
      if (hasFunding) {
        factors.push({
          id: 'cs_funding',
          kind: 'cs_funding_carry',
          weight: 0.25, // Positive carry factor = prefer lower/negative funding longs, short crowded positive funding
          lookbackBars: 8,
          sourceQuote: '资金费率因子（偏好低/负资金费做多、拥挤高正资金费做空）',
        });
      }
      if (hasVol) {
        factors.push({
          id: 'cs_lowvol',
          kind: 'cs_realized_vol',
          weight: -0.25,
          lookbackBars: 24,
          sourceQuote: '低波动率因子（惩罚极端高波标的）',
        });
      }
      // Normalize weights to sum abs = 1
      const sumW = factors.reduce((s, f) => s + Math.abs(f.weight), 0) || 1;
      for (const f of factors) f.weight = Number((f.weight / sumW).toFixed(2));

      name = hasFunding ? '趋势·动量·资金费多因子永续组合' : '多因子横截面永续合约组合';
      intentZh = `基于 ${symbols.length} 个永续合约，按等权/反波动加权合成 ${factors.map(f => f.id).join(' + ')} 横截面综合得分，每期做多排名前 25% 并做空排名后 25% 合约。`;
      intentEn = `Rank ${symbols.length} perpetuals on composite cross-sectional factors (${factors.map(f => f.id).join(' + ')}), going long top 25% and short bottom 25%.`;
      hypothesisZh = '结合中短期趋势动量与永续合约资金费拥挤度（Carry），在剥离大盘 Beta 暴露的同时捕捉多因子截面分化收益。';
      hypothesisEn = 'Combining trend/momentum persistence with perpetual funding crowding captures market-neutral cross-sectional dispersion.';
    }

    const rebMatch = parseNumberMatch(prompt, /(?:每|调仓|rebalance)[^\d]{0,6}(\d{1,3})\s*(?:根|小时|期|bar|天)/i, 12, 1, 168);
    if (!rebMatch.explicit) {
      assumptions.push({
        field: 'crossSectional.rebalanceEveryBars',
        value: `每 ${rebMatch.value} 根 K 线调仓`,
        reasonZh: '未指定调仓频率，默认每 12 根 K 线按收盘信号在下一根开盘调仓，控制换手成本。',
        reasonEn: 'Rebalance cadence defaulted to every 12 bars at next-bar open.',
      });
    }

    const useInvVol = /(波动率|atr|风险平价|动态.*仓位|volatility)/i.test(prompt);
    const direction = /(仅做多|只做多|long only)/i.test(prompt) ? 'LONG_ONLY' : 'LONG_SHORT';

    return {
      schemaVersion: STRATEGY_SPEC_SCHEMA_VERSION,
      id,
      name,
      category,
      archetype: 'CROSS_SECTIONAL_PORTFOLIO',
      market: 'BINANCE_USDT_PERP',
      symbols,
      timeframe: tfInfo.timeframe,
      direction,
      indicators: [],
      entryLong: null,
      exitLong: null,
      entryShort: null,
      exitShort: null,
      crossSectional: {
        mode,
        factors,
        zscoreEntryThreshold: zscoreEntry,
        zscoreExitThreshold: 0.5,
        topBottomFraction: 0.25,
        longShortMode: direction === 'LONG_ONLY' ? 'LONG_ONLY' : 'LONG_SHORT',
        rebalanceEveryBars: rebMatch.value,
        weighting: useInvVol ? 'INVERSE_VOL' : 'EQUAL',
      },
      sizing: {
        mode: useInvVol ? 'VOLATILITY_TARGET' : 'FIXED_FRACTION',
        fixedFraction: 0.8,
        targetVolAnnPct: 25,
        volLookbackBars: 24,
        riskPerTradePct: 1.5,
        atrPeriod: 14,
        maxPositionFraction: 1.0,
        sourceQuote: useInvVol ? '波动率反比加权与目标波动率控制' : undefined,
      },
      risk: {
        stopLossPct: riskInfo.stopLossPct,
        stopLossAtrMult: riskInfo.stopLossAtrMult,
        takeProfitPct: riskInfo.takeProfitPct,
        takeProfitAtrMult: riskInfo.takeProfitAtrMult,
        trailingStopPct: riskInfo.trailingStopPct,
        maxHoldingBars: riskInfo.maxHoldingBars,
        cooldownBars: 0,
        maxLeverage: riskInfo.maxLeverage,
        maintenanceMarginRate: 0.005,
        maxDrawdownCircuitBreakerPct: riskInfo.maxDrawdownCircuitBreakerPct,
      },
      execution: {
        signalTiming: 'ON_BAR_CLOSE',
        fillTiming: 'NEXT_BAR_OPEN',
        lookbackBars,
        commissionBpsPerSide: 4,
        slippageBps: 2,
        spreadBps: 1,
        includeFunding: true,
        initialEquityUsdt: 10000,
      },
      provenance: {
        originalPrompt: prompt,
        intentSummaryZh: intentZh,
        intentSummaryEn: intentEn,
        hypothesisZh,
        hypothesisEn,
        explicitAssumptions: assumptions,
        clarificationQuestions: clarifications,
        unsupportedRequests,
      },
    };
  }

  // Case B: Single-Asset / Multi-Symbol Independent Rules
  const symbols = symInfo.symbols;
  if (!symInfo.explicit) {
    assumptions.push({
      field: 'symbols',
      value: 'BTCUSDT',
      reasonZh: '未指定具体交易品种，默认以 BTCUSDT 永续合约作为初始研究标的。',
      reasonEn: 'No symbol specified; defaulted to BTCUSDT perpetual.',
    });
  }

  const indicators: IndicatorDef[] = [];
  const longClauses: ConditionNode[] = [];
  const exitLongClauses: ConditionNode[] = [];
  const shortClauses: ConditionNode[] = [];
  const exitShortClauses: ConditionNode[] = [];

  const wantShort = /(做空|空头|双向|多空|short)/i.test(prompt);
  const onlyShort = /(只做空|仅做空|short only)/i.test(prompt);
  const direction: StrategySpecV1['direction'] = onlyShort ? 'SHORT_ONLY' : wantShort ? 'LONG_SHORT' : 'LONG_ONLY';

  const hasMa = /(均线|ema|sma|ma\b|金叉|死叉|moving average)/i.test(prompt);
  const hasVolume = /(成交量|放量|volume|量比|vol)/i.test(prompt) && !/波动率|volatility/i.test(prompt.replace(/成交量|放量|volume|量比/gi, ''));
  const hasRsi = /\brsi\b|相对强弱/i.test(prompt);
  const hasMacd = /\bmacd\b/i.test(prompt);
  const hasBollinger = /(布林|bollinger|\bbb\b)/i.test(prompt);
  const hasDonchian = /(唐奇安|donchian|通道突破|突破.*高点|新高突破)/i.test(prompt);
  const hasAdx = /\badx\b/i.test(prompt);
  const hasAtrVolSizing = /(atr|历史波动率|波动率).*(仓位|调仓|风控|风险|sizing|position|control)/i.test(prompt) || /(动态调整仓位|控制组合风险|波动率目标|atr\s*仓位)/i.test(prompt);
  const hasFundingCond = /(资金费率|funding)/i.test(prompt);
  const htfFilter = extractHigherTimeframeFilter(prompt, tfInfo.timeframe);

  let category: StrategySpecV1['category'] = 'trend';
  let name = '';
  let intentPartsZh: string[] = [];
  let intentPartsEn: string[] = [];

  const isGenericVague =
    !hasMa && !hasVolume && !hasRsi && !hasMacd && !hasBollinger && !hasDonchian && !hasAdx && !hasAtrVolSizing && !hasFundingCond && unsupportedRequests.length === 0;

  if (isGenericVague) {
    clarifications.push(
      {
        id: 'q_signal',
        field: 'entryLong',
        questionZh: '你的描述尚未给出具体的入场信号条件，希望采用哪类量化驱动？',
        questionEn: 'No explicit entry signal was provided. Which quantitative signal family do you prefer?',
        suggestions: ['双均线突破 + 成交量确认', 'RSI 超卖反弹 + 布林带回归', '唐奇安通道突破 + ATR 动态仓位'],
      },
      {
        id: 'q_risk',
        field: 'risk',
        questionZh: '请确认偏好的持仓方向与止损方式：',
        questionEn: 'Confirm preferred direction and stop-loss mechanism:',
        suggestions: ['仅做多 + 2 倍 ATR 止损', '多空双向 + 3% 固定止损', '仅做多 + 均线死叉退出'],
      },
    );
    assumptions.push({
      field: 'entryLong',
      value: 'EMA(12) 上穿 EMA(36)（待确认基准草案）',
      reasonZh: '原始描述较为宽泛，先以经典 EMA(12)/EMA(36) 趋势交叉作为可检查的起始草案，等待你澄清替换。',
      reasonEn: 'Prompt was underspecified; seeded an inspectable EMA(12)/EMA(36) draft pending clarification.',
    });
  }

  // 1. Moving Average Crossover / Trend
  if (hasMa || isGenericVague || (hasAtrVolSizing && !hasRsi && !hasBollinger && !hasDonchian && !hasMacd)) {
    const useSma = /\bsma\b|简单均线/i.test(prompt);
    const maKind = useSma ? 'sma' : 'ema';
    const { fast, slow, explicit } = extractMaPeriods(prompt);
    if (!explicit) {
      assumptions.push({
        field: 'indicators.ma_periods',
        value: `${maKind.toUpperCase()}(${fast}) / ${maKind.toUpperCase()}(${slow})`,
        reasonZh: `未写明具体均线周期，默认采用短期 ${fast} 周期与长期 ${slow} 周期 ${maKind.toUpperCase()}。`,
        reasonEn: `MA periods not specified; defaulted to fast=${fast}, slow=${slow} ${maKind.toUpperCase()}.`,
      });
    }
    indicators.push(
      { id: 'ma_fast', kind: maKind, params: { period: fast }, sourceQuote: `短期均线 (${maKind.toUpperCase()} ${fast})` },
      { id: 'ma_slow', kind: maKind, params: { period: slow }, sourceQuote: `长期均线 (${maKind.toUpperCase()} ${slow})` },
    );
    const isCross = /(突破|上穿|金叉|交叉|cross)/i.test(prompt) || isGenericVague || hasAtrVolSizing;
    longClauses.push({
      kind: 'clause',
      id: 'c_ma_long',
      left: { type: 'indicator', id: 'ma_fast' },
      op: isCross ? 'cross_above' : '>',
      right: { type: 'indicator', id: 'ma_slow' },
      sourceQuote: hasMa ? '短期均线向上突破长期均线' : '默认趋势触发：短期均线上穿长期均线',
      description: `ma_fast ${isCross ? '上穿' : '高于'} ma_slow`,
    });
    exitLongClauses.push({
      kind: 'clause',
      id: 'c_ma_exit_long',
      left: { type: 'indicator', id: 'ma_fast' },
      op: 'cross_below',
      right: { type: 'indicator', id: 'ma_slow' },
      sourceQuote: '趋势反转退出：短期均线下穿长期均线',
      description: 'ma_fast 下穿 ma_slow',
    });
    if (direction !== 'LONG_ONLY') {
      shortClauses.push({
        kind: 'clause',
        id: 'c_ma_short',
        left: { type: 'indicator', id: 'ma_fast' },
        op: 'cross_below',
        right: { type: 'indicator', id: 'ma_slow' },
        sourceQuote: '短期均线向下跌破长期均线做空',
        description: 'ma_fast 下穿 ma_slow',
      });
      exitShortClauses.push({
        kind: 'clause',
        id: 'c_ma_exit_short',
        left: { type: 'indicator', id: 'ma_fast' },
        op: 'cross_above',
        right: { type: 'indicator', id: 'ma_slow' },
        sourceQuote: '空单趋势反转退出',
        description: 'ma_fast 上穿 ma_slow',
      });
    }
    intentPartsZh.push(`${maKind.toUpperCase()}(${fast})/${maKind.toUpperCase()}(${slow}) 均线趋势信号`);
    intentPartsEn.push(`${maKind.toUpperCase()}(${fast})/${maKind.toUpperCase()}(${slow}) trend crossover`);
  }

  // 2. Volume Filter
  if (hasVolume) {
    const volP = parseNumberMatch(prompt, /(?:成交量|volume|量)[^\d，,。；;]{0,12}(\d{1,3})\s*(?:根|周期|日|bar)/i, 20, 2, 200);
    const multM = parseNumberMatch(
      prompt,
      /(?:均量|均值|volume\s*ma|moving\s*average)[^\d，,。；;]{0,8}(\d+(?:\.\d+)?)\s*(?:倍|x)|(?:成交量|volume)[^\d，,。；;]{0,12}(\d+(?:\.\d+)?)\s*(?:倍|x)/i,
      1.0,
      0.5,
      10,
    );
    const multAlt = prompt.match(/(?:均量|均值)[^\d，,。；;]{0,8}(\d+(?:\.\d+)?)\s*(?:倍|x)|(\d+(?:\.\d+)?)\s*(?:倍|x)\s*(?:的)?(?:its\s*)?(?:\d+[- ]?bar\s*)?(?:均量|均值|moving\s*average|volume\s*ma)/i);
    const resolvedMult = multAlt ? Number(multAlt[1] || multAlt[2]) : multM.value;
    const hasExplicitMult = Boolean(multAlt) || multM.explicit;
    if (hasExplicitMult && Number.isFinite(resolvedMult) && resolvedMult !== 1) {
      indicators.push({
        id: 'vol_ratio',
        kind: 'volume_ratio',
        params: { period: volP.value },
        sourceQuote: `成交量达到过去 ${volP.value} 根均值的 ${resolvedMult} 倍`,
      });
      longClauses.push({
        kind: 'clause',
        id: 'c_vol_ratio',
        left: { type: 'indicator', id: 'vol_ratio' },
        op: '>',
        right: { type: 'constant', value: resolvedMult },
        sourceQuote: `成交量高于过去 ${volP.value} 根均值的 ${resolvedMult} 倍`,
        description: `vol_ratio > ${resolvedMult}`,
      });
    } else {
      indicators.push({
        id: 'vol_ma',
        kind: 'volume_ma',
        params: { period: volP.value },
        sourceQuote: `过去 ${volP.value} 根 K 线成交量均值`,
      });
      longClauses.push({
        kind: 'clause',
        id: 'c_vol_confirm',
        left: { type: 'field', field: 'volume' },
        op: '>',
        right: { type: 'indicator', id: 'vol_ma' },
        sourceQuote: `成交量高于过去 ${volP.value} 根 K 线均值`,
        description: `volume > vol_ma(${volP.value})`,
      });
    }
    intentPartsZh.push(`${volP.value} 周期放量确认`);
    intentPartsEn.push(`${volP.value}-bar volume confirmation`);
  }

  // 3. Donchian Breakout
  if (hasDonchian) {
    category = 'breakout';
    const dP = parseNumberMatch(prompt, /(?:唐奇安|donchian|突破|高点)[^\d]{0,8}(\d{1,3})/i, 20, 5, 120);
    indicators.push(
      { id: 'dc_high', kind: 'donchian_high', params: { period: dP.value }, sourceQuote: `${dP.value} 周期唐奇安上轨` },
      { id: 'dc_low', kind: 'donchian_low', params: { period: Math.max(5, Math.round(dP.value / 2)) }, sourceQuote: '唐奇安退出下轨' },
    );
    longClauses.push({
      kind: 'clause',
      id: 'c_dc_long',
      left: { type: 'field', field: 'close' },
      op: '>',
      right: { type: 'indicator', id: 'dc_high' },
      sourceQuote: `收盘价突破过去 ${dP.value} 根最高价`,
      description: 'close > dc_high',
    });
    exitLongClauses.push({
      kind: 'clause',
      id: 'c_dc_exit',
      left: { type: 'field', field: 'close' },
      op: '<',
      right: { type: 'indicator', id: 'dc_low' },
      sourceQuote: '跌破唐奇安下轨平仓',
      description: 'close < dc_low',
    });
    intentPartsZh.push(`${dP.value} 周期通道突破`);
    intentPartsEn.push(`${dP.value}-bar Donchian breakout`);
  }

  // 4. RSI (Mean reversion or momentum filter)
  if (hasRsi) {
    const rsiP = parseNumberMatch(prompt, /rsi[^\d]{0,4}(\d{1,2})/i, 14, 2, 60);
    const oversold = parseNumberMatch(prompt, /(?:rsi|超卖)[^\d]{0,8}(?:<|低于|小于)\s*(\d{1,2})/i, 30, 5, 49);
    const overbought = parseNumberMatch(prompt, /(?:rsi|超买)[^\d]{0,8}(?:>|高于|大于)\s*(\d{1,2})/i, 70, 51, 95);
    indicators.push({ id: 'rsi_main', kind: 'rsi', params: { period: rsiP.value }, sourceQuote: `RSI(${rsiP.value})` });

    const isMeanRevRsi = !hasMa && !hasDonchian && /(超卖|反弹|回归|低于|小于|mean|oversold)/i.test(prompt);
    if (isMeanRevRsi) {
      category = 'mean_reversion';
      longClauses.push({
        kind: 'clause',
        id: 'c_rsi_oversold',
        left: { type: 'indicator', id: 'rsi_main' },
        op: '<',
        right: { type: 'constant', value: oversold.value },
        sourceQuote: `RSI(${rsiP.value}) < ${oversold.value} 超卖入场`,
        description: `rsi_main < ${oversold.value}`,
      });
      exitLongClauses.push({
        kind: 'clause',
        id: 'c_rsi_exit',
        left: { type: 'indicator', id: 'rsi_main' },
        op: '>',
        right: { type: 'constant', value: Math.min(65, overbought.value) },
        sourceQuote: `RSI 修复至 ${Math.min(65, overbought.value)} 以上平仓`,
        description: `rsi_main > ${Math.min(65, overbought.value)}`,
      });
    } else {
      longClauses.push({
        kind: 'clause',
        id: 'c_rsi_filter',
        left: { type: 'indicator', id: 'rsi_main' },
        op: '<',
        right: { type: 'constant', value: overbought.value },
        sourceQuote: `RSI(${rsiP.value}) < ${overbought.value} 避免超买追高`,
        description: `rsi_main < ${overbought.value}`,
      });
    }
    intentPartsZh.push(`RSI(${rsiP.value}) 动量/超买超卖条件`);
    intentPartsEn.push(`RSI(${rsiP.value}) condition`);
  }

  // 5. Bollinger Bands
  if (hasBollinger) {
    category = hasMa ? category : 'mean_reversion';
    const bbP = parseNumberMatch(prompt, /(?:布林|bollinger|bb)[^\d]{0,6}(\d{1,3})/i, 20, 5, 120);
    indicators.push(
      { id: 'bb_lower', kind: 'bb_lower', params: { period: bbP.value, stdMult: 2 }, sourceQuote: `布林带下轨 (${bbP.value}, 2σ)` },
      { id: 'bb_mid', kind: 'bb_mid', params: { period: bbP.value }, sourceQuote: `布林带中轨 (${bbP.value})` },
    );
    longClauses.push({
      kind: 'clause',
      id: 'c_bb_lower',
      left: { type: 'field', field: 'close' },
      op: '<',
      right: { type: 'indicator', id: 'bb_lower' },
      sourceQuote: '收盘价跌破布林带下轨',
      description: 'close < bb_lower',
    });
    exitLongClauses.push({
      kind: 'clause',
      id: 'c_bb_mid_exit',
      left: { type: 'field', field: 'close' },
      op: '>',
      right: { type: 'indicator', id: 'bb_mid' },
      sourceQuote: '回归布林带中轨止盈退出',
      description: 'close > bb_mid',
    });
    intentPartsZh.push(`布林带(${bbP.value}, 2σ) 均值回归`);
    intentPartsEn.push(`Bollinger(${bbP.value}, 2σ) reversion`);
  }

  // 6. MACD
  if (hasMacd) {
    indicators.push(
      { id: 'macd_line', kind: 'macd_line', params: { fast: 12, slow: 26, signal: 9 }, sourceQuote: 'MACD DIF 线' },
      { id: 'macd_sig', kind: 'macd_signal', params: { fast: 12, slow: 26, signal: 9 }, sourceQuote: 'MACD DEA 信号线' },
    );
    longClauses.push({
      kind: 'clause',
      id: 'c_macd_long',
      left: { type: 'indicator', id: 'macd_line' },
      op: 'cross_above',
      right: { type: 'indicator', id: 'macd_sig' },
      sourceQuote: 'MACD 金叉（DIF 上穿 DEA）',
      description: 'macd_line cross_above macd_sig',
    });
    exitLongClauses.push({
      kind: 'clause',
      id: 'c_macd_exit',
      left: { type: 'indicator', id: 'macd_line' },
      op: 'cross_below',
      right: { type: 'indicator', id: 'macd_sig' },
      sourceQuote: 'MACD 死叉平仓',
      description: 'macd_line cross_below macd_sig',
    });
    intentPartsZh.push('MACD(12,26,9) 动量交叉');
    intentPartsEn.push('MACD(12,26,9) crossover');
  }

  // 7. ADX Trend Strength Filter
  if (hasAdx) {
    indicators.push({ id: 'adx_14', kind: 'adx', params: { period: 14 }, sourceQuote: 'ADX(14) 趋势强度过滤' });
    longClauses.push({
      kind: 'clause',
      id: 'c_adx',
      left: { type: 'indicator', id: 'adx_14' },
      op: '>',
      right: { type: 'constant', value: 22 },
      sourceQuote: 'ADX > 22 确认趋势状态',
      description: 'adx_14 > 22',
    });
    intentPartsZh.push('ADX(14)>22 趋势过滤');
    intentPartsEn.push('ADX(14)>22 trend filter');
  }

  // 8. Multi-timeframe higher-TF trend filter
  if (htfFilter) {
    indicators.push({
      id: `ema_htf_${htfFilter}`,
      kind: 'ema',
      params: { period: 50 },
      timeframe: htfFilter,
      sourceQuote: `${htfFilter} 大周期 EMA(50) 趋势过滤`,
    });
    longClauses.push({
      kind: 'clause',
      id: 'c_htf_trend',
      left: { type: 'field', field: 'close' },
      op: '>',
      right: { type: 'indicator', id: `ema_htf_${htfFilter}` },
      sourceQuote: `收盘价位于 ${htfFilter} EMA(50) 上方（多周期顺势）`,
      description: `close > ema_htf_${htfFilter}`,
    });
    intentPartsZh.push(`${htfFilter} 大周期 EMA(50) 顺势过滤`);
    intentPartsEn.push(`${htfFilter} EMA(50) multi-timeframe filter`);
  }

  // 9. Funding rate filter on single-asset strategy
  if (hasFundingCond) {
    indicators.push({ id: 'funding_settled', kind: 'funding_rate', params: {}, sourceQuote: '已结算资金费率过滤' });
    longClauses.push({
      kind: 'clause',
      id: 'c_funding_cap',
      left: { type: 'indicator', id: 'funding_settled' },
      op: '<',
      right: { type: 'constant', value: 0.05 }, // < 0.05% per 8h avoids extreme crowded longs
      sourceQuote: '资金费率低于 0.05%（避免极端多头拥挤）',
      description: 'funding_settled < 0.05%',
    });
    intentPartsZh.push('资金费拥挤度过滤');
    intentPartsEn.push('Funding crowding filter');
  }

  // 10. Volatility & ATR Dynamic Sizing
  let sizingMode: StrategySpecV1['sizing']['mode'] = 'FIXED_FRACTION';
  let stopLossAtrMult = riskInfo.stopLossAtrMult;
  let takeProfitAtrMult = riskInfo.takeProfitAtrMult;
  if (hasAtrVolSizing) {
    category = 'volatility';
    sizingMode = /atr/i.test(prompt) && !/目标波动|target vol/i.test(prompt) ? 'ATR_RISK_BUDGET' : 'VOLATILITY_TARGET';
    if (stopLossAtrMult === null && riskInfo.stopLossPct === null) {
      stopLossAtrMult = 2.0;
      assumptions.push({
        field: 'risk.stopLossAtrMult',
        value: '2.0 × ATR(14)',
        reasonZh: '基于 ATR 动态风控意图，默认配置 2 倍 ATR(14) 动态止损以配合波动率仓位缩放。',
        reasonEn: 'Defaulted to 2.0x ATR(14) dynamic stop-loss aligned with ATR/volatility sizing.',
      });
    }
    if (!indicators.some(i => i.kind === 'atr_pct' || i.kind === 'rv_ann')) {
      indicators.push(
        { id: 'atr_14', kind: 'atr', params: { period: 14 }, sourceQuote: 'ATR(14) 真实波幅风险度量' },
        { id: 'rv_24', kind: 'rv_ann', params: { period: 24 }, sourceQuote: '24 周期年化历史波动率' },
      );
    }
    intentPartsZh.push(sizingMode === 'ATR_RISK_BUDGET' ? 'ATR 风险预算动态仓位' : '历史波动率目标动态仓位');
    intentPartsEn.push(sizingMode === 'ATR_RISK_BUDGET' ? 'ATR risk-budget dynamic sizing' : 'Volatility-target dynamic sizing');
  } else if (riskInfo.stopLossPct === null && stopLossAtrMult === null && exitLongClauses.length === 0) {
    stopLossAtrMult = 2.5;
    assumptions.push({
      field: 'risk.stopLossAtrMult',
      value: '2.5 × ATR(14)',
      reasonZh: '未指定止损规则，默认附带 2.5 倍 ATR(14) 保护止损防止极端回撤。',
      reasonEn: 'Added default 2.5x ATR(14) protective stop-loss.',
    });
  }

  const wrapGroup = (groupId: string, clauses: ConditionNode[]): ConditionNode | null => {
    if (clauses.length === 0) return null;
    if (clauses.length === 1) return clauses[0];
    return { kind: 'group', id: groupId, op: 'AND', children: clauses };
  };

  if (!name) {
    const symLabel = symbols.length === 1 ? symbols[0].replace('USDT', '') : `${symbols.length}币`;
    if (hasAtrVolSizing) name = `${symLabel} ATR/波动率动态仓位趋势策略`;
    else if (hasMa && hasVolume) name = `${symLabel} 均线突破放量确认策略`;
    else if (hasBollinger) name = `${symLabel} 布林带均值回归策略`;
    else if (hasRsi && category === 'mean_reversion') name = `${symLabel} RSI 超卖均值回归策略`;
    else if (hasDonchian) name = `${symLabel} 唐奇安通道突破策略`;
    else name = `${symLabel} 量化规则研究策略`;
  }

  const intentSummaryZh = `${symbols.join('/')} (${tfInfo.timeframe}) · ${direction === 'LONG_ONLY' ? '仅做多' : direction === 'SHORT_ONLY' ? '仅做空' : '多空双向'} · ${intentPartsZh.join(' + ') || '基础趋势研究规则'}。`;
  const intentSummaryEn = `${symbols.join('/')} (${tfInfo.timeframe}) · ${direction} · ${intentPartsEn.join(' + ') || 'Baseline trend rules'}.`;
  const hypothesisZh =
    category === 'mean_reversion'
      ? '短期价格或动量指标进入统计极端区后，微观流动性修复与获利回吐往往带来阶段性向均值回归的收益空间。'
      : category === 'volatility'
        ? '在波动率上升阶段按 ATR/历史波动率自动缩减名义杠杆、在低波阶段保持稳定风险敞口，可改善组合回撤与风险调整收益。'
        : '当价格动能叠加量能或大周期顺势确认时，趋势延续的概率与盈亏比高于随机入场，同时依赖严格止损与成本控制。';
  const hypothesisEn =
    category === 'mean_reversion'
      ? 'Short-term extremes in price or momentum tend to partially revert toward equilibrium once liquidity pressure eases.'
      : category === 'volatility'
        ? 'Scaling exposure inversely to ATR / realized volatility stabilizes risk budget across quiet and turbulent regimes.'
        : 'Trend continuation confirmed by volume or higher-timeframe alignment aims for positive right-tail payoff net of trading costs.';

  return {
    schemaVersion: STRATEGY_SPEC_SCHEMA_VERSION,
    id,
    name,
    category,
    archetype: 'SINGLE_ASSET_RULES',
    market: 'BINANCE_USDT_PERP',
    symbols,
    timeframe: tfInfo.timeframe,
    direction,
    indicators,
    entryLong: direction === 'SHORT_ONLY' ? null : wrapGroup('g_entry_long', longClauses),
    exitLong: direction === 'SHORT_ONLY' ? null : wrapGroup('g_exit_long', exitLongClauses),
    entryShort: direction === 'LONG_ONLY' ? null : wrapGroup('g_entry_short', shortClauses),
    exitShort: direction === 'LONG_ONLY' ? null : wrapGroup('g_exit_short', exitShortClauses),
    crossSectional: null,
    sizing: {
      mode: sizingMode,
      fixedFraction: 0.9,
      targetVolAnnPct: 25,
      volLookbackBars: 24,
      riskPerTradePct: 1.5,
      atrPeriod: 14,
      maxPositionFraction: 1.0,
      sourceQuote: hasAtrVolSizing ? '利用 ATR 与历史波动率动态调整仓位' : undefined,
    },
    risk: {
      stopLossPct: riskInfo.stopLossPct,
      stopLossAtrMult,
      takeProfitPct: riskInfo.takeProfitPct,
      takeProfitAtrMult,
      trailingStopPct: riskInfo.trailingStopPct,
      maxHoldingBars: riskInfo.maxHoldingBars,
      cooldownBars: 2,
      maxLeverage: riskInfo.maxLeverage,
      maintenanceMarginRate: 0.005,
      maxDrawdownCircuitBreakerPct: riskInfo.maxDrawdownCircuitBreakerPct,
    },
    execution: {
      signalTiming: 'ON_BAR_CLOSE',
      fillTiming: 'NEXT_BAR_OPEN',
      lookbackBars,
      commissionBpsPerSide: 4,
      slippageBps: 2,
      spreadBps: 1,
      includeFunding: true,
      initialEquityUsdt: 10000,
    },
    provenance: {
      originalPrompt: prompt,
      intentSummaryZh,
      intentSummaryEn,
      hypothesisZh,
      hypothesisEn,
      explicitAssumptions: assumptions,
      clarificationQuestions: clarifications,
      unsupportedRequests,
    },
  };
}

// ---- Gemini Interactions API Structured Parser (when GEMINI_API_KEY is configured) ----

async function parseWithGemini(prompt: string, baselineSpec: StrategySpecV1): Promise<{ spec: StrategySpecV1 } | { error: string }> {
  const ai = getGeminiClient();
  if (!ai) return { error: 'GEMINI_API_KEY_NOT_CONFIGURED' };

  const systemInstruction = `You are SigForge's Quantitative Strategy Specification Compiler.
Convert the user's natural language trading research idea into a strict JSON object matching schemaVersion "${STRATEGY_SPEC_SCHEMA_VERSION}".
RULES:
1. NEVER emit arbitrary code. ONLY use whitelisted indicator kinds: ${Object.keys(INDICATOR_CATALOG).join(', ')}.
2. ONLY use whitelisted cross-sectional factors: cs_return_zscore, cs_momentum, cs_trend_ema_ratio, cs_realized_vol, cs_funding_carry.
3. ONLY use whitelisted symbols: ${SUPPORTED_SYMBOLS.join(', ')}.
4. ONLY use whitelisted timeframes: ${SUPPORTED_TIMEFRAMES.join(', ')}.
5. ALWAYS set execution.signalTiming = "ON_BAR_CLOSE" and execution.fillTiming = "NEXT_BAR_OPEN".
6. Any default parameter NOT explicitly stated by the user MUST be recorded in provenance.explicitAssumptions.
7. Any unsupported capability (social sentiment, on-chain whale flows, options, L3/tick HFT, live trading) MUST be recorded in provenance.unsupportedRequests with blocking=true if central to the prompt.
8. Every rule clause MUST include sourceQuote tracing back to the user's prompt.
Return ONLY valid JSON matching the exact structure of the provided baseline draft.`;

  try {
    const interaction = await ai.interactions.create({
      model: GEMINI_MODEL,
      system_instruction: systemInstruction,
      input: `User prompt:\n${prompt}\n\nReference schema & deterministic draft (refine parameters, intent, hypothesis, assumptions, and rules strictly grounded in the user prompt):\n${JSON.stringify(baselineSpec)}`,
      generation_config: { thinking_level: 'low' },
      response_format: { type: 'text', mime_type: 'application/json' },
      store: false,
    });
    const raw = interaction.outputs?.flatMap(output => output.type === 'text' ? [output.text ?? ''] : []).join('').trim();
    if (!raw) return { error: 'GEMINI_EMPTY_RESPONSE' };
    const parsed = JSON.parse(raw) as Partial<StrategySpecV1>;
    // Merge defensively over baseline to guarantee schema integrity
    const merged: StrategySpecV1 = {
      ...baselineSpec,
      ...parsed,
      schemaVersion: STRATEGY_SPEC_SCHEMA_VERSION,
      market: 'BINANCE_USDT_PERP',
      execution: {
        ...baselineSpec.execution,
        ...(parsed.execution ?? {}),
        signalTiming: 'ON_BAR_CLOSE',
        fillTiming: 'NEXT_BAR_OPEN',
      },
      sizing: { ...baselineSpec.sizing, ...(parsed.sizing ?? {}) },
      risk: { ...baselineSpec.risk, ...(parsed.risk ?? {}) },
      provenance: {
        ...baselineSpec.provenance,
        ...(parsed.provenance ?? {}),
        originalPrompt: prompt,
      },
    };
    return { spec: merged };
  } catch (err) {
    return { error: err instanceof Error ? err.message : String(err) };
  }
}

export async function parseNaturalLanguageStrategy(prompt: string, allowExternal = true): Promise<ParseStrategyResponse> {
  const baseline = parseStrategyDeterministic(prompt);
  const llmConfigured = allowExternal && isGeminiConfigured();

  if (llmConfigured) {
    const gem = await parseWithGemini(prompt, baseline);
    if ('spec' in gem) {
      const validation = validateStrategySpec(gem.spec);
      return {
        parserMode: 'gemini_interactions',
        llmConfigured: true,
        llmModel: GEMINI_MODEL,
        llmError: null,
        spec: gem.spec,
        validation,
        needsClarification: (gem.spec.provenance.clarificationQuestions?.length ?? 0) > 0,
      };
    }
    const validation = validateStrategySpec(baseline);
    return {
      parserMode: 'deterministic_local_parser',
      llmConfigured: true,
      llmModel: null,
      llmError: gem.error,
      spec: baseline,
      validation,
      needsClarification: baseline.provenance.clarificationQuestions.length > 0,
    };
  }

  const validation = validateStrategySpec(baseline);
  return {
    parserMode: 'deterministic_local_parser',
    llmConfigured: false,
    llmModel: null,
    llmError: 'GEMINI_API_KEY 未配置，当前以确定性本地量化规则解析器运行（结果透明可审计，非大模型伪装输出）。',
    spec: baseline,
    validation,
    needsClarification: baseline.provenance.clarificationQuestions.length > 0,
  };
}

// ---- Targeted Surgical Rule Modification (Without Regenerating Entire Spec) ----

function cloneSpec(spec: StrategySpecV1): StrategySpecV1 {
  return JSON.parse(JSON.stringify(spec)) as StrategySpecV1;
}

export function modifyStrategyDeterministic(current: StrategySpecV1, instruction: string): { spec: StrategySpecV1; summaryZh: string } {
  const next = cloneSpec(current);
  const changes: string[] = [];
  const text = instruction.trim();

  // 1. Symbols update
  const symInfo = extractSymbols(text);
  if (symInfo.explicit) {
    next.symbols = symInfo.symbols;
    changes.push(`标的更新为 ${symInfo.symbols.join(', ')}`);
  }

  // 2. Timeframe update (only if not asking for higher-TF filter)
  const htfFilter = extractHigherTimeframeFilter(text, next.timeframe);
  const tfInfo = extractTimeframe(text);
  if (tfInfo.explicit && !htfFilter) {
    next.timeframe = tfInfo.timeframe;
    changes.push(`执行周期调整为 ${tfInfo.timeframe}`);
  }

  // 3. Add higher-timeframe trend filter
  if (htfFilter && next.archetype === 'SINGLE_ASSET_RULES') {
    const indId = `ema_htf_${htfFilter}`;
    if (!next.indicators.some(i => i.id === indId)) {
      next.indicators.push({
        id: indId,
        kind: 'ema',
        params: { period: 50 },
        timeframe: htfFilter,
        sourceQuote: text,
      });
    }
    const clause: ConditionClause = {
      kind: 'clause',
      id: `c_htf_${Date.now().toString(36).slice(-4)}`,
      left: { type: 'field', field: 'close' },
      op: '>',
      right: { type: 'indicator', id: indId },
      sourceQuote: text,
      description: `close > ${indId}`,
    };
    if (!next.entryLong) {
      next.entryLong = clause;
    } else if (next.entryLong.kind === 'group' && next.entryLong.op === 'AND') {
      next.entryLong.children.push(clause);
    } else {
      next.entryLong = { kind: 'group', id: 'g_entry_long', op: 'AND', children: [next.entryLong, clause] };
    }
    changes.push(`新增 ${htfFilter} EMA(50) 大周期趋势过滤`);
  }

  // 4. MA period changes
  const maP = extractMaPeriods(text);
  if (maP.explicit && next.archetype === 'SINGLE_ASSET_RULES') {
    const fastInd = next.indicators.find(i => i.id === 'ma_fast' || i.kind === 'ema' || i.kind === 'sma');
    const slowInd = next.indicators.find(i => i !== fastInd && (i.id === 'ma_slow' || i.kind === 'ema' || i.kind === 'sma'));
    if (fastInd && slowInd) {
      fastInd.params.period = maP.fast;
      slowInd.params.period = maP.slow;
      changes.push(`均线周期调整为 ${maP.fast} / ${maP.slow}`);
    }
  }

  // 5. Stop-loss / Take-profit / Trailing / Holding / Leverage
  const atrStopM = text.match(/(\d+(?:\.\d+)?)\s*(?:倍|x|×)\s*atr.*?(?:止损|stop)/i) || text.match(/(?:止损|stop)[^\d]{0,8}(\d+(?:\.\d+)?)\s*(?:倍|x|×)\s*atr/i);
  if (atrStopM) {
    next.risk.stopLossAtrMult = Math.min(10, Math.max(0.5, Number(atrStopM[1])));
    next.risk.stopLossPct = null;
    changes.push(`止损调整为 ${next.risk.stopLossAtrMult}x ATR`);
  } else {
    const pctStopM = text.match(/(?:止损|stop\s*loss)[^\d]{0,8}(\d+(?:\.\d+)?)\s*%/i);
    if (pctStopM) {
      next.risk.stopLossPct = Math.min(40, Math.max(0.5, Number(pctStopM[1])));
      next.risk.stopLossAtrMult = null;
      changes.push(`固定止损调整为 ${next.risk.stopLossPct}%`);
    }
  }

  const atrTpM = text.match(/(\d+(?:\.\d+)?)\s*(?:倍|x|×)\s*atr.*?(?:止盈|take\s*profit)/i) || text.match(/(?:止盈|take\s*profit)[^\d]{0,8}(\d+(?:\.\d+)?)\s*(?:倍|x|×)\s*atr/i);
  if (atrTpM) {
    next.risk.takeProfitAtrMult = Math.min(20, Math.max(0.5, Number(atrTpM[1])));
    next.risk.takeProfitPct = null;
    changes.push(`止盈调整为 ${next.risk.takeProfitAtrMult}x ATR`);
  } else {
    const pctTpM = text.match(/(?:止盈|take\s*profit)[^\d]{0,8}(\d+(?:\.\d+)?)\s*%/i);
    if (pctTpM) {
      next.risk.takeProfitPct = Math.min(150, Math.max(1, Number(pctTpM[1])));
      next.risk.takeProfitAtrMult = null;
      changes.push(`固定止盈调整为 ${next.risk.takeProfitPct}%`);
    }
  }

  const trailM = text.match(/(?:移动止损|追踪止损|trailing)[^\d]{0,8}(\d+(?:\.\d+)?)\s*%/i);
  if (trailM) {
    next.risk.trailingStopPct = Math.min(30, Math.max(0.5, Number(trailM[1])));
    changes.push(`移动止损设为 ${next.risk.trailingStopPct}%`);
  }

  const holdM = text.match(/(?:最多持仓|最大持仓|持有不超过|hold)[^\d]{0,8}(\d{1,3})\s*(?:根|周期|bar|小时)/i);
  if (holdM) {
    next.risk.maxHoldingBars = Math.min(300, Math.max(2, Number(holdM[1])));
    changes.push(`最大持仓周期设为 ${next.risk.maxHoldingBars} 根 K 线`);
  }

  const levM = text.match(/(\d+(?:\.\d+)?)\s*(?:倍|x)\s*(?:杠杆|leverage)/i) || text.match(/(?:杠杆|leverage)[^\d]{0,6}(\d+(?:\.\d+)?)/i);
  if (levM) {
    next.risk.maxLeverage = Math.min(10, Math.max(1, Number(levM[1])));
    changes.push(`最大杠杆调整为 ${next.risk.maxLeverage}x`);
  }

  // 6. Sizing switch
  if (/(波动率目标|vol(?:atility)?\s*target)/i.test(text)) {
    next.sizing.mode = 'VOLATILITY_TARGET';
    const tvM = text.match(/(\d{1,2})\s*%/);
    if (tvM) next.sizing.targetVolAnnPct = Math.min(80, Math.max(5, Number(tvM[1])));
    changes.push(`仓位管理切换为目标波动率模式 (${next.sizing.targetVolAnnPct}% 年化)`);
  } else if (/(atr.*仓位|atr\s*风险|风险预算)/i.test(text)) {
    next.sizing.mode = 'ATR_RISK_BUDGET';
    changes.push('仓位管理切换为 ATR 风险预算动态仓位');
  }

  // 7. Rebalance / Z-score threshold for cross-sectional
  if (next.crossSectional) {
    const zM = text.match(/(\d+(?:\.\d+)?)\s*(?:个|倍)?\s*(?:标准差|sigma|σ|z)/i);
    if (zM) {
      next.crossSectional.zscoreEntryThreshold = Math.min(4, Math.max(0.5, Number(zM[1])));
      changes.push(`横截面 Z-Score 触发阈值调整为 ${next.crossSectional.zscoreEntryThreshold}σ`);
    }
    const rebM = text.match(/(?:每|调仓|rebalance)[^\d]{0,6}(\d{1,3})\s*(?:根|小时|期|bar)/i);
    if (rebM) {
      next.crossSectional.rebalanceEveryBars = Math.min(168, Math.max(1, Number(rebM[1])));
      changes.push(`调仓周期调整为每 ${next.crossSectional.rebalanceEveryBars} 根 K 线`);
    }
  }

  // 8. Cooldown or Volume filter addition
  const coolM = text.match(/(?:冷却|cooldown)[^\d]{0,6}(\d{1,2})/i);
  if (coolM) {
    next.risk.cooldownBars = Math.min(48, Math.max(0, Number(coolM[1])));
    changes.push(`交易冷却期调整为 ${next.risk.cooldownBars} 根 K 线`);
  }
  if (/(增加|加上|添加).*(成交量|放量|volume)/i.test(text) && next.archetype === 'SINGLE_ASSET_RULES') {
    if (!next.indicators.some(i => i.kind === 'volume_ma')) {
      next.indicators.push({ id: 'vol_ma', kind: 'volume_ma', params: { period: 20 }, sourceQuote: text });
    }
    const volClause: ConditionClause = {
      kind: 'clause',
      id: `c_vol_${Date.now().toString(36).slice(-4)}`,
      left: { type: 'field', field: 'volume' },
      op: '>',
      right: { type: 'indicator', id: 'vol_ma' },
      sourceQuote: text,
      description: 'volume > vol_ma(20)',
    };
    if (next.entryLong) {
      next.entryLong =
        next.entryLong.kind === 'group' && next.entryLong.op === 'AND'
          ? { ...next.entryLong, children: [...next.entryLong.children, volClause] }
          : { kind: 'group', id: 'g_entry_long', op: 'AND', children: [next.entryLong, volClause] };
    }
    changes.push('增加 20 周期放量过滤条件');
  }

  // 9. Remove blocking unsupported requests if user asks to drop them
  if (/(移除|去掉|删除|忽略).*(不支持|舆情|链上|期权|高频)/i.test(text)) {
    next.provenance.unsupportedRequests = [];
    changes.push('已移除不支持的数据源需求');
  }

  // Clear clarification questions once user refines
  next.provenance.clarificationQuestions = [];

  if (changes.length === 0) {
    // Check if instruction introduces new unsupported demands
    const newUnsup = extractUnsupportedRequests(text);
    if (newUnsup.length > 0) {
      next.provenance.unsupportedRequests = [...next.provenance.unsupportedRequests, ...newUnsup];
      return { spec: next, summaryZh: `识别到不支持的修改请求：${newUnsup.map(u => u.clause).join('、')}` };
    }
    return {
      spec: next,
      summaryZh: '未识别到可自动映射的明确参数改动；你可以直接在下方结构化规则编辑器中手动修改任意字段。',
    };
  }

  return { spec: next, summaryZh: `定向修改完成：${changes.join('；')}。` };
}

export async function modifyNaturalLanguageStrategy(
  current: StrategySpecV1,
  instruction: string,
  allowExternal = true,
): Promise<ModifyStrategyResponse> {
  const det = modifyStrategyDeterministic(current, instruction);
  const llmConfigured = allowExternal && isGeminiConfigured();

  if (llmConfigured) {
    const ai = getGeminiClient();
    if (ai) {
      try {
        const interaction = await ai.interactions.create({
          model: GEMINI_MODEL,
          system_instruction: `You are modifying an existing SigForge StrategySpecV1 JSON. Apply ONLY the user's requested modification while preserving all unrelated rules, IDs, indicators, and execution safety fields (signalTiming=ON_BAR_CLOSE, fillTiming=NEXT_BAR_OPEN). Return ONLY valid JSON.`,
          input: `Current spec:\n${JSON.stringify(current)}\n\nTargeted modification instruction:\n${instruction}`,
          generation_config: { thinking_level: 'low' },
          response_format: { type: 'text', mime_type: 'application/json' },
          store: false,
        });
        const raw = interaction.outputs?.flatMap(output => output.type === 'text' ? [output.text ?? ''] : []).join('').trim();
        if (raw) {
          const parsed = JSON.parse(raw) as Partial<StrategySpecV1>;
          const merged: StrategySpecV1 = {
            ...current,
            ...parsed,
            schemaVersion: STRATEGY_SPEC_SCHEMA_VERSION,
            market: 'BINANCE_USDT_PERP',
            execution: {
              ...current.execution,
              ...(parsed.execution ?? {}),
              signalTiming: 'ON_BAR_CLOSE',
              fillTiming: 'NEXT_BAR_OPEN',
            },
          };
          const diffs = computeSpecDiff(current, merged);
          const validation = validateStrategySpec(merged);
          return {
            parserMode: 'gemini_interactions',
            llmConfigured: true,
            llmModel: GEMINI_MODEL,
            llmError: null,
            spec: merged,
            diffs,
            changeSummaryZh: diffs.length > 0 ? `定向修改 ${diffs.length} 处规则字段` : det.summaryZh,
            validation,
          };
        }
      } catch (err) {
        const diffs = computeSpecDiff(current, det.spec);
        return {
          parserMode: 'deterministic_local_parser',
          llmConfigured: true,
          llmModel: null,
          llmError: err instanceof Error ? err.message : String(err),
          spec: det.spec,
          diffs,
          changeSummaryZh: det.summaryZh,
          validation: validateStrategySpec(det.spec),
        };
      }
    }
  }

  const diffs = computeSpecDiff(current, det.spec);
  return {
    parserMode: 'deterministic_local_parser',
    llmConfigured: false,
    llmModel: null,
    llmError: 'GEMINI_API_KEY 未配置，当前以确定性本地规则引擎执行定向修改。',
    spec: det.spec,
    diffs,
    changeSummaryZh: det.summaryZh,
    validation: validateStrategySpec(det.spec),
  };
}

// ---- Evidence-Grounded Post-Backtest Quantitative Diagnostician ----

export async function diagnoseBacktestWithEvidence(
  spec: StrategySpecV1,
  metrics: BacktestDiagnosisInput,
): Promise<BacktestDiagnosisResponse> {
  const findings: string[] = [];
  const overfittingRisks: string[] = [];
  const suggestions: DiagnosisSuggestion[] = [];

  // 1. Return vs Benchmark
  if (metrics.excessReturnPct < -2) {
    findings.push(
      `策略净收益 ${metrics.totalReturnPct.toFixed(2)}% 跑输基准 (${metrics.benchmarkReturnPct.toFixed(2)}%)，超额收益为 ${metrics.excessReturnPct.toFixed(2)}%，说明当前入场择时或换手摩擦削弱了原生 Beta 收益。`,
    );
  } else if (metrics.excessReturnPct > 2) {
    findings.push(
      `策略净收益 ${metrics.totalReturnPct.toFixed(2)}% 高于基准 (${metrics.benchmarkReturnPct.toFixed(2)}%)，录得 +${metrics.excessReturnPct.toFixed(2)}% 超额收益（年化 Sharpe=${metrics.sharpe.toFixed(2)}，Sortino=${metrics.sortino.toFixed(2)}）。`,
    );
  } else {
    findings.push(
      `策略净收益 (${metrics.totalReturnPct.toFixed(2)}%) 与基准 (${metrics.benchmarkReturnPct.toFixed(2)}%) 基本持平，超额收益 ${metrics.excessReturnPct.toFixed(2)}%，优势尚不显著。`,
    );
  }

  // 2. Cost drag & 2x cost stress decay
  const totalFriction = metrics.totalFeeUsdt + metrics.totalSlippageUsdt;
  if (metrics.cost2xReturnPct !== null) {
    const decay = metrics.totalReturnPct - metrics.cost2xReturnPct;
    if (metrics.totalReturnPct > 0 && metrics.cost2xReturnPct <= 0) {
      findings.push(
        `成本敏感度极高：1x 成本净收益 ${metrics.totalReturnPct.toFixed(2)}%，在 2x 成本压力测试下转负至 ${metrics.cost2xReturnPct.toFixed(2)}%（衰减 ${decay.toFixed(2)} 个百分点，总显性摩擦 $${totalFriction.toFixed(2)}）。`,
      );
      overfittingRisks.push('交易频率相对单笔期望收益偏高，实盘滑点略超假设即可能抹平全部收益。');
      suggestions.push({
        id: 'sug_reduce_turnover',
        titleZh: '降低换手频率与增加信号过滤',
        hypothesisZh: spec.archetype === 'CROSS_SECTIONAL_PORTFOLIO' ? '拉长调仓周期以减少双边换手手续费。' : '增加 4h 大周期趋势过滤与 4 根冷却期，剔除震荡假突破。',
        evidenceZh: `当前换手率 ${metrics.turnoverRatio.toFixed(2)}x，2x 成本下收益衰减 ${decay.toFixed(2)}%。`,
        instruction: spec.archetype === 'CROSS_SECTIONAL_PORTFOLIO' ? '把调仓周期改为每 24 根 K 线' : '增加 4h EMA50 大周期趋势过滤，冷却期改为 4 根',
      });
    } else {
      findings.push(
        `成本耐受度：2x 成本压力测试收益 ${metrics.cost2xReturnPct.toFixed(2)}%（较 1x 衰减 ${decay.toFixed(2)}%，总手续费+滑点 $${totalFriction.toFixed(2)}，净资金费 ${metrics.netFundingUsdt >= 0 ? '+' : ''}$${metrics.netFundingUsdt.toFixed(2)}）。`,
      );
    }
  }

  // 3. Drawdown & tail risk
  if (metrics.maxDrawdownPct > 15 || metrics.liquidationCount > 0) {
    findings.push(
      `下行风险偏高：最大回撤达到 ${metrics.maxDrawdownPct.toFixed(2)}%${metrics.liquidationCount > 0 ? `，且触发 ${metrics.liquidationCount} 次强平` : ''}，Calmar=${metrics.calmar.toFixed(2)}。`,
    );
    suggestions.push({
      id: 'sug_vol_risk',
      titleZh: '切换为 ATR/波动率动态仓位并收紧止损',
      hypothesisZh: '在高波行情下自动降低名义仓位并采用 2x ATR 止损，有助于压缩尾部回撤。',
      evidenceZh: `当前最大回撤 ${metrics.maxDrawdownPct.toFixed(2)}%，最大杠杆 ${spec.risk.maxLeverage}x。`,
      instruction: '切换为波动率目标 20% 仓位管理，止损改为 2 倍 ATR，杠杆上限降为 1.5 倍',
    });
  }

  // 4. Trade count & statistical power
  if (metrics.tradeCount < 15) {
    overfittingRisks.push(`总成交仅 ${metrics.tradeCount} 笔，统计检验力严重不足（单笔盈亏即可显著改写 Sharpe 与胜率）。`);
  }
  if (metrics.winRatePct < 40 && metrics.payoffRatio !== null && metrics.payoffRatio < 1.5 && metrics.tradeCount >= 5) {
    findings.push(`交易质量偏弱：胜率 ${metrics.winRatePct.toFixed(1)}% 且盈亏比仅 ${metrics.payoffRatio.toFixed(2)}，未形成正期望赔率结构。`);
    if (spec.archetype === 'SINGLE_ASSET_RULES') {
      suggestions.push({
        id: 'sug_volume_confirm',
        titleZh: '叠加放量确认与移动止损保护盈利',
        hypothesisZh: '仅在成交量高于 20 周期均值时入场并用 4% 移动止损锁定趋势利润，改善盈亏比。',
        evidenceZh: `当前胜率 ${metrics.winRatePct.toFixed(1)}%、盈亏比 ${metrics.payoffRatio.toFixed(2)}。`,
        instruction: '增加成交量放量过滤，并设置 4% 移动止损',
      });
    }
  }

  // 5. IS vs OOS & Walk-Forward degradation
  if (metrics.isSharpe !== null && metrics.oosSharpe !== null) {
    const sharpeCollapse = metrics.isSharpe > 0.3 && metrics.oosSharpe < 0;
    const returnCollapse =
      metrics.isReturnPct !== null &&
      metrics.oosReturnPct !== null &&
      metrics.isReturnPct > 1 &&
      metrics.oosReturnPct < -2;
    if (sharpeCollapse || returnCollapse) {
      overfittingRisks.push(
        `样本内外显著衰减：样本内 Sharpe=${metrics.isSharpe.toFixed(2)} (收益 ${metrics.isReturnPct?.toFixed(2)}%)，但样本外 Sharpe 骤降至 ${metrics.oosSharpe.toFixed(2)} (OOS 收益 ${metrics.oosReturnPct?.toFixed(2)}%)，存在明显过拟合或市场状态切换失效。`,
      );
    } else {
      findings.push(
        `样本内外一致性：IS 收益 ${metrics.isReturnPct?.toFixed(2)}% (Sharpe=${metrics.isSharpe.toFixed(2)}) vs OOS 收益 ${metrics.oosReturnPct?.toFixed(2)}% (Sharpe=${metrics.oosSharpe.toFixed(2)})；Walk-Forward ${metrics.wfPositiveFolds}/${metrics.wfTotalFolds} 折为正。`,
      );
    }
  }
  if (metrics.wfTotalFolds >= 4 && metrics.wfPositiveFolds <= 1) {
    overfittingRisks.push(
      `滚动样本外稳定性不足：Walk-Forward 仅 ${metrics.wfPositiveFolds}/${metrics.wfTotalFolds} 折实现正收益，策略跨时间段泛化能力偏弱。`,
    );
  }

  // 6. Regime vulnerability
  if (metrics.worstRegimeName && metrics.worstRegimeReturnPct !== null && metrics.worstRegimeReturnPct < -3) {
    findings.push(
      `市场状态暴露：在「${metrics.worstRegimeName}」环境下表现最弱（阶段收益 ${metrics.worstRegimeReturnPct.toFixed(2)}%），而在「${metrics.bestRegimeName ?? '--'}」环境下最佳（${metrics.bestRegimeReturnPct?.toFixed(2) ?? '--'}%）。`,
    );
  }

  // 7. Parameter sensitivity
  if (metrics.paramSensitivityRangePct !== null && metrics.paramSensitivityRangePct > 12) {
    overfittingRisks.push(
      `参数敏感度偏高：主参数 ±20% 扰动导致总收益跨度达 ${metrics.paramSensitivityRangePct.toFixed(2)} 个百分点，结果对精确参数点位高度敏感。`,
    );
  }

  if (suggestions.length === 0) {
    suggestions.push({
      id: 'sug_stress_alt',
      titleZh: '跨标的或周期稳健性对照试验',
      hypothesisZh: '在相邻周期（如 4h）或扩大标的池上复现相同规则，以排除单一标的偶然性。',
      evidenceZh: `当前标的 ${spec.symbols.join('/')}，周期 ${spec.timeframe}，建议进行跨周期稳健检验。`,
      instruction: spec.timeframe === '1h' ? '将执行周期改为 4h 检验稳健性' : '将交易标的扩展为 BTCUSDT 和 ETHUSDT',
    });
  }

  const overallAssessmentZh =
    metrics.totalReturnPct > 0 && (metrics.cost2xReturnPct ?? 0) > 0 && (metrics.oosReturnPct ?? 0) > 0 && metrics.tradeCount >= 15
      ? `该版本在真实历史样本中录得正向净收益（${metrics.totalReturnPct.toFixed(2)}%），且通过 2x 成本压力（${metrics.cost2xReturnPct?.toFixed(2)}%）与样本外正收益初筛，可进入进一步多标的/保留样本验证。`
      : `该版本当前处于探索诊断阶段（净收益 ${metrics.totalReturnPct.toFixed(2)}%，Sharpe=${metrics.sharpe.toFixed(2)}，最大回撤 ${metrics.maxDrawdownPct.toFixed(2)}%），尚不满足稳健候选标准，建议针对下方实证缺陷迭代假设。`;

  const caveatZh =
    '统计声明：以上诊断严格基于本次历史模拟回测数据，相关性与历史表现绝不代表因果关系，亦不构成未来盈利保证或实盘交易授权。';

  return {
    parserMode: 'deterministic_local_parser',
    llmConfigured: false,
    llmModel: null,
    llmError: null,
    overallAssessmentZh,
    keyFindingsZh: findings,
    overfittingRisksZh: overfittingRisks,
    suggestions,
    caveatZh,
  };
}
