import React from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

import { useI18n, type MessageKey } from '../i18n';
import { useResearchWorkflow } from '../hooks/useResearchObjects';
import {
  NO_DATA,
  decisionKind,
  decisionTone,
  linkedObjectHref,
  type WorkflowHypothesis,
} from '../utils/researchObjects';
import { liveHypotheses, recordedHypotheses } from '../utils/validationViews';
import { HypothesisSection } from './hypotheses/HypothesisSection';
import { Go } from './ui/Go';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag } from './ui/Tag';

// Hypotheses & validation (#/research/validation): the hypothesis form and records, plus the registered hypothesis table.

const KNOWN_STAGE_CODES = [
  'IN_LIBRARY', 'SCREENED', 'PENDING_PREREGISTRATION', 'PREREGISTERED', 'LAPSED', 'DECLINED',
  'IN_SCOPE', 'EVALUATED', 'DECLARED', 'WAITING', 'FINAL', 'WITHDRAWN', 'EVIDENCE_MISSING', 'OPEN', 'QUANTIFIED',
  'NO_PATH',
];

const BRIEF_IDS = new Set([
  'MOM-28D-1W', 'REV-7D-1W', 'LOWVOL-28D-1W', 'SIZE-QV90-1W', 'ILLIQ-28D-1W', 'FUNDING-7D-1W',
  'OI-CHG-7D-1W', 'TAKER-7D-1W', 'ACCOUNT-LS-7D-1W', 'TOPTRADER-7D-1W', 'MOM-14D-1W', 'HIGH-365D-1W',
  'MAX-28D-1W', 'ABNVOL-70D-1W', 'IVOL-28D-1W', 'SKEW-28D-1W', 'H-OICONF-4H', 'H-FUND-4H',
  'H-HLPOS-24H', 'H-LOWVOL-1W', 'H-XREV-4H', 'H-OFLOW-1H', 'H-TAKER-4H',
]);

export const HypothesisValidationView: React.FC<{}> = () => {
  const { locale, t } = useI18n();
  const wf = useResearchWorkflow();

  const hypotheses = recordedHypotheses(liveHypotheses(wf.data?.hypotheses ?? null));
  const kindCount = (k: WorkflowHypothesis['kind']) => (hypotheses ? hypotheses.filter(h => h.kind === k).length : null);
  const loading = wf.loading;

  const reload = () => {
    void wf.refresh();
  };

  const stageLabel = (code: string | null): string => {
    if (!code) return NO_DATA;
    const norm = code.replace(' ', '_');
    return KNOWN_STAGE_CODES.includes(norm) ? t(`validation.hypotheses.stage.${norm}` as MessageKey) : code;
  };

  const verdictCell = (h: WorkflowHypothesis): React.ReactNode => {
    if (!h.verdict) return NO_DATA;
    if (h.kind === 'strategy') {
      const kind = decisionKind(h.verdict);
      const label =
        kind && kind !== 'other' ? t(`validation.hypotheses.verdict.${kind}` as MessageKey) : h.verdict;
      return (
        <Tag tone={decisionTone(kind)} title={h.verdict}>
          {label}
        </Tag>
      );
    }
    if (h.kind === 'factor' && (h.verdict === 'PASSED' || h.verdict === 'NOT_PASSED')) {
      return <Tag>{t(`validation.hypotheses.verdict.${h.verdict}` as MessageKey)}</Tag>;
    }
    return <Tag title={h.verdict}>{h.verdict}</Tag>;
  };

  const quantifiedCell = (h: WorkflowHypothesis): React.ReactNode => {
    const q = h.quantified_as;
    if (!q?.id) return NO_DATA;
    const href = linkedObjectHref(q.type, q.id);
    return href ? <Go to={href} arrow={false} className="font-code">{q.id}</Go> : <code className="font-code">{q.id}</code>;
  };

  const priorCell = (h: WorkflowHypothesis): React.ReactNode => {
    if (h.literature.length > 0) {
      return (
        <div className="flex flex-wrap gap-x-3 gap-y-1">
          {h.literature.map(id => (
            <Go key={id} to="#/research/literature" arrow={false} wrap className="font-code">
              {id}
            </Go>
          ))}
        </div>
      );
    }
    if (h.record) return <code className="font-code text-[12px] text-ink-3 break-all">{h.record}</code>;
    // a source that is not a paper of the library (a video, a book, an observation): its note, marked as such
    if (h.other_sources && h.other_sources.length > 0) {
      return <span className="text-[12px] text-ink-3 break-words">{t('validation.otherSource', { text: h.other_sources.map(s => s.note).join('; ') })}</span>;
    }
    return NO_DATA;
  };

  return (
    <div className="space-y-7">
      <ScreenHead
        title={t('validation.title')}
        actions={
          <button type="button" onClick={reload} disabled={loading} className="sf-btn sf-btn-secondary">
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
            <span>{loading ? t('common.research.reading') : t('common.research.reload')}</span>
          </button>
        }
      >
        {wf.error && (
          <div className="sf-notice flex-col gap-1" data-tone="down" role="alert">
            <span className="flex items-start gap-2 break-all">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
              {t('validation.readFailed', { what: t('validation.what.workflow'), error: wf.error })}
            </span>
          </div>
        )}
        <Readout label={t('validation.title')}>
          <ReadoutItem
            lead
            label={t('validation.rail.hypotheses')}
            value={hypotheses ? hypotheses.length : NO_DATA}
            note={t('validation.rail.hypothesesNote', { factor: kindCount('factor'), strategy: kindCount('strategy'), unit: kindCount('unit') })}
          />
        </Readout>
      </ScreenHead>

      <HypothesisSection onChanged={() => void wf.refresh()} />

      <Panel title={t('validation.hypotheses.title')} meta={t('validation.hypotheses.meta')} className="min-w-0">
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('validation.hypotheses.col.statement')}</th>
                <th>{t('validation.hypotheses.col.kind')}</th>
                <th>{t('validation.hypotheses.col.prior')}</th>
                <th>{t('validation.hypotheses.col.quantified')}</th>
                <th>{t('validation.hypotheses.col.stage')}</th>
                <th>{t('validation.hypotheses.col.verdict')}</th>
              </tr>
            </thead>
            <tbody>
              {hypotheses === null && (
                <tr>
                  <td colSpan={6} className="text-ink-3">{NO_DATA}</td>
                </tr>
              )}
              {hypotheses !== null && hypotheses.length === 0 && (
                <tr>
                  <td colSpan={6} className="text-ink-3">{t('validation.hypotheses.empty')}</td>
                </tr>
              )}
              {(hypotheses ?? []).map(h => {
                const showZhBrief = locale === 'zh-CN' && BRIEF_IDS.has(h.id);
                return (
                  <tr key={`${h.kind}:${h.id}`}>
                    <td className="min-w-[14rem]">
                      <div>
                        {h.kind === 'unit' ? <code className="font-code">{h.id}</code> : (h.statement ?? NO_DATA)}
                        {h.recorded && <code className="ml-2 font-code text-[12px] text-ink-4">{h.id}</code>}
                      </div>
                      {showZhBrief && (
                        <p className="m-0 mt-1 text-[12px] leading-snug text-ink-3">
                          {t(`validation.hypotheses.briefs.${h.id}` as MessageKey)}
                        </p>
                      )}
                    </td>
                  <td className="whitespace-nowrap text-ink-3">
                    {['factor', 'strategy', 'unit'].includes(h.kind) ? t(`validation.hypotheses.kind.${h.kind}` as MessageKey) : h.kind}
                  </td>
                  <td className="min-w-[10rem]">{priorCell(h)}</td>
                  <td className="whitespace-nowrap">{quantifiedCell(h)}</td>
                  <td className="whitespace-nowrap">{stageLabel(h.stage)}</td>
                  <td>{verdictCell(h)}</td>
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
