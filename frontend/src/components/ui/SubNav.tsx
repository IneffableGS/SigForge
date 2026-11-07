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
    <nav aria-label={label} className="flex items-end gap-1 overflow-x-auto border-b border-slate-800 -mb-px">
      {items.map(item => {
        const Icon = item.icon;
        const isActive = item.id === active;
        return (
          <button
            key={item.id}
            type="button"
            aria-current={isActive ? 'page' : undefined}
            onClick={() => onSelect(item.id)}
            className={`relative flex items-center gap-1.5 px-3 pt-2 pb-2.5 text-[13px] whitespace-nowrap transition-colors ${
              isActive ? 'text-slate-100 font-semibold' : 'text-slate-400 font-medium hover:text-slate-100'
            }`}
          >
            <Icon className={`w-4 h-4 ${isActive ? 'text-cyan-400' : ''}`} strokeWidth={1.8} />
            <span>{item.label}</span>
            <span
              aria-hidden="true"
              className={`absolute left-2 right-2 -bottom-px h-[2px] rounded-full transition-colors ${
                isActive ? 'bg-cyan-600' : 'bg-transparent'
              }`}
            />
          </button>
        );
      })}
    </nav>
  );
}
