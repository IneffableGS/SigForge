import { useCallback, useEffect, useState } from 'react';
import { apiFetch } from '../utils/api';

export type AuditStream = 'events' | 'decisions';
export type AuditScope = 'runtime' | 'workspace';

export interface AuditItem {
  id: string;
  kind: string;
  origin: string | null;
  time: string | null;
  correlationId: string | null;
  traceId: string | null;
  refId: string | null;
  payloadPreview: string;
  payloadChars: number;
}

export interface AuditPage {
  items: AuditItem[];
  total: number;
  kinds: Record<string, number>;
  store: string | null;
  source: string | null;
  firstTime: string | null;
  lastTime: string | null;
  integrity: string | null;
}

const text = (v: unknown): string | null => (typeof v === 'string' && v ? v : null);

/** One GET /api/audit/log body; garbage reads as an empty page. */
export function parseAuditPage(body: any): AuditPage {
  const items: AuditItem[] = Array.isArray(body?.items)
    ? body.items
        .filter((r: any) => r && typeof r.id === 'string' && typeof r.kind === 'string')
        .map((r: any) => ({
          id: r.id,
          kind: r.kind,
          origin: text(r.origin),
          time: text(r.time),
          correlationId: text(r.correlation_id),
          traceId: text(r.trace_id),
          refId: text(r.ref_id),
          payloadPreview: typeof r.payload_preview === 'string' ? r.payload_preview : '',
          payloadChars: typeof r.payload_chars === 'number' ? r.payload_chars : 0,
        }))
    : [];
  const kinds: Record<string, number> = {};
  if (body?.kinds && typeof body.kinds === 'object') {
    for (const [k, n] of Object.entries(body.kinds)) if (typeof n === 'number') kinds[k] = n;
  }
  return {
    items,
    total: typeof body?.total === 'number' ? body.total : 0,
    kinds,
    store: text(body?.store),
    source: text(body?.source),
    firstTime: text(body?.first_time),
    lastTime: text(body?.last_time),
    integrity: text(body?.integrity),
  };
}

/**
 * A payload preview for reading: whole JSON is pretty-printed (`pretty`) or kept on one line; a preview cut
 * at the server's limit is not JSON, so only its \uXXXX escapes (json.dumps' ASCII default) are decoded.
 */
export function readablePayload(preview: string, pretty: boolean): string {
  try {
    return JSON.stringify(JSON.parse(preview), null, pretty ? 2 : undefined);
  } catch {
    return preview.replace(/\\u([0-9a-fA-F]{4})/g, (_, hex: string) => String.fromCharCode(parseInt(hex, 16)));
  }
}

/** Server-paged read of the persisted event bus / decision ledger (key-protected GET). */
export function useAuditLog(params: { stream: AuditStream; scope: AuditScope; kind: string; page: number; pageSize: number }) {
  const { stream, scope, kind, page, pageSize } = params;
  const [data, setData] = useState<AuditPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    const query = new URLSearchParams({ stream, scope, limit: String(pageSize), offset: String((Math.max(1, page) - 1) * pageSize) });
    if (kind) query.set('kind', kind);
    try {
      const res = await apiFetch(`/api/audit/log?${query.toString()}`);
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        setError(`HTTP ${res.status}${typeof body?.detail === 'string' ? `: ${body.detail}` : ''}`);
        setData(null);
      } else {
        setData(parseAuditPage(body));
        setError(null);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setData(null);
    } finally {
      setLoading(false);
    }
  }, [stream, scope, kind, page, pageSize]);

  useEffect(() => {
    void load();
  }, [load]);

  return { data, error, loading, refresh: load };
}
