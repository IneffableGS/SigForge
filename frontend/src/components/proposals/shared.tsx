import React from 'react';
import { AlertTriangle } from 'lucide-react';

import type { MessageKey, TFunction } from '../../i18n';
import { isKnownCode, type Refusal } from '../../utils/factorProposals';

/** The label of a code the page has text for; an unknown code is shown as sent. */
export function codeLabel(t: TFunction, code: string | null | undefined): string {
  if (!code) return '--';
  return isKnownCode(code) ? t(`proposals.code.${code}` as MessageKey) : code;
}

/** A refusal in words: the label of its code, then the backend's own wording as secondary detail. */
export function refusalText(t: TFunction, r: Refusal): string {
  const label = r.code ? codeLabel(t, r.code) : `HTTP ${r.status}`;
  return r.message && r.message !== label ? `${label} (${r.message})` : label;
}

/** Headers and body of a JSON request. The path and the method stay literal at each apiFetch call site,
 *  where the frontend/backend contract test reads them. */
export const jsonBody = (body: unknown): Pick<RequestInit, 'headers' | 'body'> => ({
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
});

export const ErrorNotice: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div className="sf-notice" data-tone="down" role="alert">
    <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
    <span className="min-w-0 break-words">{children}</span>
  </div>
);

export const Facts: React.FC<{ rows: [React.ReactNode, React.ReactNode][] }> = ({ rows }) => (
  <dl className="m-0 grid grid-cols-[6.5rem_minmax(0,1fr)] gap-x-3 gap-y-2 text-[14px]">
    {rows.map(([label, value], i) => (
      <React.Fragment key={i}>
        <dt className="text-ink-4">{label}</dt>
        <dd className="m-0 min-w-0 break-words text-ink-2">{value}</dd>
      </React.Fragment>
    ))}
  </dl>
);

export const Code: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <code className="font-code text-[13px] text-ink-2 break-all">{children}</code>
);
