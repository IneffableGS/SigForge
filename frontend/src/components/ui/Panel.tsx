import React, { useId } from 'react';

import { CrosshairCorners } from './CrosshairCorners';

/**
 * The one container recipe: a white module ruled top and bottom. The page rails are its sides.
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
  /** Keep actions on their own row under the title, so they do not slide up beside a shorter title. */
  actionsBelow?: boolean;
  /** Static crosshairs on a page module. Off only when this panel sits inside one that already has them. */
  marks?: boolean;
  children?: React.ReactNode;
}> = ({ title, meta, badge, actions, step, className = '', id, actionsBelow = false, marks = true, children }) => {
  const headingId = useId();
  const hasHead = title != null || actions != null;
  return (
    <section
      id={id}
      data-rail={marks ? '' : undefined}
      className={`sf-panel ${marks ? 'relative' : ''} ${className}`}
      aria-labelledby={title != null ? headingId : undefined}
    >
      {marks && <CrosshairCorners />}
      {hasHead && (
        <div className={`sf-panel-head${actionsBelow ? ' is-actions-below' : ''}`}>
          <div className={`min-w-0 ${actionsBelow ? 'w-full' : ''}`}>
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
 * module like every other, so the gray ground shows only between modules.
 */
export const ScreenHead: React.FC<{
  title: React.ReactNode;
  lede?: React.ReactNode;
  /** A real state beside the title (sandbox quarantine, certification status), never a category label. */
  badge?: React.ReactNode;
  actions?: React.ReactNode;
  className?: string;
  /** Static crosshairs. On for the screen's lead block. */
  marks?: boolean;
  children?: React.ReactNode;
}> = ({ title, lede, badge, actions, className = '', marks = true, children }) => {
  const headingId = useId();
  return (
    <section
      data-rail={marks ? '' : undefined}
      className={`sf-panel ${marks ? 'relative' : ''} ${className}`}
      aria-labelledby={headingId}
    >
      {marks && <CrosshairCorners />}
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
