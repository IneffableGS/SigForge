import { describe, expect, it } from 'vitest';

import {
  filterPapers,
  entriesCitingPaper,
  formatCitation,
  parseRef,
  refHref,
  resultTone,
  type LiteraturePaper,
} from '../literature';

const paper = (over: Partial<LiteraturePaper> = {}): LiteraturePaper => ({
  paper_id: 'liu-tsyvinski-wu-2022',
  title: 'Common Risk Factors in Cryptocurrency',
  authors: ['Yukun Liu', 'Aleh Tsyvinski', 'Xi Wu'],
  year: 2022,
  venue: 'The Journal of Finance',
  volume: '77',
  issue: '2',
  pages: '1133-1177',
  doi: '10.1111/jofi.13119',
  url: 'https://doi.org/10.1111/jofi.13119',
  topics: ['crypto', 'momentum-reversal'],
  crypto_applicability: { level: 'direct', reason: 'r' },
  topic_summary: 'Market, size and momentum factors',
  reported_effect: null,
  sigforge_refs: ['batch:DISCOVERY-B4-1104'],
  sigforge_result: 'exploratory-negative (DISCOVERY-B4-1104)',
  metadata_verified: true,
  claims_verified: false,
  note: null,
  ...over,
});

describe('literature library helpers', () => {
  it('formats a citation from verified metadata only', () => {
    expect(formatCitation(paper())).toBe(
      'Liu, Tsyvinski & Wu (2022). Common Risk Factors in Cryptocurrency. The Journal of Finance 77(2), 1133-1177.',
    );
    expect(formatCitation(paper({ volume: null, issue: null, pages: null, authors: ['A One'] }))).toBe(
      'One (2022). Common Risk Factors in Cryptocurrency. The Journal of Finance.',
    );
  });

  it('filters by topic, applicability, link status and text', () => {
    const papers = [
      paper(),
      paper({ paper_id: 'corsi-2009', title: 'HAR', authors: ['Fulvio Corsi'], topics: ['volatility'], sigforge_refs: [],
              crypto_applicability: { level: 'method-only', reason: '' } }),
    ];
    expect(filterPapers(papers, { topic: 'volatility', applicability: 'all', linked: 'all', query: '' })
      .map((p) => p.paper_id)).toEqual(['corsi-2009']);
    expect(filterPapers(papers, { topic: 'all', applicability: 'direct', linked: 'all', query: '' })).toHaveLength(1);
    expect(filterPapers(papers, { topic: 'all', applicability: 'all', linked: 'unlinked', query: '' })
      .map((p) => p.paper_id)).toEqual(['corsi-2009']);
    expect(filterPapers(papers, { topic: 'all', applicability: 'all', linked: 'all', query: 'tsyvinski' })).toHaveLength(1);
  });

  it('classifies SigForge results without inventing a verdict', () => {
    expect(resultTone('exploratory-negative (DISCOVERY-B4-1104)')).toBe('negative');
    expect(resultTone('in-evaluation (H-FUND-4H)')).toBe('active');
    expect(resultTone('in-use-method')).toBe('active');
    expect(resultTone('not-tested')).toBe('neutral');
    expect(resultTone('something else')).toBe('neutral');
  });

  it('splits a sigforge ref into kind and target', () => {
    expect(parseRef('unit:H-FUND-4H')).toEqual({ kind: 'unit', target: 'H-FUND-4H' });
    expect(parseRef('method:src/a.py')).toEqual({ kind: 'method', target: 'src/a.py' });
    expect(parseRef('odd')).toEqual({ kind: 'other', target: 'odd' });
  });
});

describe('entriesCitingPaper', () => {
  const entries = [
    { id: 'LOWVOL-28D-1W', reference: { literature: 'frazzini-pedersen-2014' } },
    { id: 'MOM-28D-1W', reference: { literature: 'liu-tsyvinski-wu-2022' } },
    { id: 'SIZE-QV90-1W', reference: { literature: 'liu-tsyvinski-wu-2022' } },
    { id: 'REV-7D-1W', reference: {} },
  ];

  it('matches the declared paper id exactly', () => {
    expect(entriesCitingPaper(entries, 'liu-tsyvinski-wu-2022').map((e) => e.id)).toEqual(['MOM-28D-1W', 'SIZE-QV90-1W']);
    expect(entriesCitingPaper(entries, 'liu-tsyvinski')).toEqual([]);
  });

  it('is empty when the catalog is not read', () => {
    expect(entriesCitingPaper(null, 'x')).toEqual([]);
    expect(entriesCitingPaper(undefined, 'x')).toEqual([]);
  });
});

describe('refHref', () => {
  it('links units to validation and batches to discovery only', () => {
    expect(refHref('unit:H-LOWVOL-1W')).toBe('#/research/validation');
    expect(refHref('batch:DISCOVERY-B4-1104')).toBe('#/research/discovery');
    expect(refHref('method:src/a.py')).toBeNull();
    expect(refHref('doc:docs/x.md')).toBeNull();
    expect(refHref('odd')).toBeNull();
  });
});
