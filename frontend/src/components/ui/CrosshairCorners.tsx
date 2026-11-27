import React from 'react';

const CORNERS = [
  'top-0 left-0 -translate-x-1/2 -translate-y-1/2',
  'top-0 right-0 translate-x-1/2 -translate-y-1/2',
  'bottom-0 left-0 -translate-x-1/2 translate-y-1/2',
  'bottom-0 right-0 translate-x-1/2 translate-y-1/2',
] as const;

/**
 * A 9×9 crosshair centered on each corner of its container, where a horizontal
 * rule meets the outer rail. Static on a large section that spans the rails.
 * `interactive` stays hidden until the parent (`group`) is hovered, focused
 * inside, or `data-selected="true"`.
 * Do not put static crosshairs on a section that does not meet the rails, or
 * inside a parent that already has them. Not for the nav, the footer, a plain
 * paragraph, or a form field. The container must not use overflow-hidden.
 */
export const CrosshairCorners: React.FC<{ interactive?: boolean }> = ({ interactive = false }) => (
  <>
    {CORNERS.map(pos => (
      <span
        key={pos}
        aria-hidden="true"
        className={
          interactive
            ? `pointer-events-none absolute z-10 flex h-[9px] w-[9px] items-center justify-center opacity-0 transition-opacity duration-200 group-hover:opacity-100 group-focus-within:opacity-100 group-data-[selected=true]:opacity-100 ${pos}`
            : `pointer-events-none absolute z-10 flex h-[9px] w-[9px] items-center justify-center ${pos}`
        }
      >
        <span className="absolute h-px w-full bg-[#000000]" />
        <span className="absolute h-full w-px bg-[#000000]" />
      </span>
    ))}
  </>
);
