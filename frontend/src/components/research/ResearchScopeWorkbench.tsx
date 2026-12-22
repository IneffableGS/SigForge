import React, { useEffect, useState } from 'react';
import { ArrowUpRight } from 'lucide-react';

import minutes from '../../../../docs/audits/2026-12-19-cs-mapt-minutes.json';
import coverage from '../../../../docs/audits/2026-12-19-cs-mapt-settlements.json';
import { per_symbol as restored } from '../../../../docs/audits/2026-12-20-cs-mapt-data.json';
import { evaluation } from '../../../../docs/audits/2026-12-21-cs-mapt-fold-coverage.json';
import { useI18n, type MessageKey } from '../../i18n';
import { apiFetch } from '../../utils/api';
import { loadGuidedWorkflow, subscribeGuidedWorkflow } from '../../utils/guidedWorkflow';
import {
  candidateIds, defaultResearchView, normalizeWorkbenchStrategyId, profile, ResearchViewContext, resolveResearchScope, type ResearchView,
} from '../../utils/researchScope';
import { formatRoute } from '../../utils/routes';
import { Panel } from '../ui/Panel';
import { Tag } from '../ui/Tag';
import { CsMaptStrategyHub } from './cs-mapt/CsMaptStrategyHub';
import { CsMaptStrategyWorkbench } from './cs-mapt/CsMaptStrategyWorkbench';

const labels: Record<string, [MessageKey, MessageKey]> = {
  'CS-MAPT-EVT': ['app.scope.portfolio', 'app.scope.portfolioDetail'],
  'CS-MAPT-CS': ['app.scope.crossSection', 'app.scope.crossSectionDetail'],
  'CS-MAPT-INTRA': ['app.scope.intraday', 'app.scope.intradayDetail'],
};

export function ResearchScopeLink() {
  const { t } = useI18n();
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 px-[var(--space-section)] text-[13px] text-ink-3">
      <span>{t('app.scope.linkNote')}</span>
      <a className="sf-btn sf-btn-secondary sf-btn-sm" href={formatRoute({ tab: 'models', sub: 'backtests', item: profile.evidence_ref.research_id })}>
        {t('app.scope.link')} <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
      </a>
    </div>
  );
}

type FirstPairStatus = {
  experiment_id: string;
  status: string;
  approval: string;
  run_status: string;
  trials_consumed: number;
  unbound: string[];
};

type PairRun = {
  record_id: string;
  state: string;
  summary?: { contrasts?: Record<string, { net_pnl: number }> };
};

type CsMaptReadiness = {
  formal_bindings_signed: number;
  formal_bindings_total: number;
  engineering_ready_bindings: string[];
  external_evidence_blocked_bindings: string[];
  owner_gate_bindings: string[];
  modes: Record<string, {
    status: string;
    result_label: string;
    trials_consumed: number;
    proposal?: {
      experiment_id: string;
      canonical_spec_sha256: string;
      factors: string[];
    } | null;
  }>;
};

type L1Run = {
  record_id: string;
  state: string;
  spec_sha256?: string;
};

function FirstPairPanel() {
  const { t } = useI18n();
  const [state, setState] = useState<FirstPairStatus | 'unavailable' | null>(null);
  const [runs, setRuns] = useState<PairRun[] | null>(null);
  const [readiness, setReadiness] = useState<CsMaptReadiness | null>(null);
  const [l1Runs, setL1Runs] = useState<L1Run[] | null>(null);
  useEffect(() => {
    const request = new AbortController();
    void apiFetch('/api/research/cs-mapt/first-pair', { signal: request.signal })
      .then(async response => {
        if (!response.ok) throw new Error(String(response.status));
        const payload = await response.json() as FirstPairStatus;
        if (typeof payload.status !== 'string' || !Array.isArray(payload.unbound)) {
          throw new Error('Invalid pair status');
        }
        if (!request.signal.aborted) setState(payload);
      })
      .catch(() => { if (!request.signal.aborted) setState('unavailable'); });
    void apiFetch('/api/research/cs-mapt/pairs', { signal: request.signal })
      .then(async response => {
        if (!response.ok) return;
        const value = await response.json() as { records: PairRun[] };
        if (!request.signal.aborted && Array.isArray(value.records)) setRuns(value.records);
      })
      .catch(() => {});
    void apiFetch('/api/research/cs-mapt/readiness', { signal: request.signal })
      .then(async response => {
        if (!response.ok) return;
        const value = await response.json() as CsMaptReadiness;
        if (!request.signal.aborted && value && typeof value.formal_bindings_total === 'number') {
          setReadiness(value);
        }
      })
      .catch(() => {});
    void apiFetch('/api/research/cs-mapt/l1', { signal: request.signal })
      .then(async response => {
        if (!response.ok) return;
        const value = await response.json() as { records: L1Run[] };
        if (!request.signal.aborted && Array.isArray(value.records)) setL1Runs(value.records);
      })
      .catch(() => {});
    return () => request.abort();
  }, []);

  const l1Proposal = readiness?.modes?.L1?.proposal;

  return (
    <Panel title={t('app.scope.firstPair')}>
      {state === null && <p role="status">{t('common.status.loading')}</p>}
      {state === 'unavailable' && <p role="status">{t('app.scope.pairUnavailable')}</p>}
      {state && state !== 'unavailable' && (
        <dl className="grid grid-cols-2 gap-3 text-[13px]">
          <dt>{t('app.scope.reference')}</dt><dd>{state.experiment_id}</dd>
          <dt>{t('app.scope.backtest')}</dt><dd>{runs?.[0]?.state ?? state.run_status}</dd>
          <dt>{t('app.scope.pairApproval')}</dt><dd>{state.approval}</dd>
          <dt>{t('app.scope.pairTrials')}</dt><dd>{state.trials_consumed}</dd>
          <dt>{t('app.scope.pairUnbound')}</dt><dd>{state.unbound.length}</dd>
        </dl>
      )}
      {readiness && (
        <div className="sf-well mt-3 space-y-2 text-[13px]">
          <p className="font-semibold text-ink">{t('app.scope.modesTitle')}</p>
          <div className="flex flex-wrap gap-2">
            {(['L1', 'L2', 'L3'] as const).map(m => (
              <Tag key={m} tone={m === 'L1' ? 'sim' : 'warn'}>
                {m}: {readiness.modes[m]?.status ?? 'UNKNOWN'}
              </Tag>
            ))}
          </div>
          <dl className="grid grid-cols-2 gap-2 text-[12px] sm:grid-cols-4">
            <div><dt className="text-ink-3">{t('app.scope.bindingsSigned')}</dt><dd className="font-code">{readiness.formal_bindings_signed}/{readiness.formal_bindings_total}</dd></div>
            <div><dt className="text-ink-3">{t('app.scope.bindingsEngReady')}</dt><dd className="font-code">{readiness.engineering_ready_bindings.length}</dd></div>
            <div><dt className="text-ink-3">{t('app.scope.bindingsExtBlocked')}</dt><dd className="font-code">{readiness.external_evidence_blocked_bindings.length}</dd></div>
            <div><dt className="text-ink-3">{t('app.scope.bindingsOwnerGate')}</dt><dd className="font-code">{readiness.owner_gate_bindings.length}</dd></div>
          </dl>
          {l1Proposal && (
            <dl className="grid grid-cols-1 gap-1 text-[12px] sm:grid-cols-2">
              <div><dt className="text-ink-3">{t('app.scope.l1Contract')}</dt><dd className="font-code">{l1Proposal.experiment_id} · {l1Proposal.canonical_spec_sha256.slice(0, 12)}</dd></div>
              <div><dt className="text-ink-3">{t('app.scope.l1Factors')}</dt><dd className="font-code">{l1Proposal.factors.join(', ')}</dd></div>
            </dl>
          )}
          <div className="text-[12px] text-ink-2">
            <span className="text-ink-3">{t('app.scope.l1Runs')}: </span>
            {l1Runs && l1Runs.length > 0 ? l1Runs.map(run => (
              <a key={run.record_id} className="mr-2 font-code underline" href={'/api/research/cs-mapt/l1/' + encodeURIComponent(run.record_id)}>
                {run.record_id} ({run.state})
              </a>
            )) : t('app.scope.l1NoRuns')}
          </div>
        </div>
      )}
      {runs?.map(run => (
        <div key={run.record_id} className="mt-3 text-[13px]">
          <a href={'/api/research/cs-mapt/pairs/' + encodeURIComponent(run.record_id)}>{run.record_id}</a>{' · '}{run.state}
          {Object.entries(run.summary?.contrasts ?? {}).map(([delay, contrast]) => (
            <p key={delay}>{t('app.scope.pairContrast', { delay, value: contrast.net_pnl.toFixed(2) })}</p>
          ))}
        </div>
      ))}
    </Panel>
  );
}

function MinuteQuality() {
  const { t } = useI18n();
  const symbols = Object.entries(minutes.symbols);
  const taker = symbols.filter(([, row]) => row.invalid_taker === 0 && row.missing_minutes === 0);
  const [from, until] = minutes.window_utc;
  return (
    <Panel title={t('app.scope.minutes')} badge={<Tag tone="warn">{minutes.execution}</Tag>}
      meta={`${t('app.scope.offline')} · 2026-12-19 UTC · [${from}, ${until})`}>
      <dl className="grid grid-cols-2 gap-4 text-[13px] sm:grid-cols-4">
        {([
          ['app.scope.observed', minutes.totals.observed],
          ['app.scope.usable', minutes.totals.usable_minutes],
          ['app.scope.zeroVolume', minutes.totals.zero_volume],
          ['app.scope.noTaker', minutes.totals.missing_taker],
        ] as const).map(([key, value]) => (
          <div key={key}>
            <dt className="text-ink-3">{t(key)}</dt>
            <dd className="mt-1 font-code text-ink">{value}</dd>
          </div>
        ))}
      </dl>
      <details className="mt-4 text-[13px]">
        <summary className="cursor-pointer text-ink">{t('app.scope.bucketDetails')}</summary>
        <dl className="my-3 flex flex-wrap gap-x-6 gap-y-2 font-code">
          {Object.entries(minutes.complete_buckets).map(([period, count]) => (
            <div className="flex gap-2" key={period}><dt className="text-ink-3">{period}</dt><dd>{count}</dd></div>
          ))}
        </dl>
        <p className="text-ink-3">{t('app.scope.excluded')}</p>
        <ul className="mt-1 font-code text-ink-2">
          {symbols.map(([symbol, row]) => row.first_excluded_open_ms.map(ms => (
            <li key={`${symbol}-${ms}`} className="flex flex-wrap items-center gap-x-3">
              <span className="min-w-24">{symbol}</span>
              <time dateTime={new Date(ms).toISOString()}>{new Date(ms).toISOString().slice(0, 16).replace('T', ' ')} UTC</time>
            </li>
          )))}
        </ul>
        <p className="mt-3 text-ink-2">
          {t('app.scope.completeTaker')} · {taker.length} / {symbols.length} · {taker.map(([symbol]) => symbol).join(', ')}
        </p>
      </details>
      <p className="mt-3 text-[13px] text-ink-2">{t('app.scope.minuteLimit')}</p>
      <p className="mt-2 font-code text-[12px] text-ink-3 [overflow-wrap:anywhere]">
        docs/audits/2026-12-19-cs-mapt-minutes.json · {minutes.metadata_sha256.slice(0, 12)}
      </p>
    </Panel>
  );
}

function FundingCoverage() {
  const { t } = useI18n();
  const gaps = Object.entries(coverage.symbols)
    .filter(([, row]) => row.missing_marks > 0)
    .sort(([a, x], [b, y]) => y.missing_marks - x.missing_marks || a.localeCompare(b));
  const [from, until] = coverage.window_utc;
  return (
    <Panel title={t('app.scope.coverage')} badge={<Tag tone="warn">{coverage.execution}</Tag>}
      meta={`${t('app.scope.offline')} · 2026-12-19 UTC · [${from}, ${until})`}>
      <dl className="grid grid-cols-2 gap-4 text-[13px] sm:grid-cols-4">
        {([
          ['app.scope.events', coverage.totals.rate_timestamps],
          ['app.scope.matched', coverage.totals.matching_marks],
          ['app.scope.missing', coverage.totals.missing_marks],
          ['app.scope.calendar', coverage.calendar],
        ] as const).map(([key, value]) => (
          <div key={key}>
            <dt className="text-ink-3">{t(key)}</dt>
            <dd className="mt-1 font-code text-ink [overflow-wrap:anywhere]">{value}</dd>
          </div>
        ))}
      </dl>
      <details className="mt-4 text-[13px]">
        <summary className="cursor-pointer text-ink">{t('app.scope.affected')} · {gaps.length} / {Object.keys(coverage.symbols).length}</summary>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left tabular-nums">
            <thead className="text-ink-3">
              <tr>
                <th scope="col">{t('app.scope.symbol')}</th><th scope="col">{t('app.scope.missing')}</th>
                <th scope="col">{t('app.scope.first')}</th><th scope="col">{t('app.scope.last')}</th>
              </tr>
            </thead>
            <tbody>
              {gaps.map(([symbol, row]) => (
                <tr key={symbol} className="whitespace-nowrap text-ink-2">
                  <th scope="row" className="py-2 pr-4 font-code font-normal">{symbol}</th>
                  <td className="pr-4">{row.missing_marks}</td>
                  <td className="pr-4">{row.first_missing_utc}</td><td>{row.last_missing_utc}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
      <p className="mt-3 text-[13px] text-ink-2">{t('app.scope.coverageLimit')}</p>
      <p className="mt-2 font-code text-[12px] text-ink-3 [overflow-wrap:anywhere]">
        docs/audits/2026-12-19-cs-mapt-settlements.json · {coverage.metadata_sha256.slice(0, 12)}
      </p>
    </Panel>
  );
}

const repair = {
  contracts: Object.keys(restored).length,
  taker: Object.values(restored).reduce((n, row) => n + row.taker_recovered, 0),
  settlements: Object.values(restored).reduce((n, row) => n + row.events_after, 0),
  days: evaluation.days,
  complete: evaluation.complete_roster_days,
};

function CandidateStatus({ item }: { item?: string }) {
  const { t } = useI18n();
  const { candidate_evidence: evidence, evidence_ref: ref } = profile;
  return (
    <Panel title={t('app.scope.candidates')} badge={<Tag tone="warn">{evidence.research}</Tag>}>
      <div className="sf-rows">
        {candidateIds.map(id => {
          const [name, detail] = labels[id];
          return (
            <details key={id} open={item === id} className="py-3 text-[14px]">
              <summary className="cursor-pointer text-ink">
                <span className="font-semibold">{t(name)}</span>{' '}
                <span className="ml-2 font-code text-[12px] text-ink-3">{id}</span>
              </summary>
              <p className="mt-2 max-w-[56em] text-ink-2">{t(detail)}</p>
            </details>
          );
        })}
      </div>
      <div className="sf-well mt-3 space-y-3 text-[13px]">
        <dl className="flex flex-wrap gap-x-6 gap-y-2">
          <div className="flex items-center gap-2">
            <dt>{t('app.scope.backtest')}</dt><dd><Tag tone="warn">{evidence.backtest}</Tag></dd>
          </div>
          <div className="flex items-center gap-2">
            <dt>{t('app.scope.qualification')}</dt><dd><Tag tone="sim">{evidence.qualification}</Tag></dd>
          </div>
        </dl>
        <p>{t('app.scope.recovered', repair)}</p>
        <p>{t('app.scope.blocked', repair)}</p>
      </div>
      <div className="mt-4 flex flex-wrap justify-between gap-2 text-[12px] text-ink-3 [overflow-wrap:anywhere]">
        <span>{t('app.scope.source')} · {profile.as_of_date_utc} UTC · config/research/cs_mapt_scope.json</span>
        <span>{t('app.scope.reference')} · {ref.path} · v{ref.revision} · {ref.stage}</span>
      </div>
    </Panel>
  );
}

function initialViewFromLocation(): ResearchView {
  if (typeof window !== 'undefined') {
    const hash = window.location.hash || '';
    const qIdx = hash.indexOf('?');
    if (qIdx >= 0) {
      const params = new URLSearchParams(hash.slice(qIdx + 1));
      if (params.get('view') === 'history') return 'history';
    }
  }
  return defaultResearchView;
}

export function ResearchScopeWorkbench({ item, onSelect, children }: React.PropsWithChildren<{
  item?: string;
  onSelect: (id: string | null) => void;
}>) {
  const { t } = useI18n();
  const [guided, setGuided] = useState(loadGuidedWorkflow);
  const [view, setView] = useState<ResearchView>(initialViewFromLocation);
  useEffect(() => subscribeGuidedWorkflow(next => {
    setGuided(next);
    setView(defaultResearchView);
  }), []);
  useEffect(() => {
    const onHash = () => {
      if (initialViewFromLocation() === 'history') setView('history');
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);
  const normalizedWbId = normalizeWorkbenchStrategyId(item);
  const selection = resolveResearchScope(item, guided, view);
  const overview = selection === 'overview';
  const workbench = selection === 'workbench' && normalizedWbId !== null;
  const history = selection === 'history';
  const showClassicChildren = !overview && !workbench;
  const [visited, setVisited] = useState(false);
  useEffect(() => {
    if (showClassicChildren) setVisited(true);
  }, [showClassicChildren]);
  const openHistory = () => {
    setView('history');
    onSelect(null);
  };
  const openOverview = () => {
    setView('core');
    onSelect(null);
  };
  const openStrategy = (strategyId: string) => {
    setView('core');
    onSelect(strategyId);
  };
  return (
    <>
      {overview && (
        <>
          <CsMaptStrategyHub
            onSelectStrategy={openStrategy}
            onOpenClassicToolbox={openHistory}
          />
          <details className="sf-panel border-t border-line">
            <summary className="cursor-pointer text-[13.5px] font-semibold text-ink-2">
              {t('csMaptWorkbench.hub.evidenceTitle')}
            </summary>
            <div className="mt-4 space-y-6">
              <CandidateStatus item={item} />
              <FirstPairPanel />
              <FundingCoverage />
              <MinuteQuality />
            </div>
          </details>
        </>
      )}
      {workbench && normalizedWbId && (
        <CsMaptStrategyWorkbench
          strategyId={normalizedWbId}
          onBack={openOverview}
        />
      )}
      {showClassicChildren && (
        <Panel
          title={t(history ? 'app.scope.history' : 'app.scope.retained')}
          meta={t(history ? 'app.scope.historyView' : 'app.scope.retainedView')}
          actions={
            <>
              {!history && <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={openHistory}>{t('app.scope.history')}</button>}
              <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={openOverview}>{t('app.scope.return')}</button>
            </>
          }
        >
          {history && (
            <p className="text-[13px] text-ink-2">
              <strong>{t('app.scope.controls')}</strong> · {profile.controls.join(' / ')} · {t('app.scope.controlsNote')}
            </p>
          )}
        </Panel>
      )}
      {/* Avoid starting a hidden import. Once opened, pause effects and retain drafts.
          The form owns its pending import so navigation remains usable while it loads. */}
      {(showClassicChildren || visited) && (
        <React.Activity mode={showClassicChildren ? 'visible' : 'hidden'}>
          <React.Suspense fallback={<p className="sf-empty" role="status">{t('common.status.loading')}</p>}>
            <ResearchViewContext.Provider value={history ? 'history' : 'core'}>
              {children}
            </ResearchViewContext.Provider>
          </React.Suspense>
        </React.Activity>
      )}
    </>
  );
}
