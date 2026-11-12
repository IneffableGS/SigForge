import React from 'react';
import { ArrowRight } from 'lucide-react';

import { useI18n } from '../../i18n';

/**
 * One line under a screen title: which stage of the research main line this screen is, what the stage takes
 * and what it leaves. The same three facts on every screen of the two research workbenches, so the main line
 * reads the same way wherever the owner lands.
 */
export const StageLine: React.FC<{ stage: string; input: string; output: string }> = ({ stage, input, output }) => {
  const { t } = useI18n();
  return (
    <p className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1 text-[13px] leading-[1.5] text-ink-3">
      <span className="font-medium text-tide whitespace-nowrap">{stage}</span>
      <span>
        <span className="text-ink-4">{t('common.stage.input')}</span>
        {input}
      </span>
      <ArrowRight className="w-3.5 h-3.5 shrink-0 self-center text-ink-4" aria-hidden="true" />
      <span>
        <span className="text-ink-4">{t('common.stage.output')}</span>
        {output}
      </span>
    </p>
  );
};
