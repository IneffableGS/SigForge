import React from 'react';

export type ReadoutTone = 'up' | 'down' | 'warn' | 'sim' | 'tide' | 'muted';

const TONE_CLASS: Record<ReadoutTone, string> = {
  up: 'text-up',
  down: 'text-down',
  warn: 'text-warn',
  sim: 'text-sim',
  tide: 'text-tide',
  muted: 'text-ink-4',
};

/**
 * The readout rail (the redesign's signature): a screen's real figures on one hairline-ruled line,
 * the lead figure first and largest, and the screen's one next action at the right end.
 * Values come from the backend as they are; a missing one stays "--" (DESIGN.md "The Neutral Absence Rule").
 */
export const Readout: React.FC<{
  children: React.ReactNode;
  action?: React.ReactNode;
  label?: string;
  className?: string;
  /** Keep items and the action on one horizontal rail (no 2-column wrap). */
  row?: boolean;
}> = ({ children, action, label, className = '', row = false }) => (
  <div className={`sf-readout-bar${row ? ' is-row' : ''} ${className}`.trim()}>
    <dl className="sf-readout" aria-label={label}>
      {children}
    </dl>
    {action != null && <div className="sf-readout-action">{action}</div>}
  </div>
);

export const ReadoutItem: React.FC<{
  label: React.ReactNode;
  value: React.ReactNode;
  note?: React.ReactNode;
  /** The figure the screen is about: set first and largest. One per rail. */
  lead?: boolean;
  tone?: ReadoutTone;
  title?: string;
}> = ({ label, value, note, lead, tone, title }) => (
  <div className="sf-readout-item" data-lead={lead ? '' : undefined} title={title}>
    <dt className="sf-readout-label">{label}</dt>
    <dd className={`sf-readout-value ${tone ? TONE_CLASS[tone] : ''}`}>{value}</dd>
    {note != null && <dd className="sf-readout-note">{note}</dd>}
  </div>
);
