import React, { useEffect, useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import type { AlphaHypothesis } from '../types';
import { formatNum, isNum } from '../utils/math';
import { nextCliStep } from '../utils/hypotheses';
import { useI18n, type MessageKey } from '../i18n';
import { useCostModel } from '../hooks/useCostModel';
import { Plus } from 'lucide-react';

import { AlphaDraftDialog } from './AlphaDraftDialog';
import { StrategyLifecycleView } from './StrategyLifecycleView';
import { CliCommand } from './ui/CliCommand';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag, type TagTone } from './ui/Tag';

const stages: { key: AlphaHypothesis['status']; label: MessageKey; tone: TagTone }[] = [
  { key: 'backlog', label: 'scorecard.stage.backlog', tone: 'neutral' },
  { key: 'validating', label: 'scorecard.stage.validating', tone: 'tide' },
  { key: 'passed', label: 'scorecard.stage.passed', tone: 'up' },
  { key: 'shadow', label: 'scorecard.stage.shadow', tone: 'sim' },
  { key: 'small_capital', label: 'scorecard.stage.small_capital', tone: 'warn' },
  { key: 'production', label: 'scorecard.stage.production', tone: 'up' },
  { key: 'killed', label: 'scorecard.stage.killed', tone: 'down' },
];

const time = (iso: string | null | undefined) => (iso ? iso.replace('T', ' ').slice(0, 19) : '--');
const ic = (v: number | null | undefined) => formatNum(v, 4);
const icRange = (r: [number, number] | null) => (r ? `[${r[0]}, ${r[1]}]` : '--');

export const AlphaScorecardView: React.FC = () => {
  // Hypotheses: the Alpha Lifecycle Ledger + the latest `sf alpha validate` record; constants from the backend.
  const { hypotheses, hypothesesSource, refreshHypotheses } = useSigForge();
  const { t } = useI18n();
  const standard = useCostModel()?.certification_standard ?? null;
  const num = (v: unknown): string | null => (isNum(v) ? String(v) : null);
  const [subTab, setSubTab] = useState<'lifecycle' | 'matrix'>('lifecycle');
  const [selectedId, setSelectedId] = useState<string | null>(hypotheses[0]?.id ?? null);
  // The ledger answers after mount: select the first hypothesis once it arrives, drop a selection that left.
  useEffect(() => {
    if (!selectedId || !hypotheses.some(h => h.id === selectedId)) setSelectedId(hypotheses[0]?.id ?? null);
  }, [hypotheses]);
  const selected = hypotheses.find(h => h.id === selectedId) ?? null;
  const [filterStage, setFilterStage] = useState<string>('all');
  const [showDraft, setShowDraft] = useState<boolean>(false);
  // Bumped after a draft is filed so the lifecycle tab re-reads the draft queue.
  const [draftsVersion, setDraftsVersion] = useState(0);

  const filtered = filterStage === 'all' ? hypotheses : hypotheses.filter(h => h.status === filterStage);
  const stageOf = (h: AlphaHypothesis) => stages.find(s => s.key === h.status) || stages[0];
  const dirLabel = (d: string | null) => (d ? t(`scorecard.dir.${d}` as MessageKey) : '--');
  const regimeLabel = (r: string) => t(`scorecard.regime.${r}` as MessageKey);

  return (
    <div className="space-y-7">
      <ScreenHead
        title={t('scorecard.title')}
        lede={t('scorecard.subtitle')}
        actions={
          <button onClick={() => setShowDraft(true)} className="sf-btn sf-btn-primary">
            <Plus className="w-4 h-4" aria-hidden="true" />
            <span>{t('scorecard.register')}</span>
          </button>
        }
      >
        {/* The standard every hypothesis is judged by */}
        <Readout label={t('scorecard.title')}>
          <ReadoutItem
            lead
            label={t('scorecard.inv.edgeTitle')}
            value={t('scorecard.inv.edgeValue', { version: standard?.rules_version })}
            note={t('scorecard.inv.edgeNote')}
          />
          <ReadoutItem
            label={t('scorecard.inv.oosTitle')}
            value={t('scorecard.inv.oosValue', { n: num(standard?.min_samples) })}
            note={t('scorecard.inv.oosNote')}
          />
          <ReadoutItem
            label={t('scorecard.inv.ciTitle')}
            value={t('scorecard.inv.ciValue', { dsr: num(standard?.dsr_min) })}
            note={t('scorecard.inv.ciNote', { trials: num(standard?.dsr_trials) })}
          />
          <ReadoutItem
            label={t('scorecard.inv.truthTitle')}
            value={t('scorecard.inv.truthValue')}
            note={t('scorecard.inv.truthNote')}
          />
        </Readout>
      </ScreenHead>

      {/* Subtab navigation: strategy lifecycle vs hypothesis scorecard */}
      <div className="sf-seg">
        <button onClick={() => setSubTab('lifecycle')} aria-pressed={subTab === 'lifecycle'}>
          {t('scorecard.tabLifecycle')}
        </button>
        <button onClick={() => setSubTab('matrix')} aria-pressed={subTab === 'matrix'}>
          {t('scorecard.tabMatrix')}
        </button>
      </div>

      {subTab === 'lifecycle' ? (
        <StrategyLifecycleView embedded reloadToken={draftsVersion} />
      ) : (
        /* Main split: the registry and the inspector of the selected hypothesis */
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-7">
          <Panel
            title={t('scorecard.registry', { n: filtered.length })}
            className="lg:col-span-2"
            actions={
              <div className="flex items-center gap-2">
                <label htmlFor="scorecard-stage-filter" className="text-[13px] text-ink-3">{t('scorecard.stageFilter')}</label>
                <select id="scorecard-stage-filter" value={filterStage} onChange={e => setFilterStage(e.target.value)} className="sf-field w-auto">
                  <option value="all">{t('scorecard.allStages')}</option>
                  {stages.map(s => (
                    <option key={s.key} value={s.key}>{t(s.label)}</option>
                  ))}
                </select>
              </div>
            }
          >
            {hypotheses.length === 0 && <p className="sf-empty">{t('scorecard.empty', { source: hypothesesSource })}</p>}
            <ul className="sf-rows">
              {filtered.map(h => {
                const isSelected = selectedId === h.id;
                const stage = stageOf(h);
                const v = h.validation;
                return (
                  <li
                    key={h.id}
                    onClick={() => setSelectedId(h.id)}
                    onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setSelectedId(h.id); } }}
                    role="button"
                    tabIndex={0}
                    aria-pressed={isSelected}
                    className={`py-3 px-3 -mx-3 cursor-pointer rounded-md transition-colors hover:bg-hover ${isSelected ? 'bg-tide-soft' : ''}`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-x-2 min-w-0">
                        <span className="font-code text-[13px] text-tide break-all">{h.id}</span>
                        <span className="font-medium text-ink">{h.name}</span>
                      </div>
                      <Tag tone={stage.tone}>{t(stage.label)}</Tag>
                    </div>
                    <p className="text-xs text-ink-3 mt-1 line-clamp-1">{h.description}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] text-ink-2 tabular-nums">
                      <span>{t('scorecard.row.source')}<strong className="font-code font-medium text-ink">{h.source ?? '--'}</strong></span>
                      <span>{t('scorecard.row.regime')}<strong className="font-medium text-ink">{h.regimeTarget.map(regimeLabel).join(' / ') || '--'}</strong></span>
                      <span>
                        {t('scorecard.row.lastValidation')}
                        <strong className="font-medium text-ink">
                          {v ? t('scorecard.row.validated', { ic: ic(v.icMean), n: formatNum(v.sampleN, 0), verdict: v.verdictStatus ?? '--' }) : t('scorecard.row.notValidated')}
                        </strong>
                      </span>
                    </div>
                  </li>
                );
              })}
            </ul>
          </Panel>

          {selected && <HypothesisInspector h={selected} dirLabel={dirLabel} regimeLabel={regimeLabel} />}
        </div>
      )}

      {showDraft && (
        <AlphaDraftDialog
          hypotheses={hypotheses}
          onClose={() => setShowDraft(false)}
          onSaved={() => {
            setDraftsVersion(n => n + 1);
            void refreshHypotheses();
          }}
        />
      )}
    </div>
  );
};

/** A ledger event's evidence: short text inline; long text (the registration contract JSON) folded, pretty-printed. */
const EventEvidence: React.FC<{ text: string }> = ({ text }) => {
  if (text.length <= 160) return <div className="text-ink-3 [overflow-wrap:anywhere]">{text}</div>;
  let pretty = text;
  try {
    pretty = JSON.stringify(JSON.parse(text), null, 2);
  } catch {
    // not JSON: shown as recorded
  }
  return (
    <details className="text-ink-3">
      <summary className="cursor-pointer [overflow-wrap:anywhere]">{`${text.slice(0, 120)}…`}</summary>
      <pre className="sf-well mt-1 whitespace-pre-wrap font-code text-[12px] text-ink-2 [overflow-wrap:anywhere]">{pretty}</pre>
    </details>
  );
};

const HypothesisInspector: React.FC<{
  h: AlphaHypothesis;
  dirLabel: (d: string | null) => string;
  regimeLabel: (r: string) => string;
}> = ({ h, dirLabel, regimeLabel }) => {
  const { t } = useI18n();
  const v = h.validation;
  const step = nextCliStep(h);
  const nextNote: MessageKey =
    h.status === 'backlog' || h.status === 'validating'
      ? 'scorecard.next.validate'
      : h.status === 'passed'
      ? 'scorecard.next.passed'
      : h.status === 'killed'
      ? 'scorecard.next.killed'
      : 'scorecard.next.other';

  return (
    <Panel
      title={h.name}
      meta={
        <>
          <span className="font-code text-tide break-all">{h.id}</span>
          {h.author && <span className="ml-2">{t('scorecard.by', { author: h.author })}</span>}
        </>
      }
      className="space-y-5"
    >
      {h.description && <p className="text-xs text-ink-3 leading-relaxed">{h.description}</p>}

      <div>
        <h4 className="sf-subhead mb-2">{t('scorecard.elements.title')}</h4>
        <dl className="sf-kv">
          <dt>{t('scorecard.elements.source')}</dt>
          <dd className="font-code [overflow-wrap:anywhere]">{h.source ?? '--'}</dd>
          <dt>{t('scorecard.elements.direction')}</dt>
          <dd>{dirLabel(h.direction)}</dd>
          <dt>{t('scorecard.elements.regime')}</dt>
          <dd>{h.regimeTarget.map(regimeLabel).join(' / ') || '--'}</dd>
          <dt>{t('scorecard.elements.icRange')}</dt>
          <dd className="tabular-nums">{icRange(h.falsifiableIcRange)}</dd>
          <dt>{t('scorecard.elements.invalidation')}</dt>
          <dd className="[overflow-wrap:anywhere]">{h.invalidation ?? '--'}</dd>
          <dt>{t('scorecard.elements.symbol')}</dt>
          <dd>{h.targetSymbol ?? '--'}</dd>
          <dt>{t('scorecard.elements.registeredAt')}</dt>
          <dd className="tabular-nums">{time(h.registeredAt)}</dd>
        </dl>
      </div>

      <div>
        <h4 className="sf-subhead mb-2">{t('scorecard.validation.title', { n: h.validationCount })}</h4>
        {!v ? (
          <p className="text-[13px] text-ink-3">{t('scorecard.validation.none')}</p>
        ) : (
          <>
            <dl className="sf-kv">
              <dt>{t('scorecard.validation.time')}</dt>
              <dd className="tabular-nums">{time(v.timestamp)}</dd>
              <dt>{t('scorecard.validation.verdict')}</dt>
              <dd>
                <Tag tone={v.verdictStatus === 'killed' ? 'down' : v.verdictStatus === 'passed' ? 'up' : 'warn'}>
                  {[v.verdictStatus, v.judgment].filter(Boolean).join(' · ') || '--'}
                </Tag>
              </dd>
              <dt>{t('scorecard.validation.icMean')}</dt>
              <dd className="tabular-nums">{ic(v.icMean)}</dd>
              <dt>{t('scorecard.validation.icIr')}</dt>
              <dd className="tabular-nums">{ic(v.icIr)}</dd>
              <dt>{t('scorecard.validation.normalized')}</dt>
              <dd className="tabular-nums">{ic(v.normalizedIcMean)}</dd>
              <dt>{t('scorecard.validation.sampleN')}</dt>
              <dd className="tabular-nums">{formatNum(v.sampleN, 0)}</dd>
              <dt>{t('scorecard.validation.method')}</dt>
              <dd className="font-code [overflow-wrap:anywhere]">{v.icMethod ?? '--'}</dd>
              <dt>{t('scorecard.validation.horizon')}</dt>
              <dd>{v.horizon ?? '--'}</dd>
              <dt>{t('scorecard.validation.regime')}</dt>
              <dd>{v.measuredRegime ? regimeLabel(v.measuredRegime) : '--'}</dd>
              <dt>{t('scorecard.validation.source')}</dt>
              <dd className="[overflow-wrap:anywhere]">{[v.measurementSource, v.windowReturnsSource].filter(Boolean).join(' · ') || '--'}</dd>
            </dl>
            <div className="mt-3">
              <div className="text-[13px] text-ink-3 mb-1.5">{t('scorecard.validation.failed')}</div>
              <div className="flex flex-wrap gap-1.5">
                {v.failedChecks.length ? v.failedChecks.map(c => <Tag key={c} tone="down">{c}</Tag>) : <span className="text-[13px] text-ink-2">{t('scorecard.validation.noneFailed')}</span>}
              </div>
            </div>
            <p className="text-[12px] text-ink-4 mt-3">{t('scorecard.validation.notRecorded')}</p>
          </>
        )}
      </div>

      <div>
        <h4 className="sf-subhead mb-2">{t('scorecard.timeline.title')}</h4>
        {!h.events.length ? (
          <p className="text-[13px] text-ink-3">{t('scorecard.timeline.empty')}</p>
        ) : (
          <ol className="space-y-2 text-[13px]">
            {h.events.map((e, i) => (
              <li key={`${e.timestamp}-${i}`} className="border-l-2 border-line pl-3">
                <div className="flex flex-wrap items-baseline gap-x-2">
                  <span className="tabular-nums text-ink-3">{time(e.timestamp)}</span>
                  <span className="text-ink">{`${e.from ?? '∅'} → ${e.to}`}</span>
                  {e.reason && <span className="font-code text-[12px] text-ink-2">{e.reason}</span>}
                </div>
                {e.evidence && <EventEvidence text={e.evidence} />}
              </li>
            ))}
          </ol>
        )}
      </div>

      <div className="space-y-2">
        <h4 className="sf-subhead">{t('scorecard.next.title')}</h4>
        <p className="text-[13px] text-ink-2">{t(nextNote)}</p>
        {step && <CliCommand command={step} />}
      </div>
    </Panel>
  );
};
