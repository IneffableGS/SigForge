import React, { useMemo, useState } from 'react';

import { useI18n } from '../i18n';
import { useResearchRegistries, type DataUsageEntry } from '../hooks/useResearchRegistries';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag } from './ui/Tag';

/**
 * Governance · Data Usage Registry (#/governance/usage).
 * Migrated out of HypothesisValidationView so governance holdout isolation audit lives in one dedicated place.
 */
export const DataUsageRegistryView: React.FC<{}> = () => {
  const { t } = useI18n();
  const registries = useResearchRegistries();
  const [familyFilter, setFamilyFilter] = useState<string>('ALL');

  const items = registries.usage.items;
  const families = useMemo(() => Array.from(new Set(items.map(i => i.family))).sort(), [items]);
  const ongoingCount = useMemo(() => items.filter(i => !i.end).length, [items]);
  const filtered = useMemo(
    () => (familyFilter === 'ALL' ? items : items.filter(i => i.family === familyFilter)),
    [items, familyFilter],
  );

  return (
    <div className="space-y-7">
      <ScreenHead
        title={t('validation.usage.title')}
        lede={t('validation.usage.lede')}
      />

      <Readout>
        <ReadoutItem label={t('validation.programme.usageTitle', { n: items.length })} value={items.length} note={t('validation.programme.usageNote')} />
        <ReadoutItem label={t('validation.usage.familiesLabel')} value={families.length} note={families.join(', ') || '--'} />
        <ReadoutItem label={t('validation.usage.ongoingLabel')} value={ongoingCount} note={t('validation.usage.ongoingNote')} />
      </Readout>

      <Panel
        title={t('validation.programme.usageTitle', { n: filtered.length })}
        meta={t('validation.usage.meta')}
        actions={
          families.length > 1 ? (
            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                className={familyFilter === 'ALL' ? 'sf-btn sf-btn-primary text-[12px]' : 'sf-btn text-[12px]'}
                onClick={() => setFamilyFilter('ALL')}
              >
                {t('validation.usage.allFamilies')}
              </button>
              {families.map(f => (
                <button
                  key={f}
                  type="button"
                  className={familyFilter === f ? 'sf-btn sf-btn-primary text-[12px] font-code' : 'sf-btn text-[12px] font-code'}
                  onClick={() => setFamilyFilter(f)}
                >
                  {f}
                </button>
              ))}
            </div>
          ) : undefined
        }
      >
        {filtered.length === 0 ? (
          <p className="text-[13px] text-ink-3">
            {t('validation.programme.unavailable', { detail: registries.usage.detail ?? registries.usage.source })}
          </p>
        ) : (
          <ul className="sf-rows">
            {filtered.map((entry: DataUsageEntry) => (
              <li key={entry.id} className="py-3 first:pt-0 text-xs space-y-1">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-code font-semibold text-ink break-all">{entry.id}</span>
                  <Tag className="font-code">{entry.family}</Tag>
                </div>
                <div className="flex flex-wrap gap-x-3 text-[13px] text-ink-3">
                  <span>
                    {entry.start ?? t('validation.programme.unknownStart')} → {entry.end ?? t('validation.programme.ongoing')}
                  </span>
                  <span>
                    {entry.symbols === 'all'
                      ? t('validation.programme.allSymbols')
                      : entry.symbols.length > 4
                      ? `${entry.symbols.slice(0, 4).join(', ')} +${entry.symbols.length - 4}`
                      : entry.symbols.join(', ')}
                  </span>
                </div>
                {entry.used_by && <p className="text-[13px] text-ink-2 leading-relaxed">{entry.used_by}</p>}
                {entry.evidence_ref && <code className="block font-code text-[13px] text-ink-4 break-all">{entry.evidence_ref}</code>}
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
};
