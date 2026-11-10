// Chart colours for every chart engine (lightweight-charts, the in-house SVG engine and the
// TradingView widget). One source so a candle means the same thing everywhere.
// Values mirror the tokens in src/index.css; see DESIGN.md "Charts".
// Series colours are categorical and stay inside the plot and its legend: tide = primary
// series (MA50, DIF, RSI, the system blue #0462d3), ochre #c27c12 = second series (MA20, DEA). Ochre is not the caution amber.
// Light grid palette (DESIGN.md "Charts", 2026-11-09).

export const CHART = {
  background: '#ffffff',
  text: '#5c5c5c',
  grid: '#f0f0ef',
  gridStrong: '#e6e6e6',
  axis: '#e6e6e6',
  crosshair: '#a3a3a3',
  separator: '#e6e6e6',
  separatorHover: '#d4d4d4',
  up: '#0f8a5f',
  down: '#d03a52',
  upVolume: 'rgba(15, 138, 95, 0.28)',
  downVolume: 'rgba(208, 58, 82, 0.26)',
  ma20: '#c27c12',
  ma50: '#0462d3',
  rsi: '#0462d3',
  dif: '#0462d3',
  dea: '#c27c12',
  overbought: '#d03a52',
  oversold: '#0f8a5f',
  midline: '#d4d4d4',
  label: '#6b6b6b',
  /** Axis and legend text in the text serif (DESIGN.md "Typography"); canvas engines need the family by name. */
  font: '"Source Serif 4 Variable", "Noto Serif SC Variable", Georgia, serif',
} as const;
