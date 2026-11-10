import React from 'react';

/**
 * The page background (DESIGN.md "Background Grid"), after the owner's reference warp.dev (2026-11-10):
 *
 * - A white ground.
 * - Six equal columns of 1px hairlines (two edges and five dividers) across the grid's own container
 *   (--grid-gutter, narrower than the content's --page-gutter, so containers need not sit on the
 *   lines), the full height of the page, scrolling with it. No dot field (owner, 2026-11-10).
 *
 * Panels have no fill, so the lines run through them; only the K-line plot, dialogs and
 * controls are opaque. The layer never takes pointer events and is hidden from screen readers.
 * The rulers with ticks (under the header, over the footer) are `Ruler` below.
 */
const COLUMNS = 6;
const LINES = Array.from({ length: COLUMNS + 1 }, (_, i) => `${((i * 100) / COLUMNS).toFixed(3)}%`);

export const PageGrid: React.FC = () => (
  <div className="sf-page-grid" aria-hidden="true">
    <div className="absolute inset-y-0 left-1/2 w-full max-w-[1480px] -translate-x-1/2 px-[var(--grid-gutter)]">
      <svg className="h-full w-full overflow-visible" focusable="false" shapeRendering="crispEdges">
        {LINES.map((x) => (
          <line key={x} x1={x} x2={x} y1="0" y2="100%" stroke="var(--color-grid-line)" strokeWidth={1} />
        ))}
      </svg>
    </div>
  </div>
);

/**
 * A ruler across the viewport with a 5px tick under each column line: the edge between the header and
 * the page (`edge="bottom"`) and between the page and the footer (`edge="top"`).
 */
export const Ruler: React.FC<{ edge: 'top' | 'bottom' }> = ({ edge }) => (
  <div className={`sf-ruler ${edge === 'bottom' ? 'top-full' : 'top-0'}`} aria-hidden="true">
    <div className="relative mx-auto h-full max-w-[1480px] px-[var(--grid-gutter)]">
      <div className="relative h-full">
        {LINES.map((x, i) => (
          <span key={x} className="sf-ruler-tick" style={{ left: i === COLUMNS ? 'calc(100% - 1px)' : x }} />
        ))}
      </div>
    </div>
  </div>
);
