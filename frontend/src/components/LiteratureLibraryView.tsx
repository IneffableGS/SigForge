import React, { useEffect, useMemo, useState } from 'react';

import { apiFetch } from '../utils/api';
import {
  entriesCitingPaper,
  filterPapers,
  formatCitation,
  parseRef,
  refHref,
  resultTone,
  type LiteratureFilter,
  type LiteraturePaper,
  type LiteratureSummary,
} from '../utils/literature';
import { useI18n, type MessageKey } from '../i18n';
import { useFactorCatalog } from '../hooks/useResearchObjects';
import { factorHref } from '../utils/researchObjects';
import { Go } from './ui/Go';
import { Panel } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag, type TagTone } from './ui/Tag';

// 量化交易核心论文库 (CHG-2026-11-014). Read-only: GET /api/research/literature(/{paper_id}).
// Literature is a prior, never evidence. Unverified content is labelled; missing values show "--".

const TONE_CLASS: Record<string, TagTone> = {
  negative: 'down',
  active: 'tide',
  neutral: 'neutral',
};

const APPLICABILITY = ['direct', 'analog', 'method-only'] as const;
const applicabilityKey = (level: string): MessageKey | null =>
  (APPLICABILITY as readonly string[]).includes(level) ? (`literature.applicability.${level}` as MessageKey) : null;

export const LiteratureLibraryView: React.FC = () => {
  const { t } = useI18n();
  const [papers, setPapers] = useState<LiteraturePaper[]>([]);
  const [summary, setSummary] = useState<LiteratureSummary | null>(null);
  const [disclaimer, setDisclaimer] = useState<string>('');
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<LiteratureFilter>({ topic: 'all', applicability: 'all', linked: 'all', query: '' });
  const [selected, setSelected] = useState<LiteraturePaper | null>(null);
  const catalog = useFactorCatalog();

  useEffect(() => {
    let alive = true;
    apiFetch('/api/research/literature')
      .then((res) => res.json())
      .then((body) => {
        if (!alive) return;
        setPapers(Array.isArray(body?.papers) ? body.papers : []);
        setSummary(body?.summary ?? null);
        setDisclaimer(String(body?.disclaimer ?? ''));
        setError(body?.detail ? String(body.detail) : null);
      })
      .catch((exc) => alive && setError(String(exc)));
    return () => {
      alive = false;
    };
  }, []);

  const openPaper = (paperId: string) => {
    apiFetch(`/api/research/literature/${encodeURIComponent(paperId)}`)
      .then((res) => res.json())
      .then((body) => setSelected(body?.paper ?? null))
      .catch(() => setSelected(null));
  };

  const shown = useMemo(() => filterPapers(papers, filter), [papers, filter]);
  const topics = useMemo(() => Object.keys(summary?.by_topic ?? {}), [summary]);

  return (
    <div className="space-y-6">
      <section className="sf-panel space-y-5">
        <div className="sf-notice" data-tone="warn">
          <span>{t('literature.priorNotEvidence')}{disclaimer ? ` ${disclaimer}` : ''}</span>
        </div>

        <Readout>
          <ReadoutItem lead label={t('literature.stat.papers')} value={summary?.papers ?? '--'} />
          <ReadoutItem label={t('literature.stat.metadataVerified')} value={summary?.metadata_verified ?? '--'} />
          <ReadoutItem label={t('literature.stat.claimsVerified')} value={summary?.claims_verified ?? '--'} />
          <ReadoutItem label={t('literature.stat.linked')} value={summary?.linked_to_sigforge ?? '--'} />
        </Readout>
      </section>

      {error && <div className="sf-notice break-all" data-tone="down">{error}</div>}

      <div className="flex flex-wrap items-center gap-2">
        <input
          value={filter.query}
          onChange={(e) => setFilter({ ...filter, query: e.target.value })}
          placeholder={t('literature.searchPlaceholder')}
          className="sf-field w-full sm:w-64"
        />
        <select value={filter.topic} onChange={(e) => setFilter({ ...filter, topic: e.target.value })}
                className="sf-field w-auto max-w-full">
          <option value="all">{t('literature.allTopics')}</option>
          {topics.map((tp) => <option key={tp} value={tp}>{tp} ({summary?.by_topic[tp]})</option>)}
        </select>
        <select value={filter.applicability} onChange={(e) => setFilter({ ...filter, applicability: e.target.value })}
                className="sf-field w-auto max-w-full">
          <option value="all">{t('literature.allApplicability')}</option>
          {APPLICABILITY.map((k) => <option key={k} value={k}>{t(`literature.applicability.${k}`)}</option>)}
        </select>
        <select value={filter.linked} onChange={(e) => setFilter({ ...filter, linked: e.target.value as LiteratureFilter['linked'] })}
                className="sf-field w-auto max-w-full">
          <option value="all">{t('literature.all')}</option>
          <option value="linked">{t('literature.linked')}</option>
          <option value="unlinked">{t('literature.unlinked')}</option>
        </select>
        <span className="text-xs tabular-nums text-ink-3">{shown.length} / {papers.length}</span>
      </div>

      <div className="grid grid-cols-1 items-start gap-7 lg:grid-cols-5">
        <Panel className="min-w-0 lg:col-span-3" marks={false}>
          <div className="sf-rows">
            {shown.map((p) => (
              <button
                key={p.paper_id}
                onClick={() => openPaper(p.paper_id)}
                className={`block w-full px-2 py-3 text-left transition-colors ${
                  selected?.paper_id === p.paper_id ? 'bg-tide-soft' : 'hover:bg-hover'
                }`}
              >
                <div className="text-sm font-semibold text-ink">{p.title}</div>
                <div className="mt-0.5 text-[13px] text-ink-3">{formatCitation(p)}</div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {p.topics.map((tp) => <Tag key={tp}>{tp}</Tag>)}
                  <Tag>
                    {(() => { const k = applicabilityKey(p.crypto_applicability.level); return k ? t(k) : '--'; })()}
                  </Tag>
                  {!p.claims_verified && <Tag tone="warn">{t('literature.claimsUnverified')}</Tag>}
                  <Tag tone={TONE_CLASS[resultTone(p.sigforge_result)]}>{p.sigforge_result}</Tag>
                </div>
              </button>
            ))}
            {shown.length === 0 && (
              <div className="sf-empty">{papers.length ? t('literature.noMatch') : t('literature.empty')}</div>
            )}
          </div>
        </Panel>

        <div className="min-w-0 lg:col-span-2">
          {selected ? (
            <Panel className="space-y-3 text-xs text-ink-2" title={selected.title} marks={false}>
              <div>{formatCitation(selected)}</div>
              {selected.url && (
                <a href={selected.url} target="_blank" rel="noreferrer" className="inline-flex break-all text-tide hover:underline">
                  {selected.doi ?? selected.url}
                </a>
              )}
              <div><span className="text-ink-4">{t('literature.topic')}</span>{selected.topic_summary ?? '--'}</div>
              <div><span className="text-ink-4">{t('literature.applicabilityLabel')}</span>{selected.crypto_applicability.reason || '--'}</div>
              <div>
                <div className="text-ink-4">{t('literature.factors')}</div>
                {catalog.data === null ? '--' : (() => {
                  const cited = entriesCitingPaper(catalog.data.entries, selected.paper_id);
                  return cited.length === 0 ? '--' : (
                    <ul className="mt-1 space-y-0.5 font-code text-[12px]">
                      {cited.map((e) => (
                        <li key={e.id} className="break-all">
                          <Go to={factorHref(e.id)} arrow={false} wrap>{e.id}</Go>
                        </li>
                      ))}
                    </ul>
                  );
                })()}
              </div>
              <div>
                <span className="text-ink-4">{t('literature.reportedEffect')}</span>
                {selected.reported_effect ?? '--'}
                {!selected.claims_verified && <span className="ml-1 text-warn">{t('literature.unverified')}</span>}
              </div>
              <div>
                <div className="text-ink-4">{t('literature.refs')}</div>
                {selected.sigforge_refs.length === 0 ? '--' : (
                  <ul className="mt-1 space-y-0.5 font-code text-[12px]">
                    {selected.sigforge_refs.map((r) => {
                      const ref = parseRef(r);
                      const href = refHref(r);
                      return (
                        <li key={r} className="break-all">
                          <span className="text-ink-4">{ref.kind}</span>{' '}
                          {href ? <Go to={href} arrow={false} wrap>{ref.target}</Go> : ref.target}
                        </li>
                      );
                    })}
                  </ul>
                )}
                <div className="mt-1">{t('literature.result', { result: selected.sigforge_result })}</div>
              </div>
              <div>
                <div className="text-ink-4">{t('literature.notes')}</div>
                {selected.note_text ? (
                  <pre className="sf-well mt-1 max-h-96 overflow-auto whitespace-pre-wrap font-sans text-[13px] text-ink-2">{selected.note_text}</pre>
                ) : '--'}
              </div>
            </Panel>
          ) : (
            <div className="sf-empty">{t('literature.selectHint')}</div>
          )}
        </div>
      </div>
    </div>
  );
};
