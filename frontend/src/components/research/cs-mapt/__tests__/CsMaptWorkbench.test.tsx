import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';

import { FactorAttributionBarsSvg, MultiEquitySvg, SensitivityHeatmapSvg } from '../CsMaptCharts';
import { CsMaptStrategyHub } from '../CsMaptStrategyHub';
import { CsMaptStrategyWorkbench } from '../CsMaptStrategyWorkbench';
import { setLocale } from '../../../../i18n';

describe('CS-MAPT Three-Strategy Research Workbenches UI', () => {
  it('renders the 4-strategy hub with research-only isolation and all 4 cards', () => {
    setLocale('zh-CN');
    const html = renderToStaticMarkup(
      <CsMaptStrategyHub onSelectStrategy={() => {}} onOpenClassicToolbox={() => {}} />,
    );
    expect(html).toContain('divergence_reversal');
    expect(html).toContain('CS-MAPT-CS');
    expect(html).toContain('CS-MAPT-INTRA');
    expect(html).toContain('CS-MAPT-EVT');
    expect(html).toContain('研究专用 · 严禁实盘');
    expect(html).toContain('2026-12-01');
  });

  it('renders all 6 tabs and research-only badges for CS, INTRA, and EVT workbenches', () => {
    setLocale('zh-CN');
    for (const sid of ['CS-MAPT-CS', 'CS-MAPT-INTRA', 'CS-MAPT-EVT'] as const) {
      const html = renderToStaticMarkup(<CsMaptStrategyWorkbench strategyId={sid} onBack={() => {}} />);
      expect(html).toContain(sid);
      expect(html).toContain('研究专用 · 严禁实盘');
      for (const tabId of ['overview', 'parameters', 'governance', 'runs', 'results', 'compare']) {
        expect(html).toContain(`data-testid="wb-tab-${tabId}"`);
      }
    }
  });

  it('renders charts honestly for both real data and empty/unrun states', () => {
    const emptyEq = renderToStaticMarkup(<MultiEquitySvg series={[]} emptyText="NO_EQUITY_YET" />);
    expect(emptyEq).toContain('NO_EQUITY_YET');

    const realEq = renderToStaticMarkup(
      <MultiEquitySvg
        series={[
          {
            id: 'run1',
            label: 'CS Baseline',
            color: '#0462d3',
            points: [
              { timestamp_ms: 1, equity: 100000, drawdown: 0 },
              { timestamp_ms: 2, equity: 102500, drawdown: 0.01 },
            ],
          },
        ]}
        emptyText="NO_EQUITY_YET"
      />,
    );
    expect(realEq).toContain('<svg');
    expect(realEq).toContain('CS Baseline');

    const attrHtml = renderToStaticMarkup(
      <FactorAttributionBarsSvg entries={[['F1', 1250.5], ['F6', -320.25]]} emptyText="EMPTY" />,
    );
    expect(attrHtml).toContain('F1');
    expect(attrHtml).toContain('+1250.50');
    expect(attrHtml).toContain('-320.25');

    const heat2d = renderToStaticMarkup(
      <SensitivityHeatmapSvg
        results={[
          { point: { a: 1, b: 10 }, status: 'DONE', summary: { sharpe: 0.85, total_return: 0.12 } },
          { point: { a: 2, b: 10 }, status: 'DONE', summary: { sharpe: 1.15, total_return: 0.18 } },
          { point: { a: 1, b: 20 }, status: 'DONE', summary: { sharpe: 0.45, total_return: 0.05 } },
          { point: { a: 2, b: 20 }, status: 'DONE', summary: { sharpe: 0.95, total_return: 0.14 } },
        ]}
        emptyText="NO_GRID"
      />,
    );
    expect(heat2d).toContain('1.150');
    expect(heat2d).toContain('18.00%');
  });
});
