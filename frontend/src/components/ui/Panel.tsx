import React, { useId } from 'react';

import { CornerMarks } from './CornerMarks';

/**
 * The one container recipe (DESIGN.md "Cards"): a white panel with a hairline and a soft shadow.
 * Its head is the panel title (Newsreader, via the global h3 rule), one optional line under it and the
 * panel's own actions on the right. Inside a panel, group with hairlines (`sf-rows`) or a borderless
 * inset well (`sf-well`), never another bordered box.
 */
export const Panel: React.FC<{
  title?: React.ReactNode;
  meta?: React.ReactNode;
  /** State shown beside the title: a Tag or SimBadge that carries a real state, never a category label. */
  badge?: React.ReactNode;
  actions?: React.ReactNode;
  /** A step number set before the title, outside the heading text (a numbered flow). */
  step?: number;
  className?: string;
  id?: string;
  /** Static crop marks. For a large section, not for a card inside a marked parent. */
  marks?: boolean;
  children?: React.ReactNode;
}> = ({ title, meta, badge, actions, step, className = '', id, marks = false, children }) => {
  const headingId = useId();
  const hasHead = title != null || actions != null;
  return (
    <section id={id} className={`sf-panel ${marks ? 'relative' : ''} ${className}`} aria-labelledby={title != null ? headingId : undefined}>
      {marks && <CornerMarks />}
      {hasHead && (
        <div className="sf-panel-head">
          <div className="min-w-0">
            {title != null && (
              <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                {step != null && (
                  <span className="font-display text-[1.25rem] leading-none tabular-nums text-ink-4">{step}</span>
                )}
                <h3 id={headingId}>{title}</h3>
                {badge}
              </div>
            )}
            {meta != null && <p className="sf-panel-meta">{meta}</p>}
          </div>
          {actions != null && <div className="sf-panel-actions">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
};

/**
 * A screen's lead panel: the screen title (h2, Newsreader), one line of what the screen is for and the
 * screen's actions on the right; under a hairline, its children (usually the readout rail). It is a white
 * panel like every other, so the page grid shows only between panels (DESIGN.md "Background Grid").
 */
export const ScreenHead: React.FC<{
  title: React.ReactNode;
  lede?: React.ReactNode;
  /** A real state beside the title (sandbox quarantine, certification status), never a category label. */
  badge?: React.ReactNode;
  actions?: React.ReactNode;
  className?: string;
  /** Static crop marks. On for the screen's lead block. */
  marks?: boolean;
  children?: React.ReactNode;
}> = ({ title, lede, badge, actions, className = '', marks = true, children }) => {
  const headingId = useId();
  return (
    <section className={`sf-panel ${marks ? 'relative' : ''} ${className}`} aria-labelledby={headingId}>
      {marks && <CornerMarks />}
      <header className="sf-screen-head">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h2 id={headingId}>{title}</h2>
            {badge}
          </div>
          {lede != null && <p className="sf-screen-lede">{lede}</p>}
        </div>
        {actions != null && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </header>
      {children != null && <div className="mt-5 pt-5 border-t border-line space-y-4">{children}</div>}
    </section>
  );
};
