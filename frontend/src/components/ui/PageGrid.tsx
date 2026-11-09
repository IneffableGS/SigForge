import React from 'react';

/**
 * The page grid (DESIGN.md "Background Grid"): a fixed layer behind every view, after the owner's
 * reference (gaki-portfolio.vercel.app), drawn on white.
 *
 * - Four 1px vertical lines on the content container: its two edges (inside the shared page gutter,
 *   --page-gutter) and its thirds, so cards and text line up with the grid at every width.
 * - Two 1px horizontal lines across the viewport at 33.3% and 68% of its height.
 * - A 13px "+" at each of the eight crossings, darker than the lines.
 *
 * It stays put while the page scrolls, never takes pointer events and is hidden from screen readers.
 */
const COLUMNS = ['0%', '33.333%', '66.667%', '100%'];
const ROWS = ['33.333%', '68%'];
const ARM = 6; // px each side of the crossing: a 13px cross

export const PageGrid: React.FC = () => (
  <div className="pointer-events-none fixed inset-0 -z-10" aria-hidden="true">
    <svg className="absolute inset-0 h-full w-full" focusable="false" shapeRendering="crispEdges">
      {ROWS.map((y) => (
        <line key={y} x1="0" x2="100%" y1={y} y2={y} stroke="var(--color-grid-line)" strokeWidth={1} />
      ))}
    </svg>
    <div className="absolute inset-y-0 left-1/2 w-full max-w-[1480px] -translate-x-1/2 px-[var(--page-gutter)]">
      <svg className="h-full w-full overflow-visible" focusable="false" shapeRendering="crispEdges">
        {COLUMNS.map((x) => (
          <line key={x} x1={x} x2={x} y1="0" y2="100%" stroke="var(--color-grid-line)" strokeWidth={1} />
        ))}
        {COLUMNS.flatMap((x) =>
          ROWS.map((y) => (
            <svg key={`${x}${y}`} x={x} y={y} overflow="visible">
              <path d={`M${-ARM} 0H${ARM}M0 ${-ARM}V${ARM}`} stroke="var(--color-grid-cross)" strokeWidth={1} fill="none" />
            </svg>
          )),
        )}
      </svg>
    </div>
  </div>
);
