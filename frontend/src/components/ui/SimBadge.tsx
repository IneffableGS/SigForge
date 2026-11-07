import React from 'react';
import { FlaskConical } from 'lucide-react';
import { useI18n } from '../../i18n';

/**
 * Iris marker for anything simulated, sandboxed or paper: never execution truth.
 * Iris is reserved for this meaning (see DESIGN.md "Colour roles").
 */
export const SimBadge: React.FC<{ label?: string; className?: string }> = ({ label, className = '' }) => {
  const { t } = useI18n();
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-indigo-950 text-indigo-300 ring-1 ring-indigo-800 text-[11px] font-semibold whitespace-nowrap ${className}`}
    >
      <FlaskConical className="w-3 h-3" aria-hidden="true" />
      {label ?? t('common.status.simulated')}
    </span>
  );
};
