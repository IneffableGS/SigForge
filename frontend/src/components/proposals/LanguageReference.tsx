import React from 'react';

import { useI18n, type MessageKey } from '../../i18n';
import {
  FIELD_FAMILIES,
  FIELD_NAMES,
  FUNCTION_KINDS,
  FUNCTION_NAMES,
  groupBy,
  isOneOf,
  type ProposalLanguage,
} from '../../utils/factorProposals';
import { isoDay } from '../../utils/researchObjects';
import { Code } from './shared';

/** The fields, functions, operators and limits the expression language offers, as the backend lists them. */
export const LanguageReference: React.FC<{ language: ProposalLanguage | null }> = ({ language }) => {
  const { t } = useI18n();
  if (!language) return <p className="text-[13px] text-ink-3">{t('proposals.reference.noLanguage')}</p>;

  const fieldText = (name: string, fallback: string) => (isOneOf(FIELD_NAMES, name) ? t(`proposals.field.${name}` as MessageKey) : fallback);
  const fnText = (name: string, fallback: string) => (isOneOf(FUNCTION_NAMES, name) ? t(`proposals.fn.${name}` as MessageKey) : fallback);
  const familyText = (f: string) => (isOneOf(FIELD_FAMILIES, f) ? t(`proposals.reference.family.${f}` as MessageKey) : f);
  const kindText = (k: string) => (isOneOf(FUNCTION_KINDS, k) ? t(`proposals.reference.kind.${k}` as MessageKey) : k);
  const fieldGroups = groupBy(language.fields, f => f.family, FIELD_FAMILIES);
  const fnGroups = groupBy(language.functions, f => f.kind, FUNCTION_KINDS);
  const lim = language.limits;

  return (
    <div className="min-w-0 space-y-4 text-[13px]">
      <p className="text-ink-3">{t('proposals.reference.meta', { set: language.expression_set })}</p>

      <section className="space-y-2">
        <p className="sf-subhead">{t('proposals.reference.fields')}</p>
        {fieldGroups.map(([family, fields]) => (
          <div key={family} className="space-y-1">
            <p className="m-0 text-ink-2">
              {familyText(family)}
              {language.family_start[family] && (
                <span className="text-ink-4"> · {t('proposals.reference.windowStart', { start: isoDay(language.family_start[family]), screen: isoDay(language.window_start[family]) })}</span>
              )}
            </p>
            <ul className="m-0 list-none space-y-0.5 p-0">
              {fields.map(f => (
                <li key={f.name} className="min-w-0 break-words">
                  <Code>{f.name}</Code> <span className="text-ink-3">{fieldText(f.name, f.description)}</span>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </section>

      <section className="space-y-2">
        <p className="sf-subhead">{t('proposals.reference.functions')}</p>
        {fnGroups.map(([kind, fns]) => (
          <div key={kind} className="space-y-1">
            <p className="m-0 text-ink-2">{kindText(kind)}</p>
            <ul className="m-0 list-none space-y-0.5 p-0">
              {fns.map(f => (
                <li key={f.name} className="min-w-0 break-words">
                  <Code>{f.name}</Code> <span className="text-ink-3">{fnText(f.name, f.description)}</span>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </section>

      <section className="space-y-1">
        <p className="sf-subhead">{t('proposals.reference.operators')}</p>
        <Code>{language.operators.map(o => (o === 'unary -' ? '-x' : o)).join('  ')}</Code>
      </section>

      <p className="text-ink-3">{t('proposals.reference.limits', { chars: lim.max_chars, nodes: lim.max_nodes, depth: lim.max_depth, window: lim.max_window })}</p>
    </div>
  );
};
