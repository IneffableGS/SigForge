import React, { useState } from 'react';
import { BookOpen, Check, ChevronDown, ChevronUp, Info } from 'lucide-react';

import { useI18n, type MessageKey, type TFunction } from '../../i18n';
import {
  formatZonesText,
  getEffectiveParamClass,
  parseZones,
  valuesRoughlyEqual,
  type IntradaySymbolCoverage,
  type ManualConfirmationEntry,
  type ParamSchemaField,
  type RecommendedConfirmationEntry,
  type ValidationIssue,
} from '../../utils/intradaySpecs';
import { Tag } from '../ui/Tag';

const TF_SCOPE_KEYS = new Set(['D1', 'H1', 'divergence', 'exec', 'htf', 'multi', 'instrument', 'account']);

function formatDisplayVal(val: unknown, t: TFunction): string {
  if (val === null || val === undefined || val === '') return t('intraday.paramClass.unset');
  if (typeof val === 'boolean') {
    return val ? t('intraday.paramClass.enabledTrue') : t('intraday.paramClass.enabledFalse');
  }
  if (Array.isArray(val)) return val.length === 0 ? t('intraday.paramClass.emptyArr') : JSON.stringify(val);
  return String(val);
}

interface Props {
  field: ParamSchemaField;
  value: unknown;
  rawText?: string;
  allValues: Record<string, unknown>;
  symbolMeta?: IntradaySymbolCoverage | null;
  manualEntry?: ManualConfirmationEntry;
  recommendedEntry?: RecommendedConfirmationEntry;
  issues: ValidationIssue[];
  disabled?: boolean;
  capabilityNote?: string;
  onChangeValue: (val: unknown, rawText?: string) => void;
  onConfirmManual: (confirmed: boolean) => void;
  onAcceptRecommended: () => void;
  onConfirmModifiedRecommended: () => void;
}

export const IntradayParamField: React.FC<Props> = ({
  field,
  value,
  rawText,
  allValues,
  symbolMeta,
  manualEntry,
  recommendedEntry,
  issues,
  disabled = false,
  capabilityNote,
  onChangeValue,
  onConfirmManual,
  onAcceptRecommended,
  onConfirmModifiedRecommended,
}) => {
  const { t } = useI18n();
  const [showDoc, setShowDoc] = useState(false);

  const effClass = getEffectiveParamClass(field, symbolMeta, allValues);
  const tfScope = field.timeframe_scope ?? 'exec';
  const tfLabel = TF_SCOPE_KEYS.has(tfScope)
    ? t(`intraday.tfScope.${tfScope}` as MessageKey)
    : tfScope;
  const hasIssues = issues.length > 0;

  const manualConfirmed =
    effClass === 'manual' &&
    Boolean(manualEntry?.confirmed) &&
    valuesRoughlyEqual(manualEntry?.value, value);

  const recVal = field.recommended_value ?? field.default;
  const isAtRecommended = valuesRoughlyEqual(value, recVal);
  const recConfirmed =
    effClass === 'recommended' &&
    Boolean(recommendedEntry?.confirmed) &&
    (recommendedEntry?.status === 'accepted' || recommendedEntry?.status === 'modified') &&
    valuesRoughlyEqual(recommendedEntry?.value, value);

  const autoSourceText =
    field.scope === 'instrument' && symbolMeta?.instrument_profile?.auto_resolved
      ? `${symbolMeta.instrument_profile.source} · v${symbolMeta.instrument_profile.catalog_version}`
      : field.auto_source || t('intraday.paramClass.autoDefaultSource');

  const renderControl = () => {
    if (field.type === 'select') {
      const opts = field.options ?? [];
      return (
        <select
          className="sf-field"
          disabled={disabled}
          value={String(value ?? field.default ?? '')}
          onChange={e => {
            const raw = e.target.value;
            const numOpt = opts.some(o => typeof o.value === 'number');
            onChangeValue(numOpt ? Number(raw) : raw, raw);
          }}
        >
          {opts.map(opt => (
            <option key={String(opt.value)} value={String(opt.value)}>
              {opt.label}
            </option>
          ))}
        </select>
      );
    }

    if (field.type === 'bool') {
      return (
        <label className="inline-flex items-center gap-2 rounded border border-line bg-bg px-3 py-2 text-[13px] text-ink cursor-pointer">
          <input
            type="checkbox"
            disabled={disabled}
            checked={Boolean(value)}
            onChange={e => onChangeValue(e.target.checked)}
          />
          <span>{Boolean(value) ? t('intraday.paramClass.enabledTrue') : t('intraday.paramClass.enabledFalse')}</span>
        </label>
      );
    }

    if (field.type === 'tier_triple') {
      const arr = Array.isArray(value) && value.length === 3 ? value : [1.0, 2.0, 3.0];
      const labels = [
        t('intraday.paramClass.tier1'),
        t('intraday.paramClass.tier2'),
        t('intraday.paramClass.tier3'),
      ];
      return (
        <div className="grid gap-2 sm:grid-cols-3">
          {[0, 1, 2].map(idx => (
            <label key={idx} className="block space-y-1 text-[11px] text-ink-3">
              <span>{labels[idx]}</span>
              <input
                type="number"
                step="0.25"
                min={0.1}
                max={20}
                disabled={disabled}
                className="sf-field font-code"
                value={String(arr[idx] ?? 1.0)}
                onChange={e => {
                  const next = [...arr];
                  next[idx] = Number(e.target.value);
                  onChangeValue(next);
                }}
              />
            </label>
          ))}
        </div>
      );
    }

    if (field.type === 'zones') {
      const textVal = rawText !== undefined ? rawText : formatZonesText(value);
      const parsed = parseZones(textVal);
      return (
        <div className="space-y-1.5">
          <input
            type="text"
            disabled={disabled}
            className="sf-field font-code"
            placeholder={t('intraday.paramClass.zonesPlaceholder')}
            value={textVal}
            onChange={e => onChangeValue(parseZones(e.target.value), e.target.value)}
          />
          {parsed.length > 0 && (
            <div className="flex flex-wrap gap-1.5 text-[11px] font-code text-ink-3">
              {parsed.map(([lo, hi], i) => (
                <span key={i} className="rounded bg-inset px-1.5 py-0.5 border border-line">
                  [{lo}, {hi}]
                </span>
              ))}
            </div>
          )}
        </div>
      );
    }

    if (field.type === 'optional_float' || field.type === 'optional_int') {
      const textVal = rawText !== undefined ? rawText : value === null || value === undefined ? '' : String(value);
      const isEnabled = textVal.trim() !== '';
      const isSessionField =
        field.key === 'session_open_utc_minutes' || field.key === 'session_close_utc_minutes';

      return (
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <label className="inline-flex items-center gap-1.5 text-[12px] text-ink-2">
              <input
                type="checkbox"
                disabled={disabled}
                checked={isEnabled}
                onChange={e => {
                  if (!e.target.checked) {
                    onChangeValue(null, '');
                  } else {
                    const seed =
                      field.key === 'session_open_utc_minutes'
                        ? '0'
                        : field.key === 'session_close_utc_minutes'
                        ? '1439'
                        : String(field.min ?? 1);
                    onChangeValue(Number(seed), seed);
                  }
                }}
              />
              <span>
                {isEnabled ? t('intraday.paramClass.enableValue') : t('intraday.paramClass.disabledEmpty')}
              </span>
            </label>
            {isEnabled && (
              <input
                type="number"
                disabled={disabled}
                min={field.min}
                max={field.max}
                step={field.step_inc ?? field.stepSize ?? (field.type === 'optional_int' ? 1 : 'any')}
                className="sf-field w-40 font-code"
                value={textVal}
                onChange={e => {
                  const raw = e.target.value;
                  const trimmed = raw.trim();
                  if (!trimmed) {
                    onChangeValue(null, '');
                  } else {
                    const n = Number(trimmed);
                    onChangeValue(
                      Number.isFinite(n) ? (field.type === 'optional_int' ? Math.round(n) : n) : Number.NaN,
                      raw,
                    );
                  }
                }}
              />
            )}
          </div>
          {isSessionField && (
            <div className="flex flex-wrap gap-1.5 text-[11px]">
              <button
                type="button"
                className="sf-btn sf-btn-secondary py-0.5 px-2 text-[11px]"
                onClick={() => onChangeValue(null, '')}
              >
                {t('intraday.paramClass.session24h')}
              </button>
              <button
                type="button"
                className="sf-btn sf-btn-secondary py-0.5 px-2 text-[11px]"
                onClick={() => onChangeValue(0, '0')}
              >
                {t('intraday.paramClass.sessionUtc0')}
              </button>
              <button
                type="button"
                className="sf-btn sf-btn-secondary py-0.5 px-2 text-[11px]"
                onClick={() =>
                  onChangeValue(
                    field.key === 'session_open_utc_minutes' ? 810 : 1200,
                    field.key === 'session_open_utc_minutes' ? '810' : '1200',
                  )
                }
              >
                {field.key === 'session_open_utc_minutes'
                  ? t('intraday.paramClass.sessionUsOpen')
                  : t('intraday.paramClass.sessionUsClose')}
              </button>
            </div>
          )}
        </div>
      );
    }

    const isNum = field.type === 'int' || field.type === 'float';
    const inputType = field.type === 'date' ? 'date' : isNum ? 'number' : 'text';
    const textVal = rawText !== undefined ? rawText : value === null || value === undefined ? '' : String(value);
    return (
      <input
        type={inputType}
        disabled={disabled}
        min={field.min}
        max={field.max}
        step={field.step_inc ?? field.stepSize ?? (field.type === 'int' ? 1 : 'any')}
        className={`sf-field ${isNum ? 'font-code' : ''}`}
        value={textVal}
        onChange={e => {
          const raw = e.target.value;
          if (isNum) {
            if (raw.trim() === '') {
              onChangeValue(Number.NaN, raw);
            } else {
              const n = Number(raw);
              onChangeValue(field.type === 'int' ? Math.round(n) : n, raw);
            }
          } else {
            onChangeValue(raw, raw);
          }
        }}
      />
    );
  };

  return (
    <div
      className={`rounded border p-3 space-y-2 transition-colors ${
        hasIssues
          ? 'border-down/70 bg-down/5'
          : effClass === 'auto'
          ? 'border-tide/40 bg-inset/40'
          : (effClass === 'manual' && manualConfirmed) || (effClass === 'recommended' && recConfirmed)
          ? 'border-line bg-bg'
          : 'border-warn/60 bg-warn/5'
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 space-y-0.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[13px] font-semibold text-ink">{field.label}</span>
            <code className="text-[11px] font-code text-ink-4">{field.key}</code>
            {field.unit && <span className="text-[11px] text-ink-3">({field.unit})</span>}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5 shrink-0">
          {tfLabel && <Tag tone="neutral">{tfLabel}</Tag>}
          {effClass === 'auto' && <Tag tone="tide">{t('intraday.paramClass.auto')}</Tag>}
          {effClass === 'manual' && (
            <Tag tone={manualConfirmed ? 'up' : 'warn'}>
              {manualConfirmed ? t('intraday.paramClass.manualConfirmed') : t('intraday.paramClass.manual')}
            </Tag>
          )}
          {effClass === 'recommended' && (
            <Tag tone={recConfirmed ? 'up' : 'sim'}>
              {recConfirmed
                ? recommendedEntry?.status === 'modified'
                  ? t('intraday.paramClass.recModified')
                  : t('intraday.paramClass.recAccepted')
                : t('intraday.paramClass.recommended')}
            </Tag>
          )}
        </div>
      </div>

      {effClass === 'auto' && (
        <div className="flex items-center gap-1.5 text-[11px] text-ink-3">
          <Info className="w-3.5 h-3.5 text-tide shrink-0" aria-hidden="true" />
          <span>{t('intraday.paramClass.autoSourceNote', { source: autoSourceText })}</span>
        </div>
      )}

      {effClass === 'recommended' && (
        <div className="rounded bg-inset/70 border border-line/70 px-2.5 py-1.5 text-[12px] space-y-1">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-ink-2">
              {t('intraday.paramClass.recommendedVal')}{' '}
              <strong className="font-code text-ink">{formatDisplayVal(recVal, t)}</strong>
            </span>
            <div className="flex flex-wrap gap-1.5">
              {!isAtRecommended || !recConfirmed ? (
                <button
                  type="button"
                  disabled={disabled}
                  onClick={onAcceptRecommended}
                  className="sf-btn sf-btn-secondary py-0.5 px-2 text-[11px]"
                >
                  <Check className="w-3 h-3" aria-hidden="true" />
                  <span>
                    {isAtRecommended ? t('intraday.paramClass.acceptRec') : t('intraday.paramClass.restoreAcceptRec')}
                  </span>
                </button>
              ) : null}
              {!isAtRecommended && !recConfirmed && (
                <button
                  type="button"
                  disabled={disabled || hasIssues}
                  onClick={onConfirmModifiedRecommended}
                  className="sf-btn sf-btn-action py-0.5 px-2 text-[11px]"
                >
                  <Check className="w-3 h-3" aria-hidden="true" />
                  <span>{t('intraday.paramClass.confirmModified')}</span>
                </button>
              )}
            </div>
          </div>
          {field.recommended_reason && (
            <div className="text-[11px] text-ink-3">
              {t('intraday.paramClass.recommendedReason', { reason: field.recommended_reason })}
            </div>
          )}
        </div>
      )}

      <div>{renderControl()}</div>

      {effClass === 'manual' && (
        <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
          <span className="text-[11px] text-ink-3">{field.help}</span>
          <label className="inline-flex items-center gap-1.5 rounded border border-line bg-inset px-2.5 py-1 text-[12px] font-medium text-ink cursor-pointer select-none">
            <input
              type="checkbox"
              disabled={disabled || hasIssues}
              checked={manualConfirmed}
              onChange={e => onConfirmManual(e.target.checked)}
            />
            <span>
              {manualConfirmed ? t('intraday.paramClass.confirmedManual') : t('intraday.paramClass.confirmManual')}
            </span>
          </label>
        </div>
      )}

      {effClass !== 'manual' && field.help && <div className="text-[11px] text-ink-3">{field.help}</div>}

      {capabilityNote && (
        <div className="rounded border border-warn/60 bg-warn/10 px-2.5 py-1.5 text-[12px] text-ink">
          {capabilityNote}
        </div>
      )}

      {issues.map((iss, idx) => (
        <div key={idx} className="text-[12px] text-down font-medium">
          {t('intraday.paramClass.validationPrefix', { msg: iss.message })}
        </div>
      ))}

      {field.doc && (
        <div>
          <button
            type="button"
            className="inline-flex items-center gap-1 text-[11px] text-ink-3 hover:text-ink transition-colors"
            onClick={() => setShowDoc(v => !v)}
          >
            <BookOpen className="w-3 h-3" aria-hidden="true" />
            <span>{showDoc ? t('intraday.paramClass.hideDoc') : t('intraday.paramClass.showDoc')}</span>
            {showDoc ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
          </button>
          {showDoc && (
            <dl className="mt-2 grid gap-1.5 rounded border border-line bg-inset/60 p-2.5 text-[12px] text-ink-2">
              <div>
                <dt className="inline font-semibold text-ink">{t('intraday.paramClass.docWhat')} </dt>
                <dd className="inline">{field.doc.what}</dd>
              </div>
              <div>
                <dt className="inline font-semibold text-ink">{t('intraday.paramClass.docRole')} </dt>
                <dd className="inline">{field.doc.role}</dd>
              </div>
              <div>
                <dt className="inline font-semibold text-ink">{t('intraday.paramClass.docWhy')} </dt>
                <dd className="inline">{field.doc.why}</dd>
              </div>
              <div>
                <dt className="inline font-semibold text-ink">{t('intraday.paramClass.docRange')} </dt>
                <dd className="inline">{field.doc.range_hint}</dd>
              </div>
              <div>
                <dt className="inline font-semibold text-ink">{t('intraday.paramClass.docEffect')} </dt>
                <dd className="inline">{field.doc.effect_up_down}</dd>
              </div>
              <div>
                <dt className="inline font-semibold text-ink">{t('intraday.paramClass.docRelations')} </dt>
                <dd className="inline">{field.doc.relations}</dd>
              </div>
              <div>
                <dt className="inline font-semibold text-down">{t('intraday.paramClass.docPitfalls')} </dt>
                <dd className="inline">{field.doc.pitfalls}</dd>
              </div>
            </dl>
          )}
        </div>
      )}
    </div>
  );
};
