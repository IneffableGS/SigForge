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

// 量化交易核心论文库 (CHG-2026-11-014). Read-only: GET /api/research/literature(/{paper_id}).
// Literature is a prior, never evidence. Unverified content is labelled; missing values show "--".

const TONE_CLASS: Record<string, string> = {
  negative: 'bg-rose-950/60 text-rose-300 border-rose-800',
  active: 'bg-cyan-950/60 text-cyan-300 border-cyan-800',
  neutral: 'bg-slate-900 text-slate-400 border-slate-700',
};

const APPLICABILITY_LABEL: Record<string, string> = {
  direct: '直接适用于加密',
  analog: '类比迁移',
  'method-only': '方法论',
};

export const LiteratureLibraryView: React.FC = () => {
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
        <span>文献是先验，不是证据，不能替代 SigForge 的检验。{disclaimer ? ` ${disclaimer}` : ''}</span>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {[
          ['论文', summary?.papers],
          ['元数据已核实', summary?.metadata_verified],
          ['结论已核实', summary?.claims_verified],
          ['已关联 SigForge', summary?.linked_to_sigforge],
        ].map(([label, value]) => (
          <div key={String(label)} className="rounded-lg border border-slate-800 bg-slate-900/60 p-3">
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
            placeholder="标题 / 作者 / 期刊"
            className="bg-transparent px-2 py-1 text-slate-200 outline-none"
          />
        </div>
        <select value={filter.topic} onChange={(e) => setFilter({ ...filter, topic: e.target.value })}
                className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-slate-200">
          <option value="all">全部主题</option>
          {topics.map((t) => <option key={t} value={t}>{t} ({summary?.by_topic[t]})</option>)}
        </select>
        <select value={filter.applicability} onChange={(e) => setFilter({ ...filter, applicability: e.target.value })}
                className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-slate-200">
          <option value="all">全部适用性</option>
          {Object.entries(APPLICABILITY_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select value={filter.linked} onChange={(e) => setFilter({ ...filter, linked: e.target.value as LiteratureFilter['linked'] })}
                className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-slate-200">
          <option value="all">全部</option>
          <option value="linked">已关联 SigForge</option>
          <option value="unlinked">未关联</option>
        </select>
        <span className="text-slate-500">{shown.length} / {papers.length}</span>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-5">
        <div className="space-y-2 lg:col-span-3">
          {shown.map((p) => (
            <button
              key={p.paper_id}
              onClick={() => openPaper(p.paper_id)}
              className={`w-full rounded-lg border p-3 text-left transition-colors ${
                selected?.paper_id === p.paper_id ? 'border-cyan-700 bg-cyan-950/20' : 'border-slate-800 bg-slate-900/50 hover:border-slate-600'
              }`}
            >
              <div className="text-sm font-semibold text-slate-100">{p.title}</div>
              <div className="mt-0.5 text-[11px] text-slate-400">{formatCitation(p)}</div>
              <div className="mt-2 flex flex-wrap gap-1 text-[10px]">
                {p.topics.map((t) => <span key={t} className="rounded border border-slate-700 px-1.5 py-0.5 text-slate-400">{t}</span>)}
                <span className="rounded border border-indigo-800 px-1.5 py-0.5 text-indigo-300">
                  {APPLICABILITY_LABEL[p.crypto_applicability.level] ?? '--'}
                </span>
                {!p.claims_verified && <span className="rounded border border-amber-800 px-1.5 py-0.5 text-amber-300">结论未核实</span>}
                <span className={`rounded border px-1.5 py-0.5 ${TONE_CLASS[resultTone(p.sigforge_result)]}`}>{p.sigforge_result}</span>
              </div>
            </button>
          ))}
          {shown.length === 0 && <div className="text-xs text-slate-500">--</div>}
        </div>

        <div className="lg:col-span-2">
          {selected ? (
            <div className="space-y-3 rounded-lg border border-slate-800 bg-slate-900/60 p-4 text-xs text-slate-300">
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
              <div><span className="text-slate-500">主题：</span>{selected.topic_summary ?? '--'}</div>
              <div><span className="text-slate-500">适用性：</span>{selected.crypto_applicability.reason || '--'}</div>
              <div>
                <span className="text-slate-500">文中效应：</span>
                {selected.reported_effect ?? '--'}
                {!selected.claims_verified && <span className="ml-1 text-amber-300">（未核实）</span>}
              </div>
              <div>
                <div className="text-slate-500">SigForge 关联：</div>
                {selected.sigforge_refs.length === 0 ? '--' : (
                  <ul className="mt-1 space-y-0.5 font-mono text-[11px]">
                    {selected.sigforge_refs.map((r) => {
                      const ref = parseRef(r);
                      return <li key={r}><span className="text-slate-500">{ref.kind}</span> {ref.target}</li>;
                    })}
                  </ul>
                )}
                <div className="mt-1">结果：{selected.sigforge_result}</div>
              </div>
              <div>
                <div className="text-slate-500">笔记：</div>
                {selected.note_text ? (
                  <pre className="mt-1 max-h-96 overflow-auto whitespace-pre-wrap rounded bg-slate-950 p-2 font-sans text-[11px] text-slate-300">{selected.note_text}</pre>
                ) : '--'}
              </div>
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-slate-800 p-4 text-xs text-slate-500">选择一篇文献查看详情</div>
          )}
        </div>
      </div>
    </div>
  );
};
