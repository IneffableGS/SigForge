// Top and bottom rules are 1px, so the bracket meets the outer edge of that rule.
// The module has no side border; the vertical stroke sits on the side edge itself.
const FOLDS = [
  '-top-px left-0 border-t border-l',
  '-top-px right-0 border-t border-r',
  '-bottom-px left-0 border-b border-l',
  '-bottom-px right-0 border-b border-r',
] as const;

/**
 * Black fold brackets on all four corners of a module.
 * `interactive` keeps the same brackets and reveals them when the parent
 * (`group`) is hovered, focused inside, or selected.
 */
export function CrosshairCorners({ interactive = false }: { interactive?: boolean }) {
  return (
    <>
      {FOLDS.map(edge => (
        <span
          key={edge}
          aria-hidden="true"
          className={`pointer-events-none absolute z-10 h-3 w-3 border-black ${edge}${
            interactive
              ? ' opacity-0 transition-opacity duration-200 group-hover:opacity-100 group-focus-within:opacity-100 group-data-[selected=true]:opacity-100'
              : ''
          }`}
        />
      ))}
    </>
  );
}
