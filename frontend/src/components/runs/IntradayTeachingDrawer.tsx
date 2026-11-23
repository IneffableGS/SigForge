import React, { useState } from 'react';
import { BookOpen, ChevronDown, ChevronUp, PlayCircle } from 'lucide-react';

import { useI18n } from '../../i18n';
import type { TeachingExample } from '../../utils/intradaySpecs';
import { Tag } from '../ui/Tag';

interface Props {
  examples: TeachingExample[];
  onLoadExample: (example: TeachingExample) => void;
}

export const IntradayTeachingDrawer: React.FC<Props> = ({ examples, onLoadExample }) => {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const [activeId, setActiveId] = useState<string>(examples[0]?.example_id ?? '');

  if (!examples || examples.length === 0) return null;
  const active = examples.find(e => e.example_id === activeId) ?? examples[0];

  return (
    <div className="rounded border border-tide/40 bg-inset/30 p-3 space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <BookOpen className="w-4 h-4 text-tide shrink-0" aria-hidden="true" />
          <span className="text-[13px] font-semibold text-ink">{t('intraday.teaching.title')}</span>
          <Tag tone="tide">{t('intraday.teaching.badge')}</Tag>
        </div>
        <button
          type="button"
          className="sf-btn sf-btn-secondary py-1 px-2.5 text-[12px]"
          onClick={() => setOpen(v => !v)}
        >
          <span>{open ? t('intraday.teaching.close') : t('intraday.teaching.open')}</span>
          {open ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
        </button>
      </div>

      {open && (
        <div className="space-y-3 pt-1">
          <div className="rounded border border-line bg-bg p-3 space-y-2">
            <div className="text-[12px] font-semibold text-ink">{t('intraday.teaching.flowTitle')}</div>
            <div className="grid gap-2 md:grid-cols-4 text-[12px]">
              <div className="rounded border border-line bg-inset/50 p-2 space-y-1">
                <div className="font-semibold text-ink">{t('intraday.teaching.flow1Title')}</div>
                <div className="text-ink-3">{t('intraday.teaching.flow1Desc')}</div>
              </div>
              <div className="rounded border border-line bg-inset/50 p-2 space-y-1">
                <div className="font-semibold text-ink">{t('intraday.teaching.flow2Title')}</div>
                <div className="text-ink-3">{t('intraday.teaching.flow2Desc')}</div>
              </div>
              <div className="rounded border border-line bg-inset/50 p-2 space-y-1">
                <div className="font-semibold text-ink">{t('intraday.teaching.flow3Title')}</div>
                <div className="text-ink-3">{t('intraday.teaching.flow3Desc')}</div>
              </div>
              <div className="rounded border border-line bg-inset/50 p-2 space-y-1">
                <div className="font-semibold text-ink">{t('intraday.teaching.flow4Title')}</div>
                <div className="text-ink-3">{t('intraday.teaching.flow4Desc')}</div>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-1.5">
              {examples.map(ex => (
                <button
                  key={ex.example_id}
                  type="button"
                  onClick={() => setActiveId(ex.example_id)}
                  className={`sf-btn py-1 px-2.5 text-[12px] ${
                    ex.example_id === active.example_id ? 'sf-btn-action' : 'sf-btn-secondary'
                  }`}
                >
                  {ex.title}
                </button>
              ))}
            </div>
            <button
              type="button"
              className="sf-btn sf-btn-secondary py-1 px-2.5 text-[12px]"
              onClick={() => {
                onLoadExample(active);
                setOpen(false);
              }}
            >
              <PlayCircle className="w-3.5 h-3.5" aria-hidden="true" />
              <span>{t('intraday.teaching.loadBtn')}</span>
            </button>
          </div>

          <div className="rounded border border-line bg-bg p-3 space-y-3 text-[12px]">
            <p className="m-0 text-ink-2">{active.scenario_summary}</p>

            <div className="grid gap-3 md:grid-cols-3">
              <div className="rounded border border-tide/40 bg-inset/40 p-2.5 space-y-1.5">
                <div className="font-semibold text-ink">{t('intraday.teaching.secAuto')}</div>
                {active.auto_params.map((item, i) => (
                  <div key={i} className="space-y-0.5 border-b border-line/50 pb-1 last:border-0">
                    <div>
                      <code className="font-code text-ink">{item.key}</code> = <strong>{String(item.value)}</strong>
                    </div>
                    <div className="text-[11px] text-ink-3">
                      {t('intraday.teaching.sourcePrefix', { source: item.source })}
                    </div>
                  </div>
                ))}
              </div>

              <div className="rounded border border-warn/50 bg-warn/5 p-2.5 space-y-1.5">
                <div className="font-semibold text-ink">{t('intraday.teaching.secManual')}</div>
                {active.manual_params.map((item, i) => (
                  <div key={i} className="space-y-0.5 border-b border-line/50 pb-1 last:border-0">
                    <div>
                      <code className="font-code text-ink">{item.key}</code> {'->'} <strong>{item.choice}</strong>
                    </div>
                    <div className="text-[11px] text-ink-3">{item.why}</div>
                  </div>
                ))}
              </div>

              <div className="rounded border border-line bg-inset/40 p-2.5 space-y-1.5">
                <div className="font-semibold text-ink">{t('intraday.teaching.secRec')}</div>
                {active.recommended_params.map((item, i) => (
                  <div key={i} className="space-y-0.5 border-b border-line/50 pb-1 last:border-0">
                    <div>
                      <code className="font-code text-ink">{item.key}</code> {'->'} <strong>{item.choice}</strong>
                    </div>
                    <div className="text-[11px] text-ink-3">{item.why}</div>
                  </div>
                ))}
              </div>
            </div>

            <div className="grid gap-3 md:grid-cols-3">
              <div className="space-y-1">
                <div className="font-semibold text-ink">{t('intraday.teaching.secValidation')}</div>
                <ul className="m-0 pl-4 space-y-0.5 text-ink-3">
                  {active.validation_checklist.map((line, i) => (
                    <li key={i}>{line}</li>
                  ))}
                </ul>
              </div>
              <div className="space-y-1">
                <div className="font-semibold text-ink">{t('intraday.teaching.secEngine')}</div>
                <ul className="m-0 pl-4 space-y-0.5 text-ink-3">
                  {active.engine_execution_map.map((line, i) => (
                    <li key={i}>{line}</li>
                  ))}
                </ul>
              </div>
              <div className="space-y-1">
                <div className="font-semibold text-ink">{t('intraday.teaching.secReading')}</div>
                <ul className="m-0 pl-4 space-y-0.5 text-ink-3">
                  {active.result_reading_guide.map((line, i) => (
                    <li key={i}>{line}</li>
                  ))}
                </ul>
              </div>
            </div>

            <details>
              <summary className="cursor-pointer font-semibold text-ink-2 select-none">
                {t('intraday.teaching.jsonSummary')}
              </summary>
              <pre className="mt-2 max-h-60 overflow-auto rounded border border-line bg-inset p-2.5 text-[11px] font-code text-ink-2">
                {JSON.stringify(active.payload, null, 2)}
              </pre>
            </details>
          </div>
        </div>
      )}
    </div>
  );
};
