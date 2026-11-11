// Core quant literature library (CHG-2026-11-014): helpers for the read-only research view.
// Literature is a prior, never evidence; nothing here derives or fills a value that the
// registry does not carry.

export type Applicability = 'direct' | 'analog' | 'method-only';

export interface LiteraturePaper {
  paper_id: string;
  title: string;
  authors: string[];
  year: number | null;
  venue: string;
  volume?: string | null;
  issue?: string | null;
  pages?: string | null;
  doi?: string | null;
  url?: string | null;
  topics: string[];
  asset_class?: string;
  crypto_applicability: { level: Applicability; reason?: string };
  topic_summary?: string;
  reported_effect?: string | null;
  sigforge_refs: string[];
  sigforge_result: string;
  metadata_verified: boolean;
  claims_verified: boolean;
  note?: string | null;
  note_text?: string | null;
}

export interface LiteratureSummary {
  papers: number;
  metadata_verified: number;
  claims_verified: number;
  linked_to_sigforge: number;
  by_topic: Record<string, number>;
  by_applicability: Record<string, number>;
}

export interface LiteratureFilter {
  topic: string; // 'all' or a topic
  applicability: string; // 'all' or an Applicability
  linked: 'all' | 'linked' | 'unlinked';
  query: string;
}

const familyName = (author: string): string => {
  const parts = author.trim().split(/\s+/);
  return parts[parts.length - 1] || author;
};

export function formatCitation(p: LiteraturePaper): string {
  const names = p.authors.map(familyName);
  const who = names.length <= 1 ? names.join('') : `${names.slice(0, -1).join(', ')} & ${names[names.length - 1]}`;
  let where = p.venue;
  if (p.volume) where += ` ${p.volume}${p.issue ? `(${p.issue})` : ''}`;
  if (p.pages) where += `, ${p.pages}`;
  return `${who} (${p.year ?? '--'}). ${p.title}. ${where}.`;
}

export function filterPapers(papers: LiteraturePaper[], f: LiteratureFilter): LiteraturePaper[] {
  const q = f.query.trim().toLowerCase();
  return papers.filter((p) => {
    if (f.topic !== 'all' && !p.topics.includes(f.topic)) return false;
    if (f.applicability !== 'all' && p.crypto_applicability.level !== f.applicability) return false;
    if (f.linked === 'linked' && p.sigforge_refs.length === 0) return false;
    if (f.linked === 'unlinked' && p.sigforge_refs.length > 0) return false;
    if (!q) return true;
    return [p.title, p.authors.join(' '), p.venue, p.topic_summary ?? '', p.paper_id]
      .some((s) => s.toLowerCase().includes(q));
  });
}

export type ResultTone = 'negative' | 'active' | 'neutral';

export function resultTone(result: string): ResultTone {
  if (/negative|fail|withdrawn/i.test(result) && !/^in-/.test(result)) return 'negative';
  if (/^in-(evaluation|use)/.test(result)) return 'active';
  return 'neutral';
}

export function parseRef(ref: string): { kind: 'unit' | 'batch' | 'method' | 'doc' | 'other'; target: string } {
  const i = ref.indexOf(':');
  const kind = i > 0 ? ref.slice(0, i) : '';
  if (kind === 'unit' || kind === 'batch' || kind === 'method' || kind === 'doc') {
    return { kind, target: ref.slice(i + 1) };
  }
  return { kind: 'other', target: ref };
}

/** The factor-library entries whose declared `reference.literature` is this paper (exact id, nothing guessed). */
export function entriesCitingPaper<T extends { id: string; reference?: { literature?: string } | null }>(
  entries: readonly T[] | null | undefined,
  paperId: string,
): T[] {
  return (entries ?? []).filter((e) => e.reference?.literature === paperId);
}

/** In-app address a SigForge reference points to: a unit goes to validation, a batch to discovery; others have none. */
export function refHref(ref: string): string | null {
  const { kind } = parseRef(ref);
  if (kind === 'unit') return '#/research/validation';
  if (kind === 'batch') return '#/research/discovery';
  return null;
}
