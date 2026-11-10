import React from 'react';
import { AlertTriangle, ArrowRight, RotateCcw } from 'lucide-react';

import { useResearchFlow } from '../hooks/useResearchFlow';
import { chainGaps, strategyLineage, summarizeFlow, type EnvLadder, type GapId } from '../utils/researchFlow';
import { verdictLabel } from '../utils/experimental';
import { useI18n, type MessageKey } from '../i18n';
import { CliCommand } from './ui/CliCommand';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag, type TagTone } from './ui/Tag';

// 研究流水线（#/research/pipeline）：从发现机会到签字范围内运行的策略，一屏读完整条链。只读；
// 每段的数字来自该段已有的接口，读不到显示 "--"。链接只跳到已有页面，命令行由所有者自己运行。

const VERDICT_TONE: Record<string, TagTone> = { PROMOTABLE: 'up', OBSERVING: 'neutral', DEMOTE: 'warn', STOPPED: 'down' };
const day = (iso: string | null | undefined) => (iso ? iso.slice(0, 10) : null);

/** A route inside the app (the hash router). */
const Go: React.FC<{ to: string; children: React.ReactNode }> = ({ to, children }) => (
  <a href={to} className="inline-flex items-center gap-1 text-tide hover:underline whitespace-nowrap">
    <span>{children}</span>
    <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
  </a>
);

const EnvCell: React.FC<{ e: EnvLadder | undefined }> = ({ e }) => {
  const { t } = useI18n();
  if (!e) return <span className="text-ink-4">{t('flow.lineage.notDeclared')}</span>;
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="text-ink-2">{e.tier === null ? '--' : t('flow.lineage.tier', { n: e.tier })}</span>
      {!e.active ? (
        <Tag>{t('flow.lineage.from', { date: e.activeFrom })}</Tag>
      ) : e.verdict ? (
        <Tag tone={e.stopped ? 'down' : VERDICT_TONE[e.verdict] ?? 'neutral'}>{verdictLabel(e.verdict)}</Tag>
      ) : null}
    </div>
  );
};

export const ResearchPipelineView: React.FC = () => {
  const { t } = useI18n();
  const flow = useResearchFlow();
  const f = summarizeFlow(flow.inputs);
  const lineage = strategyLineage(flow.inputs);
  const gaps = chainGaps(flow.inputs);
  const ledgerMix = f.registered.ledger ? Object.entries(f.registered.ledger).map(([k, n]) => `${k} ${n}`).join(' · ') : null;
  const waiting = f.registered.units ? f.registered.units.filter(u => u.state === 'WAITING').length : null;
  const pending = f.candidates.pending === null && f.candidates.draftsPending === null
    ? null
    : (f.candidates.pending ?? 0) + (f.candidates.draftsPending ?? 0);

  const gapLive = (id: GapId, live: string | null): string | null => {
    if (live === null) return null;
    if (id === 'decayPairs') return t('flow.gaps.decayPairs.live', { n: live });
    if (id === 'directionModels') return t('flow.gaps.directionModels.live', { v: live });
    if (id === 'productionChain') return t('flow.gaps.productionChain.live', { n: live });
    return live;
  };

  const stages: { id: string; now: string; source: string[]; next: React.ReactNode }[] = [
    {
      id: 'discovery',
      now: t('flow.stages.discovery.now', {
        at: day(f.discovery.weeklyRanAt),
        outcome: f.discovery.weeklyOutcome,
        screened: f.discovery.weeklyScreened,
        passed: f.discovery.weeklyPassed,
        trials: f.discovery.trials,
        pool: f.discovery.researchPool,
        index: f.discovery.tradingPool,
        papers: f.discovery.papers,
        verified: f.discovery.claimsVerified,
      }),
      source: [t('flow.stageSource.screening'), t('flow.stageSource.literature')],
      next: (
        <div className="space-y-1">
          <Go to="#/research/screening">{t('flow.stages.discovery.next')}</Go>
          <div><Go to="#/research/literature">{t('flow.stages.discovery.next2')}</Go></div>
        </div>
      ),
    },
    {
      id: 'candidates',
      now: t('flow.stages.candidates.now', { candidates: f.candidates.pending, drafts: f.candidates.draftsPending }),
      source: [t('flow.stageSource.screening'), t('flow.stageSource.drafts')],
      next: (
        <div className="space-y-1.5 min-w-[16rem]">
          <Go to="#/research/screening">{t('flow.stages.candidates.next')}</Go>
          <CliCommand command={t('flow.stages.candidates.cli')} />
        </div>
      ),
    },
    {
      id: 'registered',
      now: t('flow.stages.registered.now', {
        total: f.registered.ledgerTotal,
        mix: ledgerMix,
        units: f.registered.units?.length ?? null,
        waiting,
      }),
      source: [t('flow.stageSource.ledger'), t('flow.stageSource.screening')],
      next: <Go to="#/research/evidence">{t('flow.stages.registered.next')}</Go>,
    },
    {
      id: 'confirmatory',
      now: t('flow.stages.confirmatory.now', {
        counted: f.confirmatory.counted,
        notCounted: f.confirmatory.notCounted,
        holdout: f.confirmatory.withHoldout,
      }),
      source: [t('flow.stageSource.tests')],
      next: <Go to="#/research/evidence">{t('flow.stages.confirmatory.next')}</Go>,
    },
    {
      id: 'certification',
      now: t('flow.stages.certification.now', { certified: f.certification.certified, decisions: f.certification.decisions }),
      source: [t('flow.stageSource.certification')],
      next: <Go to="#/models/channels">{t('flow.stages.certification.next')}</Go>,
    },
    {
      id: 'incubation',
      now: t('flow.stages.incubation.now', { declared: f.incubation.declared, inForce: f.incubation.inForce }),
      source: [t('flow.stageSource.strategies')],
      next: <Go to="#/models/strategies">{t('flow.stages.incubation.next')}</Go>,
    },
    {
      id: 'feedback',
      now: t('flow.stages.feedback.now', {
        killed: f.feedback.killed,
        exhausted: f.feedback.exhaustedSources,
        decay: f.feedback.decayTracked,
      }),
      source: [t('flow.stageSource.knowledge')],
      next: (
        <div className="space-y-1">
          <Go to="#/research/lifecycle">{t('flow.stages.feedback.next')}</Go>
          <div><Go to="#/research/attribution">{t('flow.stages.feedback.next2')}</Go></div>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-7">
      <ScreenHead
        title={t('flow.title')}
        lede={t('flow.lede')}
        actions={
          <button type="button" onClick={() => void flow.refresh()} disabled={flow.loading} className="sf-btn sf-btn-secondary">
            <RotateCcw className={`w-3.5 h-3.5 ${flow.loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
            <span>{flow.loading ? t('flow.refreshing') : t('flow.refresh')}</span>
          </button>
        }
      >
        {flow.failures.length > 0 && (
          <div className="sf-notice" data-tone="warn" role="status">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
            <span className="break-all min-w-0">{t('flow.failures', { n: flow.failures.length, list: flow.failures.join(' · ') })}</span>
          </div>
        )}
        <Readout label={t('flow.title')}>
          <ReadoutItem
            lead
            label={t('flow.rail.inForce')}
            value={f.incubation.inForce ?? '--'}
            tone={f.incubation.inForce === null ? 'muted' : undefined}
            note={f.incubation.declared !== null ? t('flow.rail.inForceNote', { declared: f.incubation.declared }) : undefined}
          />
          <ReadoutItem
            label={t('flow.rail.certified')}
            value={f.certification.certified ?? '--'}
            tone={f.certification.certified === null ? 'muted' : undefined}
            note={t('flow.rail.certifiedNote')}
          />
          <ReadoutItem
            label={t('flow.rail.tests')}
            value={f.confirmatory.counted ?? '--'}
            tone={f.confirmatory.counted === null ? 'muted' : undefined}
            note={t('flow.rail.testsNote')}
          />
          <ReadoutItem
            label={t('flow.rail.pending')}
            value={pending ?? '--'}
            tone={pending === null ? 'muted' : pending > 0 ? 'warn' : undefined}
            note={t('flow.rail.pendingNote', { candidates: f.candidates.pending, drafts: f.candidates.draftsPending })}
          />
          <ReadoutItem
            label={t('flow.rail.weekly')}
            value={day(f.discovery.weeklyRanAt) ?? '--'}
            tone={f.discovery.weeklyRanAt ? undefined : 'muted'}
            note={f.discovery.weeklyOutcome ? <code className="font-code">{f.discovery.weeklyOutcome}</code> : undefined}
          />
        </Readout>
      </ScreenHead>

      <Panel title={t('flow.stages.title')} meta={t('flow.stages.meta')}>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('flow.stages.col.stage')}</th>
                <th>{t('flow.stages.col.now')}</th>
                <th>{t('flow.stages.col.source')}</th>
                <th>{t('flow.stages.col.next')}</th>
              </tr>
            </thead>
            <tbody className="align-top">
              {stages.map((s, i) => (
                <tr key={s.id}>
                  <td className="whitespace-nowrap font-semibold text-ink">
                    <span className="text-ink-4 tabular-nums mr-1.5">{i + 1}</span>
                    {t(`flow.stages.${s.id}.name` as MessageKey)}
                  </td>
                  <td className="text-[13px] text-ink-2 min-w-[22rem] max-w-[48rem] whitespace-normal leading-relaxed">{s.now}</td>
                  <td className="font-code text-[12px] text-ink-4 whitespace-nowrap">
                    {s.source.map(src => (
                      <div key={src}>{src}</div>
                    ))}
                  </td>
                  <td className="text-[13px]">{s.next}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel title={t('flow.lineage.title')} meta={t('flow.lineage.meta')}>
        {lineage.length === 0 ? (
          <p className="sf-empty text-left">{t('flow.lineage.empty')}</p>
        ) : (
          <div className="sf-table-scroll">
            <table className="sf-table">
              <thead>
                <tr>
                  <th>{t('flow.lineage.col.strategy')}</th>
                  <th>{t('flow.lineage.col.rule')}</th>
                  <th>{t('flow.lineage.col.kind')}</th>
                  <th>{t('flow.lineage.col.basis')}</th>
                  <th>{t('flow.lineage.col.mainnet')}</th>
                  <th>{t('flow.lineage.col.demo')}</th>
                </tr>
              </thead>
              <tbody className="align-top">
                {lineage.map(row => (
                  <tr key={row.id}>
                    <td className="font-semibold text-ink">{row.id}</td>
                    <td className="font-code text-[13px] text-ink-2 whitespace-nowrap">{row.rule}</td>
                    <td className="text-[13px] text-ink-3 whitespace-nowrap">
                      {row.kind === 'weekly_book' || row.kind === 'event' ? t(`flow.lineage.kind.${row.kind}` as MessageKey) : '--'}
                    </td>
                    <td className="text-[13px] text-ink-2 min-w-[18rem] max-w-[34rem] whitespace-normal space-y-0.5">
                      {row.unit && (
                        <div>{t('flow.lineage.unit', { state: row.unit.state, progress: row.unit.progress, required: row.unit.required })}</div>
                      )}
                      {row.test && <div>{t('flow.lineage.test', { verdict: row.test.verdict })}</div>}
                      {row.evidence && (
                        <div className="text-ink-4 [overflow-wrap:anywhere]">
                          {t('flow.lineage.evidence')}
                          <code className="font-code text-[12px]">{row.evidence}</code>
                        </div>
                      )}
                      {!row.unit && !row.test && !row.evidence && <span className="text-ink-4">{t('flow.lineage.none')}</span>}
                    </td>
                    <td className="text-[13px] whitespace-nowrap">
                      <EnvCell e={row.envs.find(e => e.env === 'mainnet')} />
                    </td>
                    <td className="text-[13px] whitespace-nowrap">
                      <EnvCell e={row.envs.find(e => e.env === 'demo')} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <Panel title={t('flow.gaps.title')} meta={t('flow.gaps.meta')}>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('flow.gaps.col.link')}</th>
                <th>{t('flow.gaps.col.live')}</th>
                <th>{t('flow.gaps.col.note')}</th>
              </tr>
            </thead>
            <tbody className="align-top">
              {gaps.map(g => {
                const live = gapLive(g.id, g.live);
                return (
                  <tr key={g.id}>
                    <td className="font-semibold text-ink min-w-[12rem] whitespace-normal">{t(`flow.gaps.${g.id}.name` as MessageKey)}</td>
                    <td className="text-[13px] min-w-[10rem] max-w-[22rem] whitespace-normal [overflow-wrap:anywhere]">
                      {live === null ? <span className="text-ink-4">--</span> : <span className="font-code text-[12px] text-ink-2">{live}</span>}
                    </td>
                    <td className="text-[13px] text-ink-3 min-w-[20rem] max-w-[44rem] whitespace-normal">{t(`flow.gaps.${g.id}.note` as MessageKey)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
};
