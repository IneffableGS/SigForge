import React, { useMemo, useState } from 'react';
import { BookOpen, ChevronDown, ChevronUp, FileText, Search } from 'lucide-react';

import { useI18n, type MessageKey } from '../i18n';
import { apiFetch } from '../utils/api';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag, type TagTone } from './ui/Tag';

type EntryScope = 'session' | 'history';
type ScopeFilter = 'all' | EntryScope;
type EntryStatus = 'done' | 'partial' | 'historical';

interface ChangelogEntryDef {
  id: string;
  scope: EntryScope;
  status: EntryStatus;
  titleKey: MessageKey;
  dateKey: MessageKey;
  tagKey: MessageKey;
  summaryKey: MessageKey;
  bulletsKey: MessageKey;
  pathsKey: MessageKey;
  verifyKey: MessageKey;
}

const CHANGELOG_ENTRIES: readonly ChangelogEntryDef[] = [
  {
    id: 'session-t9',
    scope: 'session',
    status: 'partial',
    titleKey: 'changelog.entries.t9Title',
    dateKey: 'changelog.entries.t9Date',
    tagKey: 'changelog.entries.t9Tag',
    summaryKey: 'changelog.entries.t9Summary',
    bulletsKey: 'changelog.entries.t9Bullets',
    pathsKey: 'changelog.entries.t9Paths',
    verifyKey: 'changelog.entries.t9Verify',
  },
  {
    id: 'session-t8',
    scope: 'session',
    status: 'partial',
    titleKey: 'changelog.entries.t8Title',
    dateKey: 'changelog.entries.t8Date',
    tagKey: 'changelog.entries.t8Tag',
    summaryKey: 'changelog.entries.t8Summary',
    bulletsKey: 'changelog.entries.t8Bullets',
    pathsKey: 'changelog.entries.t8Paths',
    verifyKey: 'changelog.entries.t8Verify',
  },
  {
    id: 'session-t7',
    scope: 'session',
    status: 'partial',
    titleKey: 'changelog.entries.t7Title',
    dateKey: 'changelog.entries.t7Date',
    tagKey: 'changelog.entries.t7Tag',
    summaryKey: 'changelog.entries.t7Summary',
    bulletsKey: 'changelog.entries.t7Bullets',
    pathsKey: 'changelog.entries.t7Paths',
    verifyKey: 'changelog.entries.t7Verify',
  },
  {
    id: 'session-t6',
    scope: 'session',
    status: 'done',
    titleKey: 'changelog.entries.t6Title',
    dateKey: 'changelog.entries.t6Date',
    tagKey: 'changelog.entries.t6Tag',
    summaryKey: 'changelog.entries.t6Summary',
    bulletsKey: 'changelog.entries.t6Bullets',
    pathsKey: 'changelog.entries.t6Paths',
    verifyKey: 'changelog.entries.t6Verify',
  },
  {
    id: 'session-t5',
    scope: 'session',
    status: 'partial',
    titleKey: 'changelog.entries.t5Title',
    dateKey: 'changelog.entries.t5Date',
    tagKey: 'changelog.entries.t5Tag',
    summaryKey: 'changelog.entries.t5Summary',
    bulletsKey: 'changelog.entries.t5Bullets',
    pathsKey: 'changelog.entries.t5Paths',
    verifyKey: 'changelog.entries.t5Verify',
  },
  {
    id: 'session-t4',
    scope: 'session',
    status: 'done',
    titleKey: 'changelog.entries.t4Title',
    dateKey: 'changelog.entries.t4Date',
    tagKey: 'changelog.entries.t4Tag',
    summaryKey: 'changelog.entries.t4Summary',
    bulletsKey: 'changelog.entries.t4Bullets',
    pathsKey: 'changelog.entries.t4Paths',
    verifyKey: 'changelog.entries.t4Verify',
  },
  {
    id: 'session-t3',
    scope: 'session',
    status: 'partial',
    titleKey: 'changelog.entries.t3Title',
    dateKey: 'changelog.entries.t3Date',
    tagKey: 'changelog.entries.t3Tag',
    summaryKey: 'changelog.entries.t3Summary',
    bulletsKey: 'changelog.entries.t3Bullets',
    pathsKey: 'changelog.entries.t3Paths',
    verifyKey: 'changelog.entries.t3Verify',
  },
  {
    id: 'session-t2',
    scope: 'session',
    status: 'partial',
    titleKey: 'changelog.entries.t2Title',
    dateKey: 'changelog.entries.t2Date',
    tagKey: 'changelog.entries.t2Tag',
    summaryKey: 'changelog.entries.t2Summary',
    bulletsKey: 'changelog.entries.t2Bullets',
    pathsKey: 'changelog.entries.t2Paths',
    verifyKey: 'changelog.entries.t2Verify',
  },
  {
    id: 'session-t1',
    scope: 'session',
    status: 'done',
    titleKey: 'changelog.entries.t1Title',
    dateKey: 'changelog.entries.t1Date',
    tagKey: 'changelog.entries.t1Tag',
    summaryKey: 'changelog.entries.t1Summary',
    bulletsKey: 'changelog.entries.t1Bullets',
    pathsKey: 'changelog.entries.t1Paths',
    verifyKey: 'changelog.entries.t1Verify',
  },
  {
    id: 'history-h1',
    scope: 'history',
    status: 'historical',
    titleKey: 'changelog.entries.h1Title',
    dateKey: 'changelog.entries.h1Date',
    tagKey: 'changelog.entries.h1Tag',
    summaryKey: 'changelog.entries.h1Summary',
    bulletsKey: 'changelog.entries.h1Bullets',
    pathsKey: 'changelog.entries.h1Paths',
    verifyKey: 'changelog.entries.h1Verify',
  },
  {
    id: 'history-h2',
    scope: 'history',
    status: 'historical',
    titleKey: 'changelog.entries.h2Title',
    dateKey: 'changelog.entries.h2Date',
    tagKey: 'changelog.entries.h2Tag',
    summaryKey: 'changelog.entries.h2Summary',
    bulletsKey: 'changelog.entries.h2Bullets',
    pathsKey: 'changelog.entries.h2Paths',
    verifyKey: 'changelog.entries.h2Verify',
  },
  {
    id: 'history-h3',
    scope: 'history',
    status: 'historical',
    titleKey: 'changelog.entries.h3Title',
    dateKey: 'changelog.entries.h3Date',
    tagKey: 'changelog.entries.h3Tag',
    summaryKey: 'changelog.entries.h3Summary',
    bulletsKey: 'changelog.entries.h3Bullets',
    pathsKey: 'changelog.entries.h3Paths',
    verifyKey: 'changelog.entries.h3Verify',
  },
];

function statusTone(status: EntryStatus): TagTone {
  if (status === 'done') return 'up';
  if (status === 'partial') return 'warn';
  return 'neutral';
}

function statusLabelKey(status: EntryStatus): MessageKey {
  if (status === 'done') return 'changelog.status.done';
  if (status === 'partial') return 'changelog.status.partial';
  return 'changelog.status.historical';
}

export const ChangelogView: React.FC = () => {
  const { t } = useI18n();
  const [scope, setScope] = useState<ScopeFilter>('all');
  const [query, setQuery] = useState('');
  const [rawOpen, setRawOpen] = useState(false);
  const [rawLoading, setRawLoading] = useState(false);
  const [rawContent, setRawContent] = useState<string | null>(null);
  const [rawUpdatedAt, setRawUpdatedAt] = useState<string | null>(null);
  const [rawUnavailable, setRawUnavailable] = useState(false);

  const resolvedEntries = useMemo(
    () =>
      CHANGELOG_ENTRIES.map(def => ({
        ...def,
        title: t(def.titleKey),
        date: t(def.dateKey),
        tag: t(def.tagKey),
        summary: t(def.summaryKey),
        bullets: t(def.bulletsKey),
        paths: t(def.pathsKey),
        verify: t(def.verifyKey),
      })),
    [t],
  );

  const visibleEntries = useMemo(() => {
    const q = query.trim().toLowerCase();
    return resolvedEntries.filter(item => {
      if (scope !== 'all' && item.scope !== scope) return false;
      if (!q) return true;
      const haystack = `${item.title} ${item.date} ${item.tag} ${item.summary} ${item.bullets} ${item.paths} ${item.verify}`.toLowerCase();
      return haystack.includes(q);
    });
  }, [resolvedEntries, scope, query]);

  const toggleRawDoc = async () => {
    if (rawOpen) {
      setRawOpen(false);
      return;
    }
    setRawOpen(true);
    if (rawContent !== null || rawUnavailable) return;
    setRawLoading(true);
    try {
      const res = await apiFetch('/api/docs/development-log');
      if (!res.ok) {
        setRawUnavailable(true);
        return;
      }
      const data = await res.json();
      if (typeof data?.content === 'string') {
        setRawContent(data.content);
        setRawUpdatedAt(typeof data?.updatedAt === 'string' ? data.updatedAt : null);
      } else {
        setRawUnavailable(true);
      }
    } catch {
      setRawUnavailable(true);
    } finally {
      setRawLoading(false);
    }
  };

  return (
    <div className="space-y-6 min-w-0" data-testid="changelog-view">
      <ScreenHead title={t('changelog.title')} lede={t('changelog.subtitle')}>
        <Readout label={t('changelog.title')}>
          <ReadoutItem
            lead
            label={t('changelog.readout.latest')}
            value={t('changelog.readout.latestValue')}
            note={t('changelog.readout.latestNote')}
          />
          <ReadoutItem
            label={t('changelog.readout.themes')}
            value={t('changelog.readout.themesValue')}
            note={t('changelog.readout.themesNote')}
          />
          <ReadoutItem
            label={t('changelog.readout.verification')}
            value={t('changelog.readout.verificationValue')}
            note={t('changelog.readout.verificationNote')}
            tone="up"
          />
          <ReadoutItem
            label={t('changelog.readout.boundary')}
            value={t('changelog.readout.boundaryValue')}
            note={t('changelog.readout.boundaryNote')}
            tone="warn"
          />
        </Readout>
      </ScreenHead>

      <Panel
        title={t('changelog.delivery.title')}
        meta={t('changelog.delivery.meta')}
        marks
      >
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="rounded-lg border border-line bg-surface p-4 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-[13px] font-semibold text-ink">{t('changelog.delivery.doneTitle')}</h4>
              <Tag tone="up">{t('changelog.status.done')}</Tag>
            </div>
            <p className="text-[13px] text-ink-2 leading-relaxed">{t('changelog.delivery.doneItems')}</p>
          </div>
          <div className="rounded-lg border border-line bg-surface p-4 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-[13px] font-semibold text-ink">{t('changelog.delivery.blockedTitle')}</h4>
              <Tag tone="down">{t('changelog.status.blocked')}</Tag>
            </div>
            <p className="text-[13px] text-ink-2 leading-relaxed">{t('changelog.delivery.blockedItems')}</p>
          </div>
          <div className="rounded-lg border border-line bg-surface p-4 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-[13px] font-semibold text-ink">{t('changelog.delivery.pendingTitle')}</h4>
              <Tag tone="warn">{t('changelog.status.pending')}</Tag>
            </div>
            <p className="text-[13px] text-ink-2 leading-relaxed">{t('changelog.delivery.pendingItems')}</p>
          </div>
        </div>
        <p className="mt-4 pt-3 border-t border-line text-xs text-ink-3 font-code leading-relaxed">
          {t('changelog.delivery.syncNote')}
        </p>
      </Panel>

      <Panel
        title={t('changelog.rawDoc.title')}
        meta={t('changelog.rawDoc.meta')}
        actions={
          <button
            type="button"
            onClick={toggleRawDoc}
            className="sf-btn sf-btn-secondary"
            data-testid="changelog-raw-toggle"
          >
            <FileText className="w-4 h-4" aria-hidden="true" />
            <span>{rawOpen ? t('changelog.rawDoc.close') : t('changelog.rawDoc.open')}</span>
            {rawOpen ? <ChevronUp className="w-3.5 h-3.5" aria-hidden="true" /> : <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />}
          </button>
        }
      >
        {rawOpen && (
          <div className="space-y-2">
            {rawLoading && <p className="text-xs text-ink-3">{t('changelog.rawDoc.loading')}</p>}
            {!rawLoading && rawUnavailable && (
              <p className="text-xs text-warn" role="status">{t('changelog.rawDoc.unavailable')}</p>
            )}
            {!rawLoading && rawContent && (
              <>
                {rawUpdatedAt && (
                  <p className="text-xs text-ink-4 font-code">
                    {t('changelog.rawDoc.updatedAt', { time: rawUpdatedAt.replace('T', ' ').slice(0, 19) })}
                  </p>
                )}
                <pre className="max-h-[460px] overflow-auto rounded-lg border border-line bg-canvas p-4 text-xs font-code text-ink-2 whitespace-pre-wrap leading-relaxed">
                  {rawContent}
                </pre>
              </>
            )}
          </div>
        )}
      </Panel>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="sf-seg" role="group" aria-label={t('changelog.title')}>
          {(['all', 'session', 'history'] as const).map(item => (
            <button
              key={item}
              type="button"
              aria-pressed={scope === item}
              onClick={() => setScope(item)}
            >
              {t(`changelog.filters.${item}` as MessageKey)}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-3 min-w-0">
          <div className="relative min-w-[240px]">
            <Search className="w-3.5 h-3.5 text-ink-4 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
            <input
              type="search"
              value={query}
              onChange={e => setQuery(e.target.value)}
              placeholder={t('changelog.filters.searchPlaceholder')}
              aria-label={t('changelog.filters.searchPlaceholder')}
              className="sf-field pl-8 text-[13px]"
            />
          </div>
          <span className="text-xs text-ink-4 font-code whitespace-nowrap">
            {t('changelog.filters.count', { shown: visibleEntries.length, total: resolvedEntries.length })}
          </span>
        </div>
      </div>

      {visibleEntries.length === 0 ? (
        <p className="sf-empty">{t('changelog.filters.empty')}</p>
      ) : (
        <div className="space-y-4">
          {visibleEntries.map(entry => (
            <Panel
              key={entry.id}
              title={entry.title}
              meta={entry.summary}
              marks
              actions={
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-code text-ink-4">{entry.date}</span>
                  <Tag tone="tide">{entry.tag}</Tag>
                  <Tag tone={statusTone(entry.status)}>{t(statusLabelKey(entry.status))}</Tag>
                </div>
              }
            >
              <div className="space-y-3 text-[13px]">
                <div>
                  <div className="text-xs font-medium text-ink-4 mb-1 flex items-center gap-1.5">
                    <BookOpen className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>{t('changelog.labels.highlights')}</span>
                  </div>
                  <p className="text-ink-2 leading-relaxed">{entry.bullets}</p>
                </div>
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 pt-3 border-t border-line text-xs">
                  <div>
                    <div className="text-ink-4 mb-0.5">{t('changelog.labels.paths')}</div>
                    <div className="font-code text-ink-2 break-words">{entry.paths}</div>
                  </div>
                  <div>
                    <div className="text-ink-4 mb-0.5">{t('changelog.labels.verification')}</div>
                    <div className="text-ink-2">{entry.verify}</div>
                  </div>
                </div>
              </div>
            </Panel>
          ))}
        </div>
      )}
    </div>
  );
};

export default ChangelogView;
