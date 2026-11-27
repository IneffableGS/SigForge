import React, { useState } from 'react';
import { ArrowRight, ChevronDown } from 'lucide-react';

import { Tag, type TagTone } from '../ui/Tag';

export interface NextStepAction {
  label: string;
  primary?: boolean;
  disabled?: boolean;
  disabledReason?: string;
  onClick: () => void;
}

/**
 * Compact collapsible next-step guide shown after an exploratory run, model experiment,
 * or factor detail reaches an actionable state. Expands on click without cluttering cards.
 */
export const NextStepGuide: React.FC<{
  badge: string;
  tone?: TagTone;
  diagnosis: string;
  note?: string;
  actions: readonly NextStepAction[];
  /** Sit the trigger on the same row as a sibling control; the opened guide wraps to the next line. */
  inline?: boolean;
}> = ({ badge, tone = 'tide', diagnosis, note, actions, inline = false }) => {
  const [open, setOpen] = useState(false);
  if (!actions.length) return null;
  const trigger = (
    <button
      type="button"
      aria-expanded={open}
      onClick={() => setOpen(v => !v)}
      className="sf-btn sf-btn-secondary sf-btn-sm inline-flex items-center gap-1.5"
    >
      <span>{badge}</span>
      <ChevronDown className={`w-3.5 h-3.5 transition-transform ${open ? 'rotate-180' : ''}`} aria-hidden="true" />
    </button>
  );
  const panel = open ? (
    <div className={`rounded border border-tide/35 bg-tide/5 p-3 space-y-2 text-[13px] ${inline ? 'basis-full' : ''}`}>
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
                disabled={Boolean(act.disabled)}
                title={act.disabled ? act.disabledReason : undefined}
                className={`sf-btn sf-btn-sm ${
                  act.disabled
                    ? 'sf-btn-secondary opacity-45 cursor-not-allowed'
                    : act.primary
                    ? 'sf-btn-action'
                    : 'sf-btn-secondary'
                } inline-flex items-center gap-1`}
                onClick={() => {
                  if (!act.disabled) act.onClick();
                }}
              >
                <span>{act.label}</span>
                <ArrowRight className="w-3 h-3" aria-hidden="true" />
              </button>
            ))}
          </div>
        </div>
  ) : null;
  if (inline) {
    return (
      <>
        {trigger}
        {panel}
      </>
    );
  }
  return (
    <div className="space-y-2 text-[13px]">
      {trigger}
      {panel}
    </div>
  );
};
