import React from 'react';

export interface SubNavItem<T extends string> {
  id: T;
  label: string;
}

/**
 * Secondary navigation inside a workbench: an underline tab row, quieter than the
 * pill navigation in the header so the two levels never compete.
 */
export function SubNav<T extends string>({
  items,
  active,
  onSelect,
  label,
}: {
  items: SubNavItem<T>[];
  active: T;
  onSelect: (id: T) => void;
  label?: string;
}) {
  return (
    <nav aria-label={label} className="sf-scroll-fade flex items-end gap-1 overflow-x-auto overflow-y-hidden border-b border-line px-[var(--space-section)]">
      {items.map(item => {
        const isActive = item.id === active;
        return (
          <button
            key={item.id}
            type="button"
            aria-current={isActive ? 'page' : undefined}
            onClick={() => onSelect(item.id)}
            className={`relative flex items-center min-h-10 px-3 text-[14px] whitespace-nowrap transition-colors ${
              isActive ? 'text-ink font-semibold' : 'text-ink-3 font-medium hover:text-ink'
            }`}
          >
            <span>{item.label}</span>
            <span
              aria-hidden="true"
              className={`absolute left-2 right-2 -bottom-px h-[2px] rounded-full transition-colors ${
                isActive ? 'bg-tide' : 'bg-transparent'
              }`}
            />
          </button>
        );
      })}
    </nav>
  );
}
