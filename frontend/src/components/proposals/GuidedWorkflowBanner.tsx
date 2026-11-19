import React from 'react';
import { CheckCircle2, Sparkles, X } from 'lucide-react';

import { useI18n } from '../../i18n';
import type { GuidedTarget, GuidedWorkflowState } from '../../utils/guidedWorkflow';
import { Tag } from '../ui/Tag';

export const GuidedWorkflowBanner: React.FC<{
  state: GuidedWorkflowState | null;
  expectedTargets: readonly GuidedTarget[];
  onClear: () => void;
}> = ({ state, expectedTargets, onClear }) => {
  const { t } = useI18n();
  if (!state || !expectedTargets.includes(state.target)) return null;

  return (
    <div className="rounded-lg border border-tide/40 bg-tide/5 p-4 space-y-2.5 text-[13px]" role="region" aria-label={t('app.guided.badge')}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Tag tone="tide">
            <Sparkles className="w-3 h-3 mr-1 inline" aria-hidden="true" />
            {t('app.guided.badge')}
          </Tag>
          <span className="font-semibold text-ink">{state.statement || state.rationale}</span>
        </div>
        <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={onClear}>
          <X className="w-3.5 h-3.5" aria-hidden="true" />
          <span>{t('app.guided.dismiss')}</span>
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-ink-2">
        <span className="inline-flex items-center gap-1 text-up font-medium">
          <CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />
          {state.sourceRecord
            ? t('app.guided.sourceStep', { id: state.sourceRecord.id })
            : state.hypothesisId
            ? t('app.guided.step1Done', { id: state.hypothesisId })
            : t('app.guided.step1Draft')}
        </span>
        <span className="text-ink-4">→</span>
        <span className="font-semibold text-ink">
          {state.target === 'hypothesis_revision' ? t('app.guided.step2Revision') : t('app.guided.step2')}
        </span>
        <span className="text-ink-4">→</span>
        <span className="text-ink-3">
          {state.target === 'hypothesis_revision' ? t('app.guided.step3Revision') : t('app.guided.step3')}
        </span>
      </div>

      {state.rationale && <p className="m-0 text-[12px] text-ink-3">{state.rationale}</p>}
      {state.missingItems.length > 0 && (
        <p className="m-0 text-[12px] text-warn">
          {t('app.guided.reviewNote', { items: state.missingItems.slice(0, 4).join('；') })}
        </p>
      )}
    </div>
  );
};
