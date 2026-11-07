// Chart colours for every chart engine (lightweight-charts, the in-house SVG engine and the
// TradingView widget). One source so a candle means the same thing everywhere.
// Values mirror the tokens in src/index.css; see DESIGN.md "Charts".
// Series colours are categorical and stay inside the plot and its legend: tide = primary
// series (MA50, DIF, RSI), ochre = second series (MA20, DEA). Ochre is not the caution amber.

export const CHART = {
  background: '#ffffff',
  text: '#536176',
  grid: '#eef2f7',
  gridStrong: '#e3e9f0',
  axis: '#e3e9f0',
  crosshair: '#9aa6b5',
  separator: '#e3e9f0',
  separatorHover: '#d2dae4',
  up: '#0f8a5f',
  down: '#d03a52',
  upVolume: 'rgba(15, 138, 95, 0.28)',
  downVolume: 'rgba(208, 58, 82, 0.26)',
  ma20: '#c27c12',
  ma50: '#1b58aa',
  rsi: '#1b58aa',
  dif: '#1b58aa',
  dea: '#c27c12',
  overbought: '#d03a52',
  oversold: '#0f8a5f',
  midline: '#d2dae4',
  label: '#7b8798',
} as const;
