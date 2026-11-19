import React from 'react';
import { ArrowRight } from 'lucide-react';

import { Tag, type TagTone } from '../ui/Tag';

export interface NextStepAction {
  label: string;
  primary?: boolean;
  onClick: () => void;
}

/**
 * Compact semi-automatic next-step card shown after an exploratory run, model experiment,
 * or factor detail reaches an actionable state. Recommends concrete follow-up workflows
 * without bypassing owner approval or governance gates.
 */
export const NextStepGuide: React.FC<{
  badge: string;
  tone?: TagTone;
  diagnosis: string;
  note?: string;
  actions: readonly NextStepAction[];
}> = ({ badge, tone = 'tide', diagnosis, note, actions }) => {
  if (!actions.length) return null;
  return (
    <div className="rounded border border-tide/35 bg-tide/5 p-3 space-y-2 text-[13px]">
      <div className="flex flex-wrap items-start gap-2">
        <Tag tone={tone} className="shrink-0">
          {badge}
        </Tag>
        <span className="min-w-0 flex-1 leading-relaxed text-ink-2">{diagnosis}</span>
      </div>
      {note && <p className="m-0 text-[12px] text-ink-3">{note}</p>}
      <div className="flex flex-wrap gap-2">
        {actions.map((act, idx) => (
          <button
            key={idx}
            type="button"
            className={`sf-btn sf-btn-sm ${act.primary ? 'sf-btn-action' : 'sf-btn-secondary'} inline-flex items-center gap-1`}
            onClick={act.onClick}
          >
            <span>{act.label}</span>
            <ArrowRight className="w-3 h-3" aria-hidden="true" />
          </button>
        ))}
      </div>
    </div>
  );
};
