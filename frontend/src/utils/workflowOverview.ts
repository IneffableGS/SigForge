// Fixed content of the workflow overview (#/workflow): where each link goes and the layout of
// the data-loop illustration. Kept apart from the view so tests can check every link lands on
// an existing route. Script names stay for layout tests only and are not shown in the UI.

export const OVERVIEW_LINKS = {
  primary: '#/trading/cockpit',
  secondary: '#/governance/audit',
  data: '#/governance/evidence',
  research: '#/research/validation',
  portfolio: '#/models/strategies',
  execution: '#/models/strategies',
} as const;

/** The daily data loop, clockwise from the top; each node names the script that does the step. */
export const DATA_LOOP = [
  { key: 'sync', script: 'sync_binance_vision.py', x: 260, y: 62 },
  { key: 'index', script: 'build_crypto_index.py', x: 430, y: 160 },
  { key: 'panels', script: 'build_index_panels.py', x: 260, y: 258 },
  { key: 'health', script: 'probe_source_health.py', x: 90, y: 160 },
] as const;

/** Reference size of every illustration panel (DESIGN.md: --c = 100cqw / 520). */
export const PANEL_W = 520;
export const PANEL_H = 320;

export const pctX = (x: number) => `${(x / PANEL_W) * 100}%`;
export const pctY = (y: number) => `${(y / PANEL_H) * 100}%`;
