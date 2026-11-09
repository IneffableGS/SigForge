import React, { useEffect, useMemo, useState } from 'react';
import { BookMarked, ExternalLink, Search, ShieldAlert } from 'lucide-react';

import { apiFetch } from '../utils/api';
import {
  filterPapers,
  formatCitation,
  parseRef,
  resultTone,
  type LiteratureFilter,
  type LiteraturePaper,
  type LiteratureSummary,
} from '../utils/literature';
import { useI18n, type MessageKey } from '../i18n';

// 量化交易核心论文库 (CHG-2026-11-014). Read-only: GET /api/research/literature(/{paper_id}).
// Literature is a prior, never evidence. Unverified content is labelled; missing values show "--".

const TONE_CLASS: Record<string, string> = {
  negative: 'bg-rose-950/60 text-rose-300 border-rose-800',
  active: 'bg-cyan-950/60 text-cyan-300 border-cyan-800',
  neutral: 'bg-slate-900 text-slate-400 border-slate-700',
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
    <div className="space-y-4">
      <div className="flex items-start space-x-2 rounded-lg border border-amber-800 bg-amber-950/30 p-3 text-xs text-amber-200">
        <ShieldAlert className="mt-0.5 h-4 w-4 flex-none" />
        <span>{t('literature.priorNotEvidence')}{disclaimer ? ` ${disclaimer}` : ''}</span>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {[
          [t('literature.stat.papers'), summary?.papers],
          [t('literature.stat.metadataVerified'), summary?.metadata_verified],
          [t('literature.stat.claimsVerified'), summary?.claims_verified],
          [t('literature.stat.linked'), summary?.linked_to_sigforge],
        ].map(([label, value]) => (
          <div key={String(label)} className="rounded-xl border border-slate-800 bg-surface shadow-sm p-4">
            <div className="text-[11px] text-slate-500">{label}</div>
            <div className="font-mono text-lg text-slate-200">{value ?? '--'}</div>
          </div>
        ))}
      </div>

      {error && <div className="rounded border border-rose-800 bg-rose-950/40 p-2 text-xs text-rose-300">{error}</div>}

      <div className="flex flex-wrap items-center gap-2 text-xs">
        <div className="flex items-center rounded border border-slate-700 bg-slate-900 px-2">
          <Search className="h-3.5 w-3.5 text-slate-500" />
          <input
            value={filter.query}
            onChange={(e) => setFilter({ ...filter, query: e.target.value })}
            placeholder={t('literature.searchPlaceholder')}
            className="bg-transparent px-2 py-1 text-slate-200 outline-none"
          />
        </div>
        <select value={filter.topic} onChange={(e) => setFilter({ ...filter, topic: e.target.value })}
                className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-slate-200">
          <option value="all">{t('literature.allTopics')}</option>
          {topics.map((tp) => <option key={tp} value={tp}>{tp} ({summary?.by_topic[tp]})</option>)}
        </select>
        <select value={filter.applicability} onChange={(e) => setFilter({ ...filter, applicability: e.target.value })}
                className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-slate-200">
          <option value="all">{t('literature.allApplicability')}</option>
          {APPLICABILITY.map((k) => <option key={k} value={k}>{t(`literature.applicability.${k}`)}</option>)}
        </select>
        <select value={filter.linked} onChange={(e) => setFilter({ ...filter, linked: e.target.value as LiteratureFilter['linked'] })}
                className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-slate-200">
          <option value="all">{t('literature.all')}</option>
          <option value="linked">{t('literature.linked')}</option>
          <option value="unlinked">{t('literature.unlinked')}</option>
        </select>
        <span className="text-slate-500">{shown.length} / {papers.length}</span>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-5">
        <div className="space-y-2 lg:col-span-3">
          {shown.map((p) => (
            <button
              key={p.paper_id}
              onClick={() => openPaper(p.paper_id)}
              className={`w-full rounded-xl border p-4 text-left transition-colors ${
                selected?.paper_id === p.paper_id ? 'border-cyan-700 bg-cyan-950/20' : 'border-slate-800 bg-surface hover:border-slate-600'
              }`}
            >
              <div className="text-sm font-semibold text-slate-100">{p.title}</div>
              <div className="mt-0.5 text-[11px] text-slate-400">{formatCitation(p)}</div>
              <div className="mt-2 flex flex-wrap gap-1 text-[11px]">
                {p.topics.map((tp) => <span key={tp} className="rounded border border-slate-700 px-1.5 py-0.5 text-slate-400">{tp}</span>)}
                <span className="rounded border border-slate-700 px-1.5 py-0.5 text-slate-300">
                  {(() => { const k = applicabilityKey(p.crypto_applicability.level); return k ? t(k) : '--'; })()}
                </span>
                {!p.claims_verified && <span className="rounded border border-amber-800 px-1.5 py-0.5 text-amber-300">{t('literature.claimsUnverified')}</span>}
                <span className={`rounded border px-1.5 py-0.5 ${TONE_CLASS[resultTone(p.sigforge_result)]}`}>{p.sigforge_result}</span>
              </div>
            </button>
          ))}
          {shown.length === 0 && (
            <div className="py-6 text-center text-xs text-slate-400">{papers.length ? t('literature.noMatch') : t('literature.empty')}</div>
          )}
        </div>

        <div className="lg:col-span-2">
          {selected ? (
            <div className="space-y-3 rounded-xl border border-slate-800 bg-surface shadow-xl p-5 text-xs text-slate-300">
              <div className="flex items-start space-x-2">
                <BookMarked className="mt-0.5 h-4 w-4 text-cyan-400" />
                <div className="text-sm font-semibold text-slate-100">{selected.title}</div>
              </div>
              <div>{formatCitation(selected)}</div>
              {selected.url && (
                <a href={selected.url} target="_blank" rel="noreferrer" className="inline-flex items-center text-cyan-400 hover:underline">
                  {selected.doi ?? selected.url} <ExternalLink className="ml-1 h-3 w-3" />
                </a>
              )}
              <div><span className="text-slate-500">{t('literature.topic')}</span>{selected.topic_summary ?? '--'}</div>
              <div><span className="text-slate-500">{t('literature.applicabilityLabel')}</span>{selected.crypto_applicability.reason || '--'}</div>
              <div>
                <span className="text-slate-500">{t('literature.reportedEffect')}</span>
                {selected.reported_effect ?? '--'}
                {!selected.claims_verified && <span className="ml-1 text-amber-300">{t('literature.unverified')}</span>}
              </div>
              <div>
                <div className="text-slate-500">{t('literature.refs')}</div>
                {selected.sigforge_refs.length === 0 ? '--' : (
                  <ul className="mt-1 space-y-0.5 font-mono text-[11px]">
                    {selected.sigforge_refs.map((r) => {
                      const ref = parseRef(r);
                      return <li key={r}><span className="text-slate-500">{ref.kind}</span> {ref.target}</li>;
                    })}
                  </ul>
                )}
                <div className="mt-1">{t('literature.result', { result: selected.sigforge_result })}</div>
              </div>
              <div>
                <div className="text-slate-500">{t('literature.notes')}</div>
                {selected.note_text ? (
                  <pre className="mt-1 max-h-96 overflow-auto whitespace-pre-wrap rounded bg-slate-950 p-2 font-sans text-[11px] text-slate-300">{selected.note_text}</pre>
                ) : '--'}
              </div>
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-slate-800 p-4 text-xs text-slate-500">{t('literature.selectHint')}</div>
          )}
        </div>
      </div>
    </div>
  );
};
