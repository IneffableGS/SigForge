import { describe, expect, it } from 'vitest';
import {
  buildGuidedWorkflowFromPrepare,
  coverageTone,
  formatLagSeconds,
  formatSignedPct,
  formatUsdCompact,
  riskLevelTone,
  seatScoreTone,
  selectFinalist,
  type PrepareBacktestResponse,
  type TargetFinalist,
  type TargetSelectionRun,
} from '../targetCouncil';

const makeFinalist = (symbol: string, rank: number, score: number, veto = false): TargetFinalist => ({
  rank,
  symbol,
  base_asset: symbol.replace('USDT', ''),
  tick_size: '0.001',
  last_price: 2.5,
  quote_volume_24h: 120_000_000,
  price_change_pct_24h: 9.25,
  intraday_range_pct_24h: 11.4,
  hotspot_score: 82.0,
  composite_score: score,
  base_weighted_score: score,
  disagreement_penalty: 0,
  hype_cap_applied: false,
  risk_veto: veto,
  risk_level: veto ? 'CRITICAL' : 'LOW',
  evidence_completeness: 0.83,
  available_seats_count: 5,
  total_seats_count: 6,
  recommended_archetype: 'trend_breakout',
  suggested_exec_tf: 5,
  suggested_htf: 60,
  conflict_notes: [],
  support_summary: ['Strong ADX trend expansion'],
  objection_summary: [],
  risks: ['Monitor taker crowding'],
  minute_coverage: {
    symbol,
    db_exists: true,
    rows: 43200,
    first: '2026-10-18',
    last: '2026-11-17',
    days_covered: 31,
    is_fresh_to_yesterday: true,
    needs_hydration: false,
  },
  seats: [],
  evidence_items: [],
  provenance: [],
  evidence_bundle_sha256: 'deadbeef01234567',
});

const sampleRun = (): TargetSelectionRun => {
  const f1 = makeFinalist('SOLUSDT', 1, 79.5, false);
  const f2 = makeFinalist('SUIUSDT', 2, 71.0, false);
  return {
    selection_id: 'CD-20261119-01',
    scorer_version: 'target-council/1',
    research_only: true,
    authorizes_orders: false,
    selection_bias_warning: 'Selection bias warning',
    created_at_utc: '2026-11-19T12:00:00+00:00',
    as_of_utc: '2026-11-19T12:00:00+00:00',
    requested_mode: 'deterministic',
    actual_mode: 'deterministic',
    llm_model: null,
    parameters: {
      scan_limit: 30,
      finalist_limit: 6,
      min_quote_vol_24h: 15_000_000,
      max_spread_bps: 15,
      min_top10_depth_usdt: 25_000,
    },
    universe_stats: {
      total_fapi_perps: 260,
      non_crypto_excluded: 3,
      scanned_hotspots: 30,
      finalists_count: 2,
      rejected_count: 28,
    },
    winner_status: 'SELECTED',
    winner_symbol: 'SOLUSDT',
    winner: f1,
    finalists: [f1, f2],
    rejected: [],
    handoff_preview: null,
  };
};

describe('targetCouncil helpers', () => {
  it('formats numbers and null-safe fallbacks cleanly', () => {
    expect(formatUsdCompact(1_520_000_000)).toBe('$1.52B');
    expect(formatUsdCompact(45_300_000)).toBe('$45.30M');
    expect(formatUsdCompact(null)).toBe('--');
    expect(formatSignedPct(4.5)).toBe('+4.50%');
    expect(formatSignedPct(-2.125)).toBe('-2.13%');
    expect(formatLagSeconds(42)).toBe('42s');
    expect(formatLagSeconds(720)).toBe('12m');
    expect(formatLagSeconds(7200)).toBe('2.0h');
  });

  it('maps tones for seat scores, risk levels, and coverage', () => {
    expect(seatScoreTone(80, false, 'FULL')).toBe('up');
    expect(seatScoreTone(55, false, 'PARTIAL')).toBe('warn');
    expect(seatScoreTone(75, true, 'FULL')).toBe('down');
    expect(seatScoreTone(null, false, 'UNAVAILABLE')).toBe('neutral');
    expect(riskLevelTone('CRITICAL')).toBe('down');
    expect(riskLevelTone('LOW')).toBe('up');
    expect(coverageTone('FULL')).toBe('up');
    expect(coverageTone('STALE')).toBe('warn');
  });

  it('selects requested finalist or defaults to winner', () => {
    const run = sampleRun();
    expect(selectFinalist(run, null)?.symbol).toBe('SOLUSDT');
    expect(selectFinalist(run, 'SUIUSDT')?.symbol).toBe('SUIUSDT');
    expect(selectFinalist(run, 'MISSINGUSDT')?.symbol).toBe('SOLUSDT');
  });

  it('compiles GuidedWorkflowState cleanly from prepare-backtest response', () => {
    const run = sampleRun();
    const prep: PrepareBacktestResponse = {
      selection_id: 'CD-20261119-01',
      symbol: 'SUIUSDT',
      winner_status: 'SELECTED',
      risk_veto: false,
      minute_coverage: makeFinalist('SUIUSDT', 2, 71.0).minute_coverage,
      hydration: null,
      hypothesis: { hypothesis_id: 'HY-20261119-05' },
      handoff: {
        selection_id: 'CD-20261119-01',
        symbol: 'SUIUSDT',
        recommended_archetype: 'trend_breakout',
        ready_for_backtest: true,
        minute_coverage: makeFinalist('SUIUSDT', 2, 71.0).minute_coverage,
        selection_bias_warning: 'bias',
        intraday_spec_prefill: {
          name: 'Council SUIUSDT trend_breakout',
          symbol: 'SUIUSDT',
          strategy_id: 'generic_strategy',
          exec_timeframe_minutes: 5,
          start: '2026-10-18',
          end: '2026-11-17',
          hypothesis_id: 'HY-20261119-05',
          params: { entry_order_mode: 'atr_breakout' },
          instrument: { tick_size: 0.0001 },
          risk: {},
        },
        hypothesis_prefill: {
          statement: 'SUI breakout edge statement',
        },
      },
    };

    const guided = buildGuidedWorkflowFromPrepare(prep, run);
    expect(guided.target).toBe('intraday_spec');
    expect(guided.hypothesisId).toBe('HY-20261119-05');
    expect(guided.sourceRecord).toEqual({
      id: 'CD-20261119-01',
      stage: 'council',
      verdict: 'SUIUSDT 71',
    });
    expect(guided.prefill.symbol).toBe('SUIUSDT');
    expect(guided.prefill.entry_order_mode).toBe('atr_breakout');
    expect(guided.prefill.tick_size).toBe('0.0001');
  });
});
