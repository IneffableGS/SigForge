/**
 * Hypothesis lifecycle (read-only), over the /api/lifecycle/* bridge:
 * - Falsification memory (killed hypotheses) with a real memory check of a candidate source
 * - Hypothesis drafts awaiting `sf alpha approve` (approval is a CLI-only governance write)
 * The decay and model-lifecycle panels, which never had data, were removed 2026-11-11 (CHG-2026-11-066).
 */

import React, { useEffect, useState } from 'react';
import { CheckCircle2, RefreshCw, XCircle } from 'lucide-react';

import type {
  ExperimentRecommendation,
  FalsificationKnowledgeEntry,
  SourceExhaustion,
} from '../server/contracts/strategyLifecycle';
import { formatNum, NO_DATA } from '../utils/math';
import { apiFetch } from '../utils/api';
import { DRAFT_REGIMES, EMPTY_DRAFT, draftBody, errorDetail, parseDraftResult, type DraftResult } from '../utils/alphaDrafts';
import { useI18n, type MessageKey } from '../i18n';
import { CliCommand } from './ui/CliCommand';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag } from './ui/Tag';

const time = (iso: string | null | undefined) => (iso ? iso.replace('T', ' ').slice(0, 19) : NO_DATA);
const text = (v: unknown): string | null => (typeof v === 'string' && v ? v : null);

interface Sources {
  kb: string | null;
  recs: string | null;
}

/**
 * `embedded`: rendered inside another screen (the scorecard), which owns the h2; refresh moves into the readout.
 * `reloadToken`: bump it to re-read (the scorecard does after filing a draft).
 */
export const StrategyLifecycleView: React.FC<{ embedded?: boolean; reloadToken?: number }> = ({ embedded = false, reloadToken = 0 }) => {
  const { t } = useI18n();
  const [knowledgeBase, setKnowledgeBase] = useState<FalsificationKnowledgeEntry[]>([]);
  const [exhaustion, setExhaustion] = useState<SourceExhaustion[]>([]);
  const [recommendations, setRecommendations] = useState<ExperimentRecommendation[]>([]);
  const [sources, setSources] = useState<Sources>({ kb: null, recs: null });
  const [loading, setLoading] = useState<boolean>(true);

  // Memory check of a candidate (source, regime): the backend's check_draft_against_memory, nothing saved.
  const [testSource, setTestSource] = useState<string>('');
  const [testRegime, setTestRegime] = useState<string>('all');
  const [testing, setTesting] = useState(false);
  const [check, setCheck] = useState<DraftResult | null>(null);
  const [checkError, setCheckError] = useState<string | null>(null);

  const fetchLifecycleData = async () => {
    setLoading(true);
    const read = async (request: Promise<Response>) => {
      try {
        const res = await request;
        return res.ok ? await res.json() : { source: `HTTP ${res.status}` };
      } catch (e) {
        return { source: e instanceof Error ? e.message : String(e) };
      }
    };
    const [kb, recs] = await Promise.all([
      read(apiFetch('/api/lifecycle/knowledge-base')),
      read(apiFetch('/api/lifecycle/recommendations')),
    ]);
    setKnowledgeBase(Array.isArray(kb?.knowledge) ? kb.knowledge : []);
    setExhaustion(Array.isArray(kb?.sources_exhausted) ? kb.sources_exhausted : []);
    setRecommendations(Array.isArray(recs?.recommendations) ? recs.recommendations : []);
    setSources({
      kb: [text(kb?.source), text(kb?.detail)].filter(Boolean).join(': ') || null,
      recs: [text(recs?.source), text(recs?.detail)].filter(Boolean).join(': ') || null,
    });
    setLoading(false);
  };

  useEffect(() => {
    void fetchLifecycleData();
  }, [reloadToken]);

  const runMemoryCheck = async (e: React.FormEvent) => {
    e.preventDefault();
    setTesting(true);
    setCheckError(null);
    try {
      const res = await apiFetch('/api/lifecycle/drafts', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(draftBody({ ...EMPTY_DRAFT, source: testSource, regime: testRegime }, true)),
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        setCheck(null);
        setCheckError(errorDetail(res.status, body));
        return;
      }
      setCheck(parseDraftResult(body));
    } catch (err) {
      setCheckError(err instanceof Error ? err.message : String(err));
    } finally {
      setTesting(false);
    }
  };

  const refreshButton = (
    <button type="button" onClick={() => void fetchLifecycleData()} disabled={loading} className="sf-btn sf-btn-secondary">
      <RefreshCw className={`w-4 h-4 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
      <span>{t('lifecycle.refresh')}</span>
    </button>
  );

  const pending = recommendations.filter(r => r.approval_status === 'PENDING_HUMAN_APPROVAL');

  const hud = (
    <Readout label={t('lifecycle.title')} action={embedded ? refreshButton : undefined}>
      <ReadoutItem
        lead
        label={t('lifecycle.hud.memory')}
        value={t('lifecycle.hud.entries', { n: knowledgeBase.length })}
        note={t('lifecycle.hud.exhausted', { n: exhaustion.filter(s => s.exhausted).length })}
      />
      <ReadoutItem label={t('lifecycle.hud.drafts')} value={t('lifecycle.hud.pending', { n: pending.length })} note={t('lifecycle.hud.draftsNote')} />
    </Readout>
  );

  return (
    <div className="space-y-7">
      {!embedded ? (
        <ScreenHead title={t('lifecycle.title')} lede={t('lifecycle.subtitle')} actions={refreshButton}>
          {hud}
        </ScreenHead>
      ) : (
        <Panel title={t('lifecycle.title')} meta={t('lifecycle.subtitle')}>
          {hud}
        </Panel>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-7">
        {/* Falsification memory: killed hypotheses + a real memory check */}
        <Panel title={t('lifecycle.kb.title')} meta={t('lifecycle.kb.desc')} className="space-y-4">
          {!knowledgeBase.length ? (
            <div className="sf-empty">{t('lifecycle.emptyFrom.kb', { source: sources.kb ?? NO_DATA })}</div>
          ) : (
            <ul className="sf-rows max-h-80 overflow-y-auto pr-1">
              {knowledgeBase.map(k => (
                <li key={k.failure_id} className="py-4 first:pt-0 space-y-1.5 text-[13px]">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="min-w-0">
                      <span className="font-code font-medium text-ink text-[14px]">{k.factor_name}</span>
                      <span className="font-code text-[12px] text-tide ml-2">{k.hypothesis_id}</span>
                    </div>
                    <Tag tone="down">{k.failure_category}</Tag>
                  </div>
                  <div className="text-ink-2 [overflow-wrap:anywhere]">
                    <span className="text-ink-3">{t('lifecycle.kb.rootCause')}</span>
                    {k.rejection_root_cause ?? NO_DATA}
                  </div>
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-ink-3 tabular-nums">
                    <span>{t('lifecycle.kb.falsifiedAt')}{time(k.falsified_at_utc)}</span>
                    <span>{t('lifecycle.kb.regime')}{[k.effective_regime, k.measured_regime].filter(Boolean).join(' → ') || NO_DATA}</span>
                    <span>{t('lifecycle.kb.ic')}{formatNum(k.ic_mean, 4)}</span>
                  </div>
                </li>
              ))}
            </ul>
          )}

          {exhaustion.some(s => s.killed_count > 0) && (
            <div>
              <h4 className="sf-subhead mb-2">{t('lifecycle.kb.exhaustedTitle')}</h4>
              <ul className="space-y-1 text-[13px]">
                {exhaustion.filter(s => s.killed_count > 0).map(s => (
                  <li key={s.source} className="flex flex-wrap items-center gap-2">
                    <span className="font-code text-ink">{s.source}</span>
                    <span className="text-ink-3">{t('lifecycle.kb.exhaustedRow', { killed: s.killed_count, survivors: s.survivor_count })}</span>
                    {s.exhausted && <Tag tone="down">{t('lifecycle.kb.exhaustedTag')}</Tag>}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <form onSubmit={runMemoryCheck} className="sf-well space-y-3">
            <h4 className="sf-subhead">{t('lifecycle.kb.testTitle')}</h4>
            <p className="text-[12px] text-ink-4">{t('lifecycle.kb.testNote')}</p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="sf-label" htmlFor="kb-check-source">{t('lifecycle.kb.factor')}</label>
                <input id="kb-check-source" type="text" value={testSource} placeholder={t('lifecycle.kb.factorPh')} onChange={e => setTestSource(e.target.value)} className="sf-field font-code" />
              </div>
              <div>
                <label className="sf-label" htmlFor="kb-check-regime">{t('lifecycle.kb.regime_')}</label>
                <select id="kb-check-regime" value={testRegime} onChange={e => setTestRegime(e.target.value)} className="sf-field">
                  {DRAFT_REGIMES.map(r => <option key={r} value={r}>{t(`scorecard.regime.${r}` as MessageKey)}</option>)}
                </select>
              </div>
            </div>
            <button type="submit" disabled={testing || !testSource.trim()} className="sf-btn sf-btn-action">
              <span>{testing ? t('lifecycle.kb.testing') : t('lifecycle.kb.test')}</span>
            </button>
            {checkError && (
              <div className="sf-notice" data-tone="down" role="alert">
                <span className="break-words min-w-0">{t('lifecycle.fb.checkFailed', { error: checkError })}</span>
              </div>
            )}
            {check && (
              <div className="sf-notice" data-tone={check.memory.allowed ? 'up' : 'down'} role="status">
                {check.memory.allowed ? <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" /> : <XCircle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />}
                <span className="break-words min-w-0">
                  {!check.memory.collides
                    ? t('lifecycle.kb.clear', { n: check.memoryHypotheses ?? NO_DATA })
                    : check.memory.allowed
                    ? t('lifecycle.kb.allowed', { ids: check.memory.killedIds.join(', '), reason: check.memory.reason ?? NO_DATA })
                    : t('lifecycle.kb.blocked', { ids: check.memory.killedIds.join(', '), message: check.memory.message })}
                </span>
              </div>
            )}
          </form>
        </Panel>

        {/* Drafts awaiting the human `sf alpha approve` */}
        <Panel title={t('lifecycle.recs.title')} meta={t('lifecycle.recs.desc')}>
          {!recommendations.length ? (
            <div className="sf-empty">{t('lifecycle.emptyFrom.recs', { source: sources.recs ?? NO_DATA })}</div>
          ) : (
            <ul className="sf-rows">
              {recommendations.map(rec => {
                const isPending = rec.approval_status === 'PENDING_HUMAN_APPROVAL';
                const author = rec.author_of_record || '<name>';
                return (
                  <li key={rec.recommendation_id} className="py-4 first:pt-0 space-y-2 text-[13px]">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2 min-w-0">
                        <span className="font-code text-[14px] font-medium text-sim break-all">{rec.recommendation_id}</span>
                        {rec.parent_hypothesis_id && <span className="text-ink-3">{t('lifecycle.recs.parent', { id: rec.parent_hypothesis_id })}</span>}
                        {rec.machine_generated && <Tag tone="sim">{t('lifecycle.recs.machine')}</Tag>}
                      </div>
                      <Tag tone={isPending ? 'warn' : rec.approval_status === 'DISMISSED' ? 'down' : 'up'}>{rec.approval_status}</Tag>
                    </div>
                    <div className="text-ink font-medium">{rec.proposed_variation}</div>
                    <dl className="flex flex-wrap gap-x-4 gap-y-1 text-ink-3">
                      <div><dt className="inline">{t('lifecycle.recs.source')} </dt><dd className="inline font-code text-ink">{rec.source || NO_DATA}</dd></div>
                      <div><dt className="inline">{t('lifecycle.recs.regime')} </dt><dd className="inline text-ink">{rec.target_regime ?? NO_DATA}</dd></div>
                      <div><dt className="inline">{t('lifecycle.recs.symbol')} </dt><dd className="inline text-ink">{rec.symbol ?? NO_DATA}</dd></div>
                      <div><dt className="inline">{t('lifecycle.recs.author')} </dt><dd className="inline text-ink">{rec.author_of_record ?? NO_DATA}</dd></div>
                    </dl>
                    {rec.rationale && (
                      <div className="text-ink-2 [overflow-wrap:anywhere]">
                        <span className="text-ink-3">{t('lifecycle.recs.rationale')}</span>
                        {rec.rationale}
                      </div>
                    )}
                    {isPending && (
                      <div className="space-y-1.5 pt-1">
                        <div className="text-ink-3">{t('lifecycle.recs.approveHint')}</div>
                        <CliCommand command={`sf alpha approve ${rec.recommendation_id} --author "${author}"`} />
                        <div className="text-ink-3">{t('lifecycle.recs.rejectHint')}</div>
                        <CliCommand command={`sf alpha reject ${rec.recommendation_id} --author "${author}" --reason "<reason>"`} />
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </Panel>
      </div>
    </div>
  );
};
