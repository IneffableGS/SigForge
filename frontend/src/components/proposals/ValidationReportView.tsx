import React from 'react';

import { useI18n, type MessageKey } from '../../i18n';
import { FIELD_FAMILIES, isOneOf, similarRows, type ReportItem, type ValidationReport } from '../../utils/factorProposals';
import { NO_DATA, factorHref, isoDay, num, shortHash } from '../../utils/researchObjects';
import { Go } from '../ui/Go';
import { Tag } from '../ui/Tag';
import { Code, Facts, codeLabel } from './shared';

const Items: React.FC<{ items: ReportItem[]; tone: 'down' | 'warn' }> = ({ items, tone }) => {
  const { t } = useI18n();
  return (
    <ul className="m-0 list-none space-y-1 p-0 text-[14px]">
      {items.map((item, i) => (
        <li key={`${item.code}-${i}`} className="min-w-0 break-words">
          <span className={tone === 'down' ? 'text-down' : 'text-warn'}>{codeLabel(t, item.code)}</span>
          {item.message && <div className="text-[12px] text-ink-4">{t('proposals.report.backend', { message: item.message })}</div>}
        </li>
      ))}
    </ul>
  );
};

/** The server's check of a draft (or of a refused submission): every section as sent, a missing one as "--". */
export const ValidationReportView: React.FC<{ report: ValidationReport }> = ({ report }) => {
  const { t } = useI18n();
  const s = report.static;
  const c = report.coverage;
  const d = report.degenerate;
  const sim = report.similarity;
  const tr = report.truncation;
  const differing = tr ? tr.cuts.filter(cut => !cut.identical).map(cut => isoDay(cut.day)) : [];
  const rows = similarRows(report, 3);
  const incomplete = !s || !c || !d || !sim || !tr;

  const truncationText =
    !tr || tr.identical === null
      ? t('proposals.report.truncationNone')
      : tr.identical
        ? t('proposals.report.truncationSame')
        : t('proposals.report.truncationDiffer', { days: differing.join(', ') || NO_DATA });

  return (
    <div className="space-y-4" aria-label={t('proposals.report.title')}>
      <div className="flex flex-wrap items-center gap-2">
        <p className="sf-subhead m-0">{t('proposals.report.title')}</p>
        <Tag tone={report.ok ? 'up' : 'down'}>{report.ok ? t('proposals.report.okTag') : t('proposals.report.blockedTag')}</Tag>
      </div>
      <p className="text-[13px] text-ink-3">{t('proposals.notTrial')}</p>
      <Facts
        rows={[
          [t('proposals.report.lookback'), s ? t('proposals.report.lookbackValue', { days: s.lookback_days, nodes: s.nodes }) : NO_DATA],
          [
            t('proposals.report.family'),
            s
              ? t('proposals.report.familyValue', {
                  family: (s.families.length ? s.families : [s.family])
                    .map(f => (isOneOf(FIELD_FAMILIES, f) ? t(`proposals.reference.family.${f}` as MessageKey) : f))
                    .join(' + '),
                  start: isoDay(s.window_start),
                })
              : NO_DATA,
          ],
          [t('proposals.report.fields'), s ? <Code>{s.fields.join(', ')}</Code> : NO_DATA],
          [t('proposals.report.canonical'), s ? <Code>{s.canonical}</Code> : NO_DATA],
          [t('proposals.report.hash'), s ? <Code>{shortHash(s.expression_sha256)}</Code> : NO_DATA],
          [
            t('proposals.report.coverage'),
            c ? (
              <>
                {t('proposals.report.coverageValue', { scored: c.weeks_scored, total: c.weeks_total, symbols: c.median_symbols, minWeeks: c.min_weeks, minSymbols: c.min_symbols })}
                {c.insufficient && <span className="text-warn"> {t('proposals.report.coverageInsufficient')}</span>}
              </>
            ) : (
              NO_DATA
            ),
          ],
          [t('proposals.report.degenerate'), d ? t('proposals.report.degenerateValue', { weeks: d.weeks, of: d.of, limit: num(d.limit, 2) }) : NO_DATA],
          [
            t('proposals.report.similar'),
            !sim ? (
              NO_DATA
            ) : rows.length ? (
              <ul className="m-0 list-none space-y-1 p-0">
                {rows.map(r => (
                  <li key={r.factor} className="min-w-0 break-words">
                    <span className="inline-flex flex-wrap items-center gap-x-2">
                      {r.entries.length > 0 ? (
                        r.entries.map(id => (
                          <Go key={id} to={factorHref(id)} arrow={false} wrap>
                            {id}
                          </Go>
                        ))
                      ) : (
                        <Code>{r.factor}</Code>
                      )}
                      <span>{t('proposals.report.similarValue', { corr: num(r.correlation, 2), weeks: r.weeks })}</span>
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              t('proposals.report.similarNone')
            ),
          ],
          [t('proposals.report.truncation'), truncationText],
        ]}
      />
      {incomplete && <p className="text-[13px] text-ink-3">{t('proposals.report.missingPart')}</p>}
      {report.problems.length > 0 && (
        <div className="space-y-1">
          <p className="sf-subhead">{t('proposals.report.problems')}</p>
          <Items items={report.problems} tone="down" />
        </div>
      )}
      {report.warnings.length > 0 && (
        <div className="space-y-1">
          <p className="sf-subhead">{t('proposals.report.warnings')}</p>
          <Items items={report.warnings} tone="warn" />
        </div>
      )}
    </div>
  );
};
