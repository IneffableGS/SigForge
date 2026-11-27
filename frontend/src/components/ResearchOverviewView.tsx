import React from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

import { useI18n, type MessageKey } from '../i18n';
import { useResearchWorkflow } from '../hooks/useResearchObjects';
import { isCapabilityId } from '../utils/hypothesisRecords';
import { NO_DATA, factorHref, isoMinute } from '../utils/researchObjects';
import type { ResearchWorkflow, StageId } from '../utils/researchObjects';
import {
  STAGE_ORDER,
  baseParams,
  feedbackParams,
  isGapId,
  overviewFigures,
  stageNowParams,
  waitingSummary,
} from '../utils/researchOverview';
import { Go } from './ui/Go';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag } from './ui/Tag';

// Research main line (#/research/overview): the live state of the six stages, the data they rest on, what goes
// back to the hypothesis stage, the two exits, what waits for the owner and what is not built. Read-only:
// GET /api/research/workflow. A number that cannot be read is "--".

const KNOWN_STAGES: readonly StageId[] = STAGE_ORDER;
const isKnownStage = (id: string): id is StageId => (KNOWN_STAGES as readonly string[]).includes(id);

/** Where each stage is worked on; the last stage has two places. */
const STAGE_GO: Record<StageId, { to: string; label: MessageKey }[]> = {
  hypothesis: [{ to: '#/research/validation', label: 'flow.stages.hypothesis.go' }],
  factor: [{ to: '#/research/factors', label: 'flow.stages.factor.go' }],
  evaluation: [{ to: '#/research/discovery', label: 'flow.stages.evaluation.go' }],
  model: [{ to: '#/research/experiments', label: 'flow.stages.model.go' }],
  strategy: [{ to: '#/models/backtests', label: 'flow.stages.strategy.go' }],
  validation: [
    { to: '#/research/validation', label: 'flow.stages.validation.go' },
    { to: '#/models/strategies', label: 'flow.stages.validation.go2' },
  ],
};

const nowText = (id: string, counts: ResearchWorkflow['stages'][number]['counts'] | undefined, t: ReturnType<typeof useI18n>['t']) =>
  isKnownStage(id) ? t(`flow.stages.${id}.now` as MessageKey, stageNowParams(id, counts)) : NO_DATA;

const RUN_PAGE: Record<string, string> = {
  strategy_spec: '#/models/backtests',
  intraday_spec: '#/models/backtests',
  model_experiment: '#/research/experiments',
  mining_run: '#/research/discovery',
};

export const ResearchOverviewView: React.FC<{}> = () => {
  const { t } = useI18n();
  const wf = useResearchWorkflow();
  const workflow = wf.data;
  const fig = overviewFigures(workflow);
  const waiting = waitingSummary(workflow);

  const reload = () => void wf.refresh();

  // One row per stage the backend sent; when the read failed, the six fixed stages with every figure "--".
  const stageRows: ResearchWorkflow['stages'] = workflow
    ? workflow.stages
    : STAGE_ORDER.map(id => ({ id, counts: {} as ResearchWorkflow['stages'][number]['counts'] }));

  return (
    <div className="space-y-6">
      <ScreenHead
        title={t('flow.title')}
        lede={t('flow.lede')}
        actions={
          <button type="button" onClick={reload} disabled={wf.loading} className="sf-btn sf-btn-secondary">
            <RefreshCw className={`w-3.5 h-3.5 ${wf.loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
            <span>{wf.loading ? t('common.research.reading') : t('common.research.reload')}</span>
          </button>
        }
      >
        {wf.error && (
          <div className="sf-notice" data-tone="down" role="alert">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
            <span className="break-all min-w-0">
              {t('flow.readFailed')} {t('common.research.readFailed', { error: wf.error })}
            </span>
          </div>
        )}
        <Readout label={t('flow.title')}>
          <ReadoutItem lead label={t('flow.rail.entries')} value={fig.entries ?? NO_DATA} note={t('flow.rail.entriesNote', { panel: fig.panelFactors })} />
          <ReadoutItem label={t('flow.rail.trials')} value={fig.trials ?? NO_DATA} note={t('flow.rail.trialsNote')} />
          <ReadoutItem
            label={t('flow.rail.units')}
            value={fig.unitsWaiting ?? NO_DATA}
            note={t('flow.rail.unitsNote', { at: workflow?.units_checked_utc ? isoMinute(workflow.units_checked_utc) : null })}
          />
          <ReadoutItem label={t('flow.rail.sleeves')} value={fig.sleeves ?? NO_DATA} note={t('flow.rail.sleevesNote')} />
          <ReadoutItem label={t('flow.rail.certified')} value={fig.certified ?? NO_DATA} note={t('flow.rail.certifiedNote', { n: fig.decisions })} />
        </Readout>
      </ScreenHead>

      <Panel title={t('flow.stages.title')} meta={t('flow.stages.meta')} className="min-w-0" marks>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('flow.stages.col.stage')}</th>
                <th>{t('flow.stages.col.what')}</th>
                <th>{t('flow.stages.col.input')}</th>
                <th>{t('flow.stages.col.output')}</th>
                <th>{t('flow.stages.col.now')}</th>
                <th>{t('flow.stages.col.go')}</th>
              </tr>
            </thead>
            <tbody>
              {stageRows.map(stage => {
                const known = isKnownStage(stage.id);
                return (
                  <tr key={stage.id}>
                    <td className="whitespace-nowrap font-semibold text-ink">
                      {known ? t(`flow.stages.${stage.id}.name` as MessageKey) : t('flow.stages.unknown', { id: stage.id })}
                      {stage.optional && <Tag className="ml-2">{t('flow.stages.optional')}</Tag>}
                    </td>
                    <td className="min-w-[12rem]">{known ? t(`flow.stages.${stage.id}.what` as MessageKey) : NO_DATA}</td>
                    <td className="min-w-[12rem] text-ink-3">{known ? t(`flow.stages.${stage.id}.input` as MessageKey) : NO_DATA}</td>
                    <td className="min-w-[12rem] text-ink-3">{known ? t(`flow.stages.${stage.id}.output` as MessageKey) : NO_DATA}</td>
                    <td className="min-w-[12rem]">{nowText(stage.id, stage.counts, t)}</td>
                    <td className="whitespace-nowrap">
                      {known ? (
                        <div className="flex flex-col items-start gap-1">
                          {STAGE_GO[stage.id].map(g => (
                            <Go key={g.to + g.label} to={g.to}>
                              {t(g.label)}
                            </Go>
                          ))}
                        </div>
                      ) : (
                        NO_DATA
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Panel>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 items-start">
        <Panel title={t('flow.base.title')} meta={t('flow.base.meta')} className="min-w-0">
          <div className="space-y-2 text-[13px] text-ink-2 leading-relaxed">
            <p>{t('flow.base.body', baseParams(workflow))}</p>
            <Go to="#/research/validation">{t('flow.base.go')}</Go>
          </div>
        </Panel>
        <Panel title={t('flow.feedback.title')} meta={t('flow.feedback.meta')} className="min-w-0">
          <div className="space-y-2 text-[13px] text-ink-2 leading-relaxed">
            <p>{t('flow.feedback.body', feedbackParams(workflow))}</p>
            <Go to="#/research/validation">{t('flow.feedback.go')}</Go>
          </div>
        </Panel>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 items-start">
        <Panel title={t('flow.exits.title')} meta={t('flow.exits.meta')} className="min-w-0">
          <div className="sf-rows">
            <div className="py-3 first:pt-0 space-y-1.5 text-[13px] text-ink-2 leading-relaxed">
              <h4 className="sf-subhead">{t('flow.exits.incubation.title')}</h4>
              <p>{t('flow.exits.incubation.body')}</p>
              <div>
                {workflow ? (
                  workflow.exits.incubation.in_scope.length === 0 ? (
                    <span className="text-ink-3">{t('flow.exits.incubation.none')}</span>
                  ) : (
                    <>
                      <span>{t('flow.exits.incubation.inScope', { n: workflow.exits.incubation.in_scope.length })}</span>
                      <ul className="mt-1 space-y-0.5">
                        {workflow.exits.incubation.in_scope.map(s => (
                          <li key={s.sleeve_id} className="break-all">
                            {t('flow.exits.incubation.item', { sleeve: s.sleeve_id, rule: s.rule, envs: s.environments.join(' / ') })}
                          </li>
                        ))}
                      </ul>
                    </>
                  )
                ) : (
                  NO_DATA
                )}
              </div>
              <Go to="#/models/strategies">{t('flow.exits.incubation.go')}</Go>
            </div>
            <div className="py-3 space-y-1.5 text-[13px] text-ink-2 leading-relaxed">
              <h4 className="sf-subhead">{t('flow.exits.certification.title')}</h4>
              <p>{t('flow.exits.certification.body')}</p>
              <div>
                {workflow ? (
                  <>
                    <span>
                      {t('flow.exits.certification.count', {
                        n: workflow.exits.certification.certified_candidates,
                        decisions: workflow.exits.certification.decisions.length,
                      })}
                    </span>
                    <ul className="mt-1 space-y-0.5">
                      {workflow.exits.certification.decisions.map(d => (
                        <li key={d.path} className="break-all" title={d.path}>
                          {t('flow.exits.certification.item', { id: d.hypothesis_id, decision: d.decision })}
                        </li>
                      ))}
                    </ul>
                  </>
                ) : (
                  NO_DATA
                )}
              </div>
              <Go to="#/governance/evidence">{t('flow.exits.certification.go')}</Go>
            </div>
          </div>
        </Panel>

        <Panel title={t('flow.waiting.title')} meta={t('flow.waiting.meta')} className="min-w-0">
          <div className="sf-rows text-[13px] text-ink-2 leading-relaxed">
            <div className="py-3 first:pt-0 space-y-1">
              <div>
                <span>{t('flow.waiting.candidates')}</span>
                <b className="text-ink">{waiting.candidates ? waiting.candidates.length : NO_DATA}</b>
              </div>
              {waiting.candidates && waiting.candidates.length > 0 && (
                <>
                  <div className="flex flex-wrap gap-x-3 gap-y-1">
                    {waiting.candidates.map(id => (
                      <Go key={id} to={factorHref(id)} arrow={false} className="font-code">
                        {id}
                      </Go>
                    ))}
                  </div>
                  <Go to="#/research/discovery">{t('flow.waiting.candidatesGo')}</Go>
                </>
              )}
            </div>
            <div className="py-3 space-y-1">
              <div>
                <span>{t('flow.waiting.proposals')}</span>
                <b className="text-ink">{waiting.proposals ? waiting.proposals.length : NO_DATA}</b>
              </div>
              {waiting.proposals && waiting.proposals.length > 0 && (
                <>
                  <div className="flex flex-wrap gap-x-3 gap-y-1">
                    {waiting.proposals.map(p => (
                      <span key={p.proposal_id} className="font-code break-all">
                        {p.proposal_id} · {p.entry_id}
                      </span>
                    ))}
                  </div>
                  <Go to="#/research/discovery">{t('flow.waiting.proposalsGo')}</Go>
                </>
              )}
            </div>
            <div className="py-3 space-y-1">
              <div>
                <span>{waiting.days === null ? t('flow.waiting.unknownDue') : t('flow.waiting.due', { days: waiting.days })}</span>{' '}
                <b className="text-ink">{waiting.due ? (waiting.due.length === 0 ? t('flow.waiting.noneItem') : waiting.due.length) : NO_DATA}</b>
              </div>
              {waiting.due && waiting.due.length > 0 && (
                <ul className="space-y-0.5">
                  {waiting.due.map(u => (
                    <li key={u.unit_id} className="break-all">
                      {t('flow.waiting.dueItem', { unit: u.unit_id, at: u.projected_completion })}
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div className="py-3 space-y-1">
              <div>
                <span>{t('flow.waiting.runs')}</span>
                <b className="text-ink">{waiting.runs ? waiting.runs.length : NO_DATA}</b>
              </div>
              {waiting.runs && waiting.runs.length > 0 && (
                <ul className="space-y-0.5">
                  {waiting.runs.map(r => (
                    <li key={r.record_id} className="break-all">
                      <code className="font-code">{r.record_id}</code>
                      {r.name ? ` · ${r.name}` : ''}{' '}
                      {RUN_PAGE[r.kind] && <Go to={RUN_PAGE[r.kind]}>{t('flow.waiting.runsGo')}</Go>}
                    </li>
                  ))}
                </ul>
              )}
            </div>
            {waiting.allClear && <p className="pt-3 text-ink-3">{t('flow.waiting.none')}</p>}
          </div>
        </Panel>
      </div>

      <Panel title={t('flow.gaps.title')} meta={t('flow.gaps.meta')} className="min-w-0">
        {workflow && workflow.not_implemented.length === 0 && <p className="sf-empty">{t('flow.gaps.none')}</p>}
        {!workflow && <p className="sf-empty">{NO_DATA}</p>}
        <div className="sf-rows">
          {(workflow?.not_implemented ?? []).map(item => (
            <div key={item.id} className="py-3 first:pt-0 space-y-1.5 text-[13px] text-ink-2 leading-relaxed">
              <div className="flex flex-wrap items-center gap-2">
                <Tag tone="warn">{t('common.research.notImplemented')}</Tag>
                <span className="font-semibold text-ink">
                  {isGapId(item.id) ? (
                    t(`flow.gaps.${item.id}.title` as MessageKey)
                  ) : isCapabilityId(item.id) ? (
                    t(`hypotheses.capability.${item.id}` as MessageKey)
                  ) : (
                    <code className="font-code">{item.id}</code>
                  )}
                </span>
                {(item.waiting_hypotheses ?? 0) > 0 && <Tag tone="neutral">{t('flow.gaps.waiting', { n: item.waiting_hypotheses })}</Tag>}
              </div>
              {isGapId(item.id) && <p>{t(`flow.gaps.${item.id}.note` as MessageKey)}</p>}
              {/* The note above says how it is done today in the reader's language. The backend's own English
                  line is shown only where it adds something: the evaluation report's wording, or an item this
                  page has no text for. */}
              {item.id === 'volatility_sizing' && (
                <p className="text-ink-3">
                  {t('flow.gaps.reportSays')}
                  <code className="font-code text-[12px] text-ink-2">{item.current_practice}</code>
                </p>
              )}
              {!isGapId(item.id) && !isCapabilityId(item.id) && (
                <p>
                  <span className="text-ink-3">{t('flow.gaps.practice')}</span>
                  {item.current_practice}
                </p>
              )}
            </div>
          ))}
        </div>
      </Panel>
    </div>
  );
};
