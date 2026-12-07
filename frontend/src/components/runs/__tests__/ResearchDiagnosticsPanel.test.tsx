import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';

import {
  ResearchDiagnosticsPanel,
  fmtNum,
  fmtPct,
  fundingTone,
  pboTone,
} from '../ResearchDiagnosticsPanel';
import type {
  PboDiagnosticsPayload,
  ResearchDiagnosticsOverview,
} from '../../../utils/researchDiagnostics';

const SAMPLE_OVERVIEW: ResearchDiagnosticsOverview = {
  stat_kind: 'EXPLORATORY',
  authorizes_orders: false,
  freeze_policy: 'FREEZE-2026-11-05',
  completed_runs_scanned: 3,
  funding_diagnostics_runs: [
    {
      record_id: 'SP-20240101-01',
      kind: 'strategy_spec',
      name: 'weekly partial',
      status: 'PARTIAL_MISSING',
      coverage_ratio: null,
      total_weight_slots: 10,
      missing_slots: 3,
      has_silent_zero_fallback: true,
      observed_intervals_hours: [],
      quality_report_hash: null,
    },
  ],
  pbo_candidates: { strategy_spec: ['SP-20240101-01'], model_experiment: [], intraday_spec: [], deep_sequence: [] },
  pbo_summary: {
    status: 'NOT_APPLICABLE',
    reason: 'FEWER_THAN_TWO_WEEKLY_RUNS',
    pbo: null,
    n_configs: 1,
    n_blocks: 8,
    aligned_periods: 0,
    diagnostic_only: true,
    stat_kind: 'EXPLORATORY',
    authorizes_orders: false,
  },
  non_frozen_ai_benchmark: {
    freeze_policy: 'FREEZE-2026-11-05',
    stat_kind: 'EXPLORATORY',
    authorizes_orders: false,
    total_models: 2,
    return_alpha_models: [
      {
        family: 'weekly_ml_factor',
        task_kind: 'RETURN_ALPHA_FORECAST',
        model_label: 'ridge_u100',
        record_id: 'MX-20240101-01',
        spec_sha256: 'a'.repeat(64),
        logical_dataset_hash: null,
        oos_periods: 26,
        rank_ic: null,
        sharpe_annualized: 1.12,
        total_return: 0.145,
        max_drawdown: 0.08,
        dsr_evaluated: false,
        beats_naive_baseline: null,
      },
    ],
    risk_volatility_models: [
      {
        family: 'har_rv_volatility',
        task_kind: 'RISK_VOLATILITY_FORECAST',
        model_label: 'HAR-RV BTCUSDT (24h)',
        record_id: 'HAR-01',
        spec_sha256: 'b'.repeat(64),
        logical_dataset_hash: 'c'.repeat(64),
        oos_periods: 60,
        qlike_har: 0.1234,
        qlike_naive: null,
        qlike_vs_naive_delta: null,
        dm_qlike_har_vs_naive: -2.51,
        beats_naive_baseline: true,
        time_hygiene_valid: true,
      },
    ],
    benchmark_sha256: 'd'.repeat(64),
  },
  capabilities: {
    cpcv_available: true,
    stat_arb_pair_engine: 'stat_arb_pairs/1',
    stat_arb_portfolio_engine: 'stat_arb_portfolio/1',
    non_frozen_ai_families: ['weekly_ml_factor', 'deep_sequence_torch', 'har_rv_volatility'],
  },
};

describe('ResearchDiagnosticsPanel', () => {
  it('never renders PARTIAL, NOT_APPLICABLE, or UNKNOWN states as passing ("up") tone', () => {
    expect(fundingTone('COMPLETE')).toBe('up');
    expect(fundingTone('PARTIAL_MISSING')).toBe('warn');
    expect(fundingTone('NO_FUNDING_DATA')).toBe('warn');
    expect(fundingTone('UNKNOWN')).toBe('neutral');
    expect(fundingTone(null)).toBe('neutral');

    const notApp: PboDiagnosticsPayload = SAMPLE_OVERVIEW.pbo_summary;
    expect(pboTone(notApp)).toBe('neutral');
    expect(pboTone({ ...notApp, status: 'EVALUATED', pbo: 0.65 })).toBe('warn');
    expect(pboTone({ ...notApp, status: 'EVALUATED', pbo: 0.25 })).toBe('up');

    expect(fmtNum(null)).toBe('--');
    expect(fmtNum(Number.NaN)).toBe('--');
    expect(fmtPct(null)).toBe('--');
    expect(fmtPct(Number.POSITIVE_INFINITY)).toBe('--');
  });

  it('renders "--" for missing fields and non-passing tones for PARTIAL_MISSING / NOT_APPLICABLE', () => {
    const html = renderToStaticMarkup(
      React.createElement(ResearchDiagnosticsPanel, {
        initialTab: 'pbo_funding',
        initialOverview: SAMPLE_OVERVIEW,
        initialPbo: SAMPLE_OVERVIEW.pbo_summary,
      }),
    );

    expect(html).toContain('EXPLORATORY');
    expect(html).toContain('SP-20240101-01');
    expect(html).toContain('--');
    // PARTIAL_MISSING renders with warn tone, never up
    expect(html).toContain('data-tone="warn">PARTIAL_MISSING</span>');
    expect(html).not.toContain('data-tone="up">PARTIAL_MISSING</span>');
    // NOT_APPLICABLE renders without data-tone="up"
    expect(html).toContain('>NOT_APPLICABLE</span>');
    expect(html).not.toContain('data-tone="up">NOT_APPLICABLE</span>');
  });

  it('strictly separates RETURN_ALPHA_FORECAST and RISK_VOLATILITY_FORECAST tables with FREEZE-2026-11-05', () => {
    const html = renderToStaticMarkup(
      React.createElement(ResearchDiagnosticsPanel, {
        initialTab: 'benchmark',
        initialOverview: SAMPLE_OVERVIEW,
      }),
    );

    expect(html).toContain('FREEZE-2026-11-05');
    expect(html).toContain('RETURN_ALPHA_FORECAST');
    expect(html).toContain('RISK_VOLATILITY_FORECAST');
    expect(html).toContain('ridge_u100');
    expect(html).toContain('HAR-RV BTCUSDT (24h)');
    expect(html).toContain('--');

    // Alpha section strictly precedes Risk section in two separate tables
    const alphaIdx = html.indexOf('RETURN_ALPHA_FORECAST');
    const riskIdx = html.indexOf('RISK_VOLATILITY_FORECAST');
    expect(alphaIdx).toBeGreaterThan(-1);
    expect(riskIdx).toBeGreaterThan(alphaIdx);
    const alphaSlice = html.slice(alphaIdx, riskIdx);
    const riskSlice = html.slice(riskIdx);
    expect(alphaSlice).toContain('ridge_u100');
    expect(alphaSlice).not.toContain('HAR-RV BTCUSDT (24h)');
    expect(riskSlice).toContain('HAR-RV BTCUSDT (24h)');
    expect(riskSlice).not.toContain('ridge_u100');
  });
});
