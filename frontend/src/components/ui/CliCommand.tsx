import React, { useState } from 'react';
import { Check, Copy } from 'lucide-react';

import { useI18n } from '../../i18n';

/** A CLI command the owner runs themself (approval, validation): shown verbatim with a copy button. */
export const CliCommand: React.FC<{ command: string }> = ({ command }) => {
  const { t } = useI18n();
  const [copied, setCopied] = useState(false);
  return (
    <div className="flex items-start gap-2">
      <code className="sf-well flex-1 min-w-0 font-code text-[12px] text-ink [overflow-wrap:anywhere]">{command}</code>
      <button
        type="button"
        onClick={() => {
          void navigator.clipboard?.writeText(command).then(() => {
            setCopied(true);
            window.setTimeout(() => setCopied(false), 2000);
          });
        }}
        className="sf-btn sf-btn-quiet sf-btn-sm shrink-0"
        title={copied ? t('pager.copied') : t('pager.copy')}
        aria-label={copied ? t('pager.copied') : t('pager.copy')}
      >
        {copied ? <Check className="w-3.5 h-3.5" aria-hidden="true" /> : <Copy className="w-3.5 h-3.5" aria-hidden="true" />}
      </button>
    </div>
  );
};
