// Types for TradingView-aligned technical indicators (GET /api/indicators & POST /api/indicators/compute).

export interface IndicatorParamSpec {
  name: string;
  kind: 'int' | 'float' | 'str' | 'bool';
  default: number | string | boolean;
  min_value?: number | null;
  max_value?: number | null;
  choices?: string[] | null;
  description: string;
}

export interface IndicatorOutputSpec {
  name: string;
  description: string;
}

export interface IndicatorSpecItem {
  id: string;
  display_name: string;
  tv_name: string;
  category: 'moving_average' | 'momentum' | 'volatility' | 'trend' | 'volume' | 'structure' | string;
  scope: string;
  inputs: string[];
  params: IndicatorParamSpec[];
  outputs: IndicatorOutputSpec[];
  warmup_formula: string;
  description: string;
}

export interface MinuteSymbolMeta {
  symbol: string;
  bars: number;
  start_ts: number;
  end_ts: number;
  start: string;
  end: string;
}

export interface IndicatorCatalogResponse {
  indicators: IndicatorSpecItem[];
  categories: string[];
  count: number;
  scope: string;
  distinction: string;
  source: string;
  minute_symbols: MinuteSymbolMeta[];
}

export interface IndicatorComputedItem {
  id: string;
  alias: string;
  tv_name: string;
  params: Record<string, number | string | boolean>;
  outputs: Record<string, (number | null)[]>;
  latest: Record<string, number | null>;
}

export interface IndicatorComputeResponse {
  symbol: string;
  timeframe_minutes: number;
  bars: number;
  timestamps: number[];
  indicators: IndicatorComputedItem[];
  scope: string;
}
