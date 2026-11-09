import React from 'react';

export type TagTone = 'neutral' | 'up' | 'down' | 'warn' | 'sim' | 'tide';

/**
 * A state in words on a soft semantic ground (DESIGN.md "Chips"): green only for a pass or up,
 * red for a fail, down or halt, amber for caution and unknown, iris for simulated, tide for the selection.
 * The text always carries the meaning; UNKNOWN, INSUFFICIENT and NOT_RUN are never "up".
 * A Tag names a state the backend reported, never a category label above a title.
 */
export const Tag: React.FC<{
  tone?: TagTone;
  className?: string;
  title?: string;
  children: React.ReactNode;
}> = ({ tone = 'neutral', className = '', title, children }) => (
  <span className={`sf-tag ${className}`} data-tone={tone === 'neutral' ? undefined : tone} title={title}>
    {children}
  </span>
);
