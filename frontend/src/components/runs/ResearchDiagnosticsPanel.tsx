import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';

import { useI18n } from '../../i18n';
import { NO_DATA, shortHash } from '../../utils/researchObjects';
import {
  fetchResearchDiagnosticsOverview,
  fetchResearchPboDiagnostics,
  fetchStatArbScreen,
  type PboDiagnosticsPayload,
  type ResearchDiagnosticsOverview,
  type StatArbScreenPayload,
} from '../../utils/researchDiagnostics';
import { Panel } from '../ui/Panel';
import { Readout, ReadoutItem } from '../ui/Readout';
import { Tag, type TagTone } from '../ui/Tag';

type DiagTab = 'pbo_funding' | 'stat_arb' | 'benchmark';

export const fmtNum = (val: number | null | undefined, digits = 3): string =>
  typeof val === 'number' && Number.isFinite(val) ? val.toFixed(digits) : NO_DATA;

export const fmtPct = (val: number | null | undefined, digits = 1): string =>
  typeof val === 'number' && Number.isFinite(val) ? `${(val * 100).toFixed(digits)}%` : NO_DATA;

export const fundingTone = (status: string | null | undefined): TagTone => {
  if (status === 'COMPLETE') return 'up';
  if (status === 'PARTIAL_MISSING' || status === 'NO_FUNDING_DATA') return 'warn';
  return 'neutral';
};

export const pboTone = (payload: PboDiagnosticsPayload | null | undefined): TagTone => {
  if (!payload || payload.status !== 'EVALUATED' || payload.pbo == null) return 'neutral';
  return payload.pbo < 0.5 ? 'up' : 'warn';
};

/**
 * Read-only research diagnostics module (Phase 2 productization):
 * - CSCV PBO & Funding Coverage Diagnostics
 * - Statistical Arbitrage Read-Only Pair Screen
 * - Non-Frozen Financial AI Benchmark (FREEZE-2026-11-05)
 *
 * Strictly exploratory (authorizes_orders = false); missing values render as "--".
 */
export const ResearchDiagnosticsPanel: React.FC<{
  initialTab?: DiagTab;
  initialOverview?: ResearchDiagnosticsOverview | null;
  initialPbo?: PboDiagnosticsPayload | null;
  initialStatArb?: StatArbScreenPayload | null;
}> = ({ initialTab = 'pbo_funding', initialOverview = null, initialPbo = null, initialStatArb = null }) => {
  const { t } = useI18n();
  const [tab, setTab] = useState<DiagTab>(initialTab);
  const [overview, setOverview] = useState<ResearchDiagnosticsOverview | null>(initialOverview);
  const [pboDetail, setPboDetail] = useState<PboDiagnosticsPayload | null>(initialPbo);
  const [statArb, setStatArb] = useState<StatArbScreenPayload | null>(initialStatArb);
  const [loading, setLoading] = useState(false);
  const [screening, setScreening] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadOverview = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, pbo] = await Promise.all([
        fetchResearchDiagnosticsOverview(),
        fetchResearchPboDiagnostics(),
      ]);
      setOverview(ov);
      setPboDetail(pbo);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  const runScreen = useCallback(async () => {
    setScreening(true);
    setError(null);
    try {
      const res = await fetchStatArbScreen();
      setStatArb(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setScreening(false);
    }
  }, []);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  const activePbo = pboDetail ?? overview?.pbo_summary ?? null;
  const fundingRuns = overview?.funding_diagnostics_runs ?? [];
  const alphaModels = overview?.non_frozen_ai_benchmark.return_alpha_models ?? [];
  const riskModels = overview?.non_frozen_ai_benchmark.risk_volatility_models ?? [];

  const tabs = (
    <div className="flex flex-wrap items-center gap-1.5" role="tablist" aria-label={t('researchDiagnostics.tabsLabel')}>
      <button
        type="button"
        role="tab"
        aria-selected={tab === 'pbo_funding'}
        className={`sf-btn sf-btn-sm ${tab === 'pbo_funding' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
        onClick={() => setTab('pbo_funding')}
      >
        {t('researchDiagnostics.tabPboFunding')}
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={tab === 'stat_arb'}
        className={`sf-btn sf-btn-sm ${tab === 'stat_arb' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
        onClick={() => setTab('stat_arb')}
      >
        {t('researchDiagnostics.tabStatArb')}
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={tab === 'benchmark'}
        className={`sf-btn sf-btn-sm ${tab === 'benchmark' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
        onClick={() => setTab('benchmark')}
      >
        {t('researchDiagnostics.tabBenchmark')}
      </button>
      <button
        type="button"
        onClick={() => void loadOverview()}
        disabled={loading}
        className="sf-btn sf-btn-sm sf-btn-secondary"
        title={t('researchDiagnostics.refreshTitle')}
      >
        <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
      </button>
    </div>
  );

  return (
    <Panel
      title={t('researchDiagnostics.title')}
      meta={t('researchDiagnostics.meta')}
      badge={<Tag tone="sim">EXPLORATORY</Tag>}
      actions={tabs}
      className="sf-tabs-inline min-w-0"
      marks
    >
      {error && (
        <div className="sf-notice mb-4" data-tone="down" role="alert">
          <span className="min-w-0 break-words">{t('researchDiagnostics.errorLine', { error })}</span>
        </div>
      )}

      {tab === 'pbo_funding' && (
        <div className="space-y-5">
          <Readout label={t('researchDiagnostics.pbo.railLabel')}>
            <ReadoutItem
              lead
              label="CSCV PBO"
              value={activePbo?.status === 'EVALUATED' ? fmtPct(activePbo.pbo, 1) : NO_DATA}
              tone={activePbo?.status === 'EVALUATED' ? undefined : 'muted'}
              note={activePbo ? t('researchDiagnostics.pbo.pboNote', { status: activePbo.status, n: activePbo.n_configs }) : NO_DATA}
            />
            <ReadoutItem
              label={t('researchDiagnostics.pbo.alignedPeriods')}
              value={activePbo?.aligned_periods ? activePbo.aligned_periods : NO_DATA}
              tone={activePbo?.aligned_periods ? undefined : 'muted'}
              note={t('researchDiagnostics.pbo.blocksNote', { n: activePbo?.n_blocks ?? NO_DATA })}
            />
            <ReadoutItem
              label={t('researchDiagnostics.pbo.scannedRuns')}
              value={overview ? `${overview.completed_runs_scanned} / ${fundingRuns.length}` : NO_DATA}
              tone={overview ? undefined : 'muted'}
              note={overview?.capabilities.cpcv_available ? t('researchDiagnostics.pbo.cpcvReady') : NO_DATA}
            />
          </Readout>

          <div className="flex flex-wrap items-center gap-2 text-[13px] text-ink-3">
            <span>{t('researchDiagnostics.pbo.statusLabel')}</span>
            <Tag tone={pboTone(activePbo)}>{activePbo?.status ?? NO_DATA}</Tag>
            {activePbo?.reason && <code className="font-code text-[12px] text-ink-4">{activePbo.reason}</code>}
          </div>

          {fundingRuns.length === 0 ? (
            <p className="sf-empty text-left">{t('researchDiagnostics.pbo.emptyFunding')}</p>
          ) : (
            <div className="overflow-x-auto border-t border-line pt-3">
              <table className="w-full text-left border-collapse text-[13px]">
                <thead>
                  <tr className="border-b border-line text-ink-4 font-code text-[12px]">
                    <th className="py-2 pr-3 font-normal">{t('researchDiagnostics.pbo.colRecord')}</th>
                    <th className="py-2 pr-3 font-normal">{t('researchDiagnostics.pbo.colFundingStatus')}</th>
                    <th className="py-2 pr-3 font-normal">{t('researchDiagnostics.pbo.colCoverage')}</th>
                    <th className="py-2 pr-3 font-normal">{t('researchDiagnostics.pbo.colFallbackZero')}</th>
                    <th className="py-2 pr-3 font-normal">{t('researchDiagnostics.pbo.colIntervals')}</th>
                    <th className="py-2 font-normal">quality_report_hash</th>
                  </tr>
                </thead>
                <tbody>
                  {fundingRuns.map(row => (
                    <tr key={row.record_id} className="border-b border-line/60 text-ink-2">
                      <td className="py-2 pr-3 font-code text-[12px]">{row.record_id}</td>
                      <td className="py-2 pr-3">
                        <Tag tone={fundingTone(row.status)}>{row.status ?? NO_DATA}</Tag>
                      </td>
                      <td className="py-2 pr-3 font-code tabular-nums">{fmtPct(row.coverage_ratio, 1)}</td>
                      <td className="py-2 pr-3">
                        <Tag tone={row.has_silent_zero_fallback ? 'warn' : 'neutral'}>
                          {row.has_silent_zero_fallback == null
                            ? NO_DATA
                            : row.has_silent_zero_fallback
                              ? 'YES'
                              : 'NO'}
                        </Tag>
                      </td>
                      <td className="py-2 pr-3 font-code text-[12px]">
                        {row.observed_intervals_hours.length > 0 ? row.observed_intervals_hours.join(', ') : NO_DATA}
                      </td>
                      <td className="py-2 font-code text-[12px] text-ink-4">
                        {row.quality_report_hash ? shortHash(row.quality_report_hash) : NO_DATA}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {tab === 'stat_arb' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="text-[13px] text-ink-3">
              {t('researchDiagnostics.statArb.descPrefix')}{' '}
              <code className="font-code text-[12px]">perp_daily.db</code>{' '}
              {t('researchDiagnostics.statArb.descMid')}{' '}
              <code className="font-code text-[12px]">
                {overview?.capabilities.stat_arb_portfolio_engine ?? 'stat_arb_portfolio/1'}
              </code>
              {t('researchDiagnostics.statArb.descSuffix')}
            </div>
            <button
              type="button"
              onClick={() => void runScreen()}
              disabled={screening}
              className="sf-btn sf-btn-sm sf-btn-action"
            >
              {screening ? t('researchDiagnostics.statArb.running') : t('researchDiagnostics.statArb.runAction')}
            </button>
          </div>

          {statArb && (
            <Readout label={t('researchDiagnostics.statArb.railLabel')}>
              <ReadoutItem lead label={t('researchDiagnostics.statArb.status')} value={statArb.status} />
              <ReadoutItem label={t('researchDiagnostics.statArb.symbolsScanned')} value={statArb.symbols_scanned} />
              <ReadoutItem label={t('researchDiagnostics.statArb.candidatesCount')} value={statArb.candidates.length} />
            </Readout>
          )}

          {!statArb ? (
            <p className="sf-empty text-left">{t('researchDiagnostics.statArb.promptEmpty')}</p>
          ) : statArb.candidates.length === 0 ? (
            <p className="sf-empty text-left">
              {t('researchDiagnostics.statArb.noCandidatesPrefix')}{' '}
              <code className="font-code text-[12px]">{statArb.status}</code>
              {t('researchDiagnostics.statArb.noCandidatesSuffix')}
            </p>
          ) : (
            <div className="overflow-x-auto border-t border-line pt-3">
              <table className="w-full text-left border-collapse text-[13px]">
                <thead>
                  <tr className="border-b border-line text-ink-4 font-code text-[12px]">
                    <th className="py-2 pr-3 font-normal">{t('researchDiagnostics.statArb.colPair')}</th>
                    <th className="py-2 pr-3 font-normal">OLS beta</th>
                    <th className="py-2 pr-3 font-normal">{t('researchDiagnostics.statArb.colAdf')}</th>
                    <th className="py-2 pr-3 font-normal">{t('researchDiagnostics.statArb.colHalfLife')}</th>
                    <th className="py-2 pr-3 font-normal">KPSS</th>
                    <th className="py-2 font-normal">{t('researchDiagnostics.statArb.colRolling')}</th>
                  </tr>
                </thead>
                <tbody>
                  {statArb.candidates.map(c => (
                    <tr key={c.pair_id} className="border-b border-line/60 text-ink-2">
                      <td className="py-2 pr-3 font-code text-[12px]">{c.pair_id}</td>
                      <td className="py-2 pr-3 font-code tabular-nums">{fmtNum(c.hedge_ratio, 3)}</td>
                      <td className="py-2 pr-3 font-code tabular-nums">{fmtNum(c.adf_statistic, 3)}</td>
                      <td className="py-2 pr-3 font-code tabular-nums">{fmtNum(c.half_life, 2)}</td>
                      <td className="py-2 pr-3">
                        <Tag tone={c.kpss_stationary_5pct ? 'up' : 'warn'}>
                          {c.kpss_stationary_5pct ? 'STATIONARY' : 'REJECTED'}
                        </Tag>
                      </td>
                      <td className="py-2">
                        <Tag tone={c.rolling_status === 'STABLE' ? 'up' : 'warn'}>
                          {c.rolling_status ?? NO_DATA}
                        </Tag>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {tab === 'benchmark' && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-2 text-[13px] text-ink-3">
            <span>{t('researchDiagnostics.benchmark.freezePolicyLabel')}</span>
            <Tag tone="tide">{overview?.freeze_policy ?? 'FREEZE-2026-11-05'}</Tag>
            <span>{t('researchDiagnostics.benchmark.allowedFamiliesLabel')}</span>
            <code className="font-code text-[12px] text-ink-2">
              {(overview?.capabilities.non_frozen_ai_families ?? ['weekly_ml_factor', 'deep_sequence_torch', 'har_rv_volatility']).join(' · ')}
            </code>
          </div>

          <div className="border-t border-line pt-3">
            <h4 className="text-[14px] font-medium text-ink mb-2">{t('researchDiagnostics.benchmark.alphaHeading')}</h4>
            {alphaModels.length === 0 ? (
              <p className="sf-empty text-left">{t('researchDiagnostics.benchmark.alphaEmpty')}</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-[13px]">
                  <thead>
                    <tr className="border-b border-line text-ink-4 font-code text-[12px]">
                      <th className="py-2 pr-3 font-normal">{t('researchDiagnostics.benchmark.colModel')}</th>
                      <th className="py-2 pr-3 font-normal">{t('researchDiagnostics.benchmark.colFamily')}</th>
                      <th className="py-2 pr-3 font-normal">Rank IC</th>
                      <th className="py-2 pr-3 font-normal">{t('researchDiagnostics.benchmark.colSharpe')}</th>
                      <th className="py-2 pr-3 font-normal">{t('researchDiagnostics.benchmark.colTotalReturn')}</th>
                      <th className="py-2 pr-3 font-normal">DSR</th>
                      <th className="py-2 font-normal">{t('researchDiagnostics.benchmark.colBeatsNaive')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {alphaModels.map(m => (
                      <tr key={`${m.family}:${m.record_id ?? m.model_label}`} className="border-b border-line/60 text-ink-2">
                        <td className="py-2 pr-3">{m.model_label}</td>
                        <td className="py-2 pr-3 font-code text-[12px]">{m.family}</td>
                        <td className="py-2 pr-3 font-code tabular-nums">{fmtNum(m.rank_ic, 4)}</td>
                        <td className="py-2 pr-3 font-code tabular-nums">{fmtNum(m.sharpe_annualized, 3)}</td>
                        <td className="py-2 pr-3 font-code tabular-nums">{fmtPct(m.total_return, 2)}</td>
                        <td className="py-2 pr-3">
                          <Tag tone={m.dsr_evaluated ? 'up' : 'neutral'}>{m.dsr_evaluated ? 'EVALUATED' : 'NOT_RUN'}</Tag>
                        </td>
                        <td className="py-2">
                          <Tag tone={m.beats_naive_baseline === true ? 'up' : m.beats_naive_baseline === false ? 'warn' : 'neutral'}>
                            {m.beats_naive_baseline == null ? NO_DATA : m.beats_naive_baseline ? 'YES' : 'NO'}
                          </Tag>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="border-t border-line pt-3">
            <h4 className="text-[14px] font-medium text-ink mb-2">{t('researchDiagnostics.benchmark.riskHeading')}</h4>
            {riskModels.length === 0 ? (
              <p className="sf-empty text-left">{t('researchDiagnostics.benchmark.riskEmpty')}</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-[13px]">
                  <thead>
                    <tr className="border-b border-line text-ink-4 font-code text-[12px]">
                      <th className="py-2 pr-3 font-normal">{t('researchDiagnostics.benchmark.colModel')}</th>
                      <th className="py-2 pr-3 font-normal">{t('researchDiagnostics.benchmark.colOosPeriods')}</th>
                      <th className="py-2 pr-3 font-normal">QLIKE (HAR)</th>
                      <th className="py-2 pr-3 font-normal">QLIKE (Naive)</th>
                      <th className="py-2 pr-3 font-normal">{t('researchDiagnostics.benchmark.colDmStat')}</th>
                      <th className="py-2 font-normal">{t('researchDiagnostics.benchmark.colTimeHygiene')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {riskModels.map(m => (
                      <tr key={`${m.family}:${m.record_id ?? m.model_label}`} className="border-b border-line/60 text-ink-2">
                        <td className="py-2 pr-3">{m.model_label}</td>
                        <td className="py-2 pr-3 font-code tabular-nums">{m.oos_periods}</td>
                        <td className="py-2 pr-3 font-code tabular-nums">{fmtNum(m.qlike_har, 4)}</td>
                        <td className="py-2 pr-3 font-code tabular-nums">{fmtNum(m.qlike_naive, 4)}</td>
                        <td className="py-2 pr-3 font-code tabular-nums">{fmtNum(m.dm_qlike_har_vs_naive, 3)}</td>
                        <td className="py-2">
                          <Tag tone={m.time_hygiene_valid ? 'up' : 'warn'}>
                            {m.time_hygiene_valid == null ? NO_DATA : m.time_hygiene_valid ? 'VALID' : 'VIOLATION'}
                          </Tag>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </Panel>
  );
};
