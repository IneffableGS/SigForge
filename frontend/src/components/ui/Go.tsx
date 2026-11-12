import React from 'react';
import { ArrowRight } from 'lucide-react';

/**
 * A link to another screen of the app (the hash router): the next step of a row, or the object a cell names.
 * `wrap` lets a long label (a paper title in a table cell) break onto several lines instead of running out of its cell.
 */
export const Go: React.FC<{ to: string; children: React.ReactNode; arrow?: boolean; wrap?: boolean; className?: string }> = ({
  to,
  children,
  arrow = true,
  wrap = false,
  className = '',
}) => (
  <a
    href={to}
    className={`inline-flex items-center gap-1 text-tide hover:underline ${wrap ? 'whitespace-normal text-left [overflow-wrap:anywhere]' : 'whitespace-nowrap'} ${className}`}
  >
    <span>{children}</span>
    {arrow && <ArrowRight className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />}
  </a>
);
