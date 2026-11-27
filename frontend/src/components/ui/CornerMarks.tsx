import React from 'react';

const EDGES = [
  '-top-px -left-px border-t border-l',
  '-top-px -right-px border-t border-r',
  '-bottom-px -left-px border-b border-l',
  '-bottom-px -right-px border-b border-r',
] as const;

/**
 * Crop marks on a container's four outer corners. Static for a large section.
 * `interactive` is the viewfinder: the parent must be `group`, and the marks
 * appear on hover, focus inside, or `data-selected="true"`.
 * Do not put static marks inside a parent that already has them.
 * Not for the nav, the footer, a plain paragraph, or a form field.
 */
export const CornerMarks: React.FC<{ interactive?: boolean }> = ({ interactive = false }) => (
  <>
    {EDGES.map(edge => (
      <span
        key={edge}
        aria-hidden="true"
        className={
          interactive
            ? `pointer-events-none absolute z-10 h-2 w-2 border-black opacity-0 transition-opacity duration-200 group-hover:opacity-100 group-focus-within:opacity-100 group-data-[selected=true]:opacity-100 ${edge}`
            : `pointer-events-none absolute z-10 h-2 w-2 border-black ${edge}`
        }
      />
    ))}
  </>
);
