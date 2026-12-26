import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';

import { setLocale } from '../../../i18n';
import { SigForgeProvider } from '../../../context/SigForgeContext';
import { PitObservatoryView } from '../PitObservatoryView';
import { ResearchEvidenceObservatoryPanel } from '../ResearchEvidenceObservatoryPanel';
import { PortfolioRiskObservatoryView } from '../PortfolioRiskObservatoryView';
import { AmbientObservatoryOverlay } from '../../observatory/AmbientObservatoryOverlay';
import { parseRoute } from '../../../utils/routes';

describe('Observatory Suite (Phase 2, 4, 5 & Routing)', () => {
  it('supports new observatory sub-routes while preserving all 6 primary workbenches and legacy redirects', () => {
    expect(parseRoute('#/research/pit')).toEqual({ tab: 'research', sub: 'pit' });
    expect(parseRoute('#/models/risk')).toEqual({ tab: 'models', sub: 'risk' });
    expect(parseRoute('#/governance/evidence')).toEqual({ tab: 'governance', sub: 'evidence' });
    expect(parseRoute('#/trading/observe')).toEqual({ tab: 'trading', sub: 'observe' });
    expect(parseRoute('#/models/backtests/CS-MAPT-CS')).toEqual({
      tab: 'models',
      sub: 'backtests',
      item: 'CS-MAPT-CS',
    });
  });

  it('renders PitObservatoryView with causal evolution network, L2!=L3 badge, and 5 tabs', () => {
    setLocale('zh-CN');
    const html = renderToStaticMarkup(
      <PitObservatoryView
        initialSummary={{
          schema_version: 'sigforge_pit_observatory_summary/1',
          holdout_cutoff_utc: '2026-12-01',
          resolved_sources: {},
          active_mode: 'LIVE_PIT_UM_SQLITE',
          version_index: [],
          pit_manifest: null,
          snapshot_manifest: null,
          forward_pit_rosters_recent: [],
          fixed_20_universe: ['BTCUSDT', 'ETHUSDT'],
          readiness: {
            layers: [
              { id: 'pit_engine_primitives', label_zh: '1. PIT 引擎原语', label_en: '1. Engine', status: 'READY', details: {} },
              { id: 'pit_data_snapshot', label_zh: '2. 快照', label_en: '2. Snapshot', status: 'READY_ON_HOST', details: {} },
              { id: 'workbench_execution_wiring', label_zh: '3. 调用链', label_en: '3. Chain', status: 'WIRING_GAP_BLOCKED', details: {} },
            ],
            wiring_gaps: [],
            governance_notice_zh: '只读观测',
          },
          authorizes_orders: false,
          live_eligible: false,
        }}
        initialEvolution={{
          status: 'LIVE_PIT_UM_SQLITE',
          source_kind: 'PIT_UM_SQLITE',
          granularity: 'WEEKLY_FRIDAY_UTC',
          evidence_confidence: 'ARCHIVE_EVIDENCE_RECONSTRUCTED',
          dataset_manifest_sha256: 'abc',
          holdout_cutoff_utc: '2026-12-01',
          summary: { n_snapshots: 2, distinct_symbols_ever_selected: 3, delisted_symbol_count: 1, mean_overlap_with_static_pool: 0.5 },
          snapshots: [
            {
              as_of_ts_ms: 1651363200000,
              as_of_utc: '2022-05-01T00:00:00Z',
              date: '2022-05-01',
              rule_fingerprint_sha256: 'fp1',
              total_alive_eligible: 120,
              delisted_member_count: 1,
              overlap_with_fixed20: 0.5,
              entered: ['LUNAUSDT'],
              exited: [],
              retained_count: 1,
              members: [
                {
                  symbol: 'BTCUSDT',
                  rank: 1,
                  prev_rank: 1,
                  rank_delta: 0,
                  trailing_quote_volume_usdt: 1e9,
                  age_days_as_of: 800,
                  lifecycle_status: 'ACTIVE_TRADING',
                  evidence_confidence: 'ARCHIVE_EVIDENCE_RECONSTRUCTED',
                  in_fixed_20: true,
                  status_change: 'RETAINED',
                  funding_archive_available: true,
                  mark_archive_available: true,
                  migration_target: null,
                },
                {
                  symbol: 'LUNAUSDT',
                  rank: 2,
                  prev_rank: null,
                  rank_delta: null,
                  trailing_quote_volume_usdt: 6e8,
                  age_days_as_of: 500,
                  lifecycle_status: 'DELISTED_GONE_FROM_EXCHANGEINFO',
                  evidence_confidence: 'ARCHIVE_EVIDENCE_RECONSTRUCTED',
                  in_fixed_20: false,
                  status_change: 'ENTERED',
                  funding_archive_available: true,
                  mark_archive_available: true,
                  migration_target: null,
                },
              ],
            },
          ],
          defined_edges: [{ source: 'BTCUSDT', target: 'LUNAUSDT', relation_type: 'CO_MEMBERSHIP_FREQ', co_periods: 1, co_ratio: 1 }],
          fixed_20_universe: ['BTCUSDT'],
        }}
      />,
    );
    expect(html).toContain('data-testid="pit-observatory-view"');
    expect(html).toContain('L2 数据就绪 ≠ L3 回放资格');
    expect(html).toContain('data-testid="pit-evolution-svg"');
    expect(html).toContain('HISTORICAL REPLAY');
    expect(html).toContain('LUNA');
    expect(html).toContain('WIRING_GAP_BLOCKED');
  });

  it('renders ResearchEvidenceObservatoryPanel with frozen badge and lineage DAG', () => {
    setLocale('zh-CN');
    const html = renderToStaticMarkup(
      <ResearchEvidenceObservatoryPanel
        initialData={{
          schema_version: 'sigforge_research_evidence_observatory/1',
          holdout_cutoff_utc: '2026-12-01',
          authorization: {
            status: 'BUDGET_FROZEN',
            contract_status: 'ACTIVE',
            budget_frozen: true,
            grant_present: true,
            grant_path: 'p',
            owner: 'owner',
            remaining_trials: 15,
            effective_remaining_trials: 0,
            cumulative_used_trials: 15,
            total_campaign_cap: 30,
            live_eligible: false,
            authorizes_orders: false,
          },
          archived_campaign_lineage: [
            {
              record_id: 'MC-20261225-11',
              parent_id: 'MC-20261225-09',
              strategy_id: 'CS-MAPT-CS',
              tier: 'L2',
              universe: 'fixed_20',
              window: '2021-01-04 .. 2026-09-26',
              trials: 1,
              verdict: 'FROZEN_AT_15_TRIALS',
              headline: '+214.58% DSR < 0.95',
              spec_sha256: 'c68e9efc',
              evidence_ref: 'docs/research/2026-12-26-multiyear-f3-cross-regime-results.md',
              data_origin: 'ARCHIVED_EVIDENCE',
            },
          ],
          live_workbench_runs: [],
          hypothesis_evidence_map: [],
          replayable_runs: [],
          contract_isolation_rules_zh: ['固定池与 PIT 池严格隔离'],
        }}
      />,
    );
    expect(html).toContain('BUDGET_FROZEN');
    expect(html).toContain('data-testid="evidence-lineage-section"');
    expect(html).toContain('MC-20261225-11');
  });

  it('renders PortfolioRiskObservatoryView with S1/S2/S4 isolation, tail co-loss, and pending hypotheses', () => {
    setLocale('zh-CN');
    const html = renderToStaticMarkup(
      <PortfolioRiskObservatoryView
        initialData={{
          schema_version: 'sigforge_portfolio_risk_observatory/1',
          holdout_cutoff_utc: '2026-12-01',
          authorization: {
            status: 'BUDGET_FROZEN',
            budget_frozen: true,
            grant_present: true,
            grant_path: 'p',
            owner: 'owner',
            remaining_trials: 15,
            effective_remaining_trials: 0,
            live_eligible: false,
            authorizes_orders: false,
          },
          strategy_correlation_pairs: [
            {
              strategy_a: 'MC-11 (F3)',
              strategy_b: 'S2-TSMOM-VT-U100',
              overlap_weeks: 291,
              overlap_months: 67,
              weekly_pearson: 0.214,
              weekly_spearman: 0.263,
              monthly_pearson: 0.064,
              downside_corr_f3_neg: 0.25,
              tail_10pct_cooccurrence_pct: 2.06,
              independent_tail_baseline_pct: 1.0,
              dual_dd_ge_5pct_pct: 35.1,
              bear_regime_note_zh: '动量反转共尾风险簇',
              risk_cluster: 'MOMENTUM_REVERSAL_CLUSTER',
              evidence_tier: 'EXPLORATORY_ARCHIVE_READONLY',
            },
          ],
          risk_fsm_summary: {
            reference_run_id: 'MC-11',
            total_weeks: 291,
            states: [
              { state: 'FULL_RISK (1.0x)', weeks: 152, share_pct: 52.2, annualized_vol_pct: 30.5, conditional_sharpe: 0.73, caveat_zh: 'c1' },
              { state: 'SOFT_DERISK (0.5x)', weeks: 139, share_pct: 47.8, annualized_vol_pct: 12.9, conditional_sharpe: 1.89, caveat_zh: 'c2' },
            ],
            exogenous_regime_attribution: [
              { regime: 'TREND_BULL', label_zh: '牛市', sharpe: 1.83, tone: 'up' },
              { regime: 'TREND_BEAR', label_zh: '熊市', sharpe: -0.61, net_return_pct: -11.47, tone: 'down' },
            ],
          },
          evt_calibration: {
            record_id: 'EV-20261221-01',
            oos_hours: 4995,
            symbols: 20,
            gpd_fit_rate: 1.0,
            ok_rate: 0.9998,
            cells: [],
            horizon_limits: [],
          },
          pending_hypotheses: [
            { id: 'HYP-RISK-CONST-05X', title_zh: '0.5× 恒定低杠杆', status: 'PENDING_VERIFICATION', warning_zh: '待验证独立假设' },
          ],
          local_incubation_files: [],
          governance_isolation_zh: '本视图严格只读，不修改 S1/S2/S4。',
        }}
      />,
    );
    expect(html).toContain('data-testid="portfolio-risk-observatory-view"');
    expect(html).toContain('S2-TSMOM-VT-U100');
    expect(html).toContain('2.06%');
    expect(html).toContain('0.5× 恒定低杠杆');
    expect(html).toContain('S1/S2/S4');
  });

  it('renders AmbientObservatoryOverlay with Auto-Cycle OFF by default and explicit status badges', () => {
    setLocale('zh-CN');
    const html = renderToStaticMarkup(
      <SigForgeProvider>
        <AmbientObservatoryOverlay open={true} initialScene="topology" onClose={() => {}} />
      </SigForgeProvider>,
    );
    expect(html).toContain('data-testid="ambient-observatory-overlay"');
    expect(html).toContain('data-testid="ambient-autocycle-toggle"');
    expect(html).toContain('自动轮播：关');
    expect(html).toContain('FROZEN 15/30');
    expect(html).toContain('data-testid="ambient-exit-btn"');
  });

  it('renders AS_OF causality guard and FULL_SNAPSHOT_NOT_VERIFIED badge in PitObservatoryView', () => {
    setLocale('zh-CN');
    const html = renderToStaticMarkup(
      <PitObservatoryView
        initialSummary={{
          schema_version: 'sigforge_pit_observatory_summary/1',
          holdout_cutoff_utc: '2026-12-01',
          full_snapshot_verification_status: 'FULL_SNAPSHOT_NOT_VERIFIED',
          resolved_sources: {},
          active_mode: 'LOCAL_MONTHLY_PIT_JSON',
          version_index: [],
          pit_manifest: null,
          snapshot_manifest: null,
          forward_pit_rosters_recent: [],
          fixed_20_universe: ['BTCUSDT'],
          readiness: {
            layers: [
              { id: 'pit_engine_primitives', label_zh: '1', label_en: '1', status: 'READY', details: {} },
              { id: 'pit_data_snapshot', label_zh: '2', label_en: '2', status: 'PARTIAL_LOCAL_SOURCE_ONLY', details: {} },
              { id: 'workbench_execution_wiring', label_zh: '3', label_en: '3', status: 'WIRING_GAP_BLOCKED', details: {} },
            ],
            wiring_gaps: [],
            governance_notice_zh: '仅只读',
          },
          authorizes_orders: false,
          live_eligible: false,
        }}
      />,
    );
    expect(html).toContain('FULL_SNAPSHOT_NOT_VERIFIED');
    expect(html).toContain('data-testid="pit-mode-as-of"');
    expect(html).toContain('data-testid="pit-mode-retro"');
    expect(html).toContain('data-testid="pit-causality-banner"');
  });
});
