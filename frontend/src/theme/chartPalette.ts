// Chart colours for every chart engine (lightweight-charts, the in-house SVG engine and the
// TradingView widget). One source so a candle means the same thing everywhere.
// Values mirror the tokens in src/index.css; see DESIGN.md "Charts".
// Series colours are categorical and stay inside the plot and its legend: tide = primary
// series (MA50, DIF, RSI), ochre #c49a65 = second series (MA20, DEA). Ochre is not the caution amber.
// Dark lab palette (DESIGN.md "Charts", 2026-11-09).

export const CHART = {
  background: '#141718',
  text: '#929a99',
  grid: 'rgba(255, 255, 255, 0.055)',
  gridStrong: 'rgba(255, 255, 255, 0.08)',
  axis: 'rgba(255, 255, 255, 0.10)',
  crosshair: '#737d7c',
  separator: 'rgba(255, 255, 255, 0.10)',
  separatorHover: 'rgba(255, 255, 255, 0.16)',
  up: '#55b88c',
  down: '#e47c86',
  upVolume: 'rgba(85, 184, 140, 0.30)',
  downVolume: 'rgba(228, 124, 134, 0.28)',
  ma20: '#c49a65',
  ma50: '#8cafd8',
  rsi: '#8cafd8',
  dif: '#8cafd8',
  dea: '#c49a65',
  overbought: '#e47c86',
  oversold: '#55b88c',
  midline: 'rgba(255, 255, 255, 0.14)',
  label: '#707978',
} as const;
