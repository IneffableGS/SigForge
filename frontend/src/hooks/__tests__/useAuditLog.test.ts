import { describe, expect, it } from 'vitest';
import { parseAuditPage, readablePayload } from '../useAuditLog';

describe('readablePayload', () => {
  it('pretty-prints whole JSON and decodes escapes in a cut preview', () => {
    expect(readablePayload('{"a": "\\u8fa9\\u8bba"}', false)).toBe('{"a":"辩论"}');
    expect(readablePayload('{"a": 1}', true)).toBe('{\n  "a": 1\n}');
    expect(readablePayload('{"rationale": "PM: \\u8fa9\\u8bba', false)).toBe('{"rationale": "PM: 辩论');
  });
});

// Shape of a real GET /api/audit/log?stream=decisions body (workspace decision ledger, 2026-11-10).
const BODY = {
  items: [
    {
      id: '209',
      kind: 'ALPHA_GATE',
      origin: 'decision-ledger',
      time: '2026-11-10T01:06:12.000+00:00',
      trace_id: null,
      plane: null,
      ref_id: null,
      correlation_id: 'c-1',
      payload_preview: '{"allowed": false, "reason": "expected_edge_bps 0.8 below min_edge_bps 8.0"}',
      payload_chars: 77,
    },
    { id: 7, kind: 'X' },
  ],
  total: 209,
  kinds: { ALPHA_GATE: 132, ALPHA_DECISION_CREATED: 69, bad: 'x' },
  store: 'sigforge_decision_ledger.db',
  first_time: '2026-06-22T13:33:22+00:00',
  last_time: '2026-11-10T01:06:12+00:00',
  source: 'sigforge_decision_ledger.db:decision_ledger',
  stream: 'decisions',
  scope: 'workspace',
  integrity: 'append-only by convention; rows are not hash-chained or signed',
};

describe('parseAuditPage', () => {
  it('keeps well-formed rows, numeric kind counts and the integrity note', () => {
    const page = parseAuditPage(BODY);
    expect(page.items).toHaveLength(1);
    expect(page.items[0]).toMatchObject({ id: '209', kind: 'ALPHA_GATE', correlationId: 'c-1', traceId: null, payloadChars: 77 });
    expect(page.total).toBe(209);
    expect(page.kinds).toEqual({ ALPHA_GATE: 132, ALPHA_DECISION_CREATED: 69 });
    expect(page.integrity).toContain('not hash-chained');
  });

  it('reads garbage as an empty page', () => {
    expect(parseAuditPage(null)).toMatchObject({ items: [], total: 0, kinds: {}, source: null });
  });
});
