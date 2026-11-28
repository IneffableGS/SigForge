import React, { useLayoutEffect, useRef, useState } from 'react';

export type RailRole = 'cross' | 'start' | 'end' | 'both';

const CROSS_CORNERS = [
  'top-0 left-0 -translate-x-1/2 -translate-y-1/2',
  'top-0 right-0 translate-x-1/2 -translate-y-1/2',
  'bottom-0 left-0 -translate-x-1/2 translate-y-1/2',
  'bottom-0 right-0 translate-x-1/2 translate-y-1/2',
] as const;

const FOLD_TOP = [
  '-top-px -left-px border-t border-l',
  '-top-px -right-px border-t border-r',
] as const;

const FOLD_BOTTOM = [
  '-bottom-px -left-px border-b border-l',
  '-bottom-px -right-px border-b border-r',
] as const;

const RAIL_ROLES: readonly RailRole[] = ['cross', 'start', 'end', 'both'];

function readRailRole(section: Element | null): RailRole {
  const raw = section instanceof HTMLElement ? section.dataset.railRole : undefined;
  return raw && (RAIL_ROLES as readonly string[]).includes(raw) ? (raw as RailRole) : 'cross';
}

/**
 * Tag every top-level rail panel under `root` as the page's first, middle, or last
 * module. First/last use fold brackets; middle modules keep crosshairs.
 */
export function syncRailMarks(root: ParentNode): void {
  const panels = [...root.querySelectorAll<HTMLElement>('.sf-panel[data-rail]')].filter(
    el => !el.parentElement?.closest('.sf-panel[data-rail]'),
  );
  panels.forEach((el, i) => {
    const role: RailRole =
      panels.length === 1 ? 'both' : i === 0 ? 'start' : i === panels.length - 1 ? 'end' : 'cross';
    if (el.dataset.railRole !== role) el.dataset.railRole = role;
  });
}

/** Keep first/last fold marks in sync as the route or panel list changes. */
export function useRailMarkSync(deps: React.DependencyList = []): void {
  useLayoutEffect(() => {
    const main = document.querySelector('main');
    if (!main) return;
    const run = () => syncRailMarks(main);
    run();
    const mo = new MutationObserver(run);
    mo.observe(main, { childList: true, subtree: true });
    return () => mo.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- caller passes the route deps that remount page modules
  }, deps);
}

/**
 * Corner marks on a rail-spanning module. Middle modules get a 9×9 black crosshair
 * on each corner. The page's first module gets fold brackets on the top corners
 * only; the last module gets fold brackets on the bottom corners only; a lone
 * module gets folds on all four. `interactive` always uses crosshairs and stays
 * hidden until the parent (`group`) is hovered, focused inside, or selected.
 */
export const CrosshairCorners: React.FC<{ interactive?: boolean }> = ({ interactive = false }) => {
  const hostRef = useRef<HTMLSpanElement>(null);
  const [role, setRole] = useState<RailRole>('cross');

  useLayoutEffect(() => {
    if (interactive) return;
    const section = hostRef.current?.closest('.sf-panel') ?? null;
    if (!section) return;
    const read = () => setRole(readRailRole(section));
    read();
    const mo = new MutationObserver(read);
    mo.observe(section, { attributes: true, attributeFilter: ['data-rail-role'] });
    return () => mo.disconnect();
  }, [interactive]);

  if (interactive) {
    return (
      <>
        {CROSS_CORNERS.map(pos => (
          <span
            key={pos}
            aria-hidden="true"
            className={`pointer-events-none absolute z-10 flex h-[9px] w-[9px] items-center justify-center opacity-0 transition-opacity duration-200 group-hover:opacity-100 group-focus-within:opacity-100 group-data-[selected=true]:opacity-100 ${pos}`}
          >
            <span className="absolute h-px w-full bg-[#000000]" />
            <span className="absolute h-full w-px bg-[#000000]" />
          </span>
        ))}
      </>
    );
  }

  const showCross = role === 'cross';
  const showFoldTop = role === 'start' || role === 'both';
  const showFoldBottom = role === 'end' || role === 'both';

  return (
    <>
      <span ref={hostRef} className="hidden" aria-hidden="true" />
      {showCross &&
        CROSS_CORNERS.map(pos => (
          <span
            key={pos}
            aria-hidden="true"
            className={`pointer-events-none absolute z-10 flex h-[9px] w-[9px] items-center justify-center ${pos}`}
          >
            <span className="absolute h-px w-full bg-[#000000]" />
            <span className="absolute h-full w-px bg-[#000000]" />
          </span>
        ))}
      {showFoldTop &&
        FOLD_TOP.map(edge => (
          <span
            key={edge}
            aria-hidden="true"
            className={`pointer-events-none absolute z-10 h-2 w-2 border-black ${edge}`}
          />
        ))}
      {showFoldBottom &&
        FOLD_BOTTOM.map(edge => (
          <span
            key={edge}
            aria-hidden="true"
            className={`pointer-events-none absolute z-10 h-2 w-2 border-black ${edge}`}
          />
        ))}
    </>
  );
};
