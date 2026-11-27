import React from 'react';
import type { LucideIcon } from 'lucide-react';

export interface SubNavItem<T extends string> {
  id: T;
  label: string;
  icon: LucideIcon;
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
    <nav aria-label={label} className="sf-scroll-fade flex items-end gap-1 overflow-x-auto overflow-y-hidden border-b border-line">
      {items.map(item => {
        const Icon = item.icon;
        const isActive = item.id === active;
        return (
          <button
            key={item.id}
            type="button"
            aria-current={isActive ? 'page' : undefined}
            onClick={() => onSelect(item.id)}
            className={`relative flex items-center gap-1.5 min-h-10 px-3 text-[14px] whitespace-nowrap transition-colors ${
              isActive ? 'text-ink font-semibold' : 'text-ink-3 font-medium hover:text-ink'
            }`}
          >
            <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-tide' : ''}`} strokeWidth={1.8} aria-hidden="true" />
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
