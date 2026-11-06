// Alerts page (CHG-2026-11-021): every notification event the dispatcher evaluated, delivered or not
// (GET /api/notifications/history). Read-only; nothing here re-decides a priority.

import type { Level } from './experimental';

export interface AlertEvent {
  recorded_at: string;
  event_type: string;
  entity?: string;
  entity_id?: string;
  state: string;
  human_priority: string;
  policy_reason?: string;
  delivered: boolean;
  suppressed: string | null;
  error?: string | null;
  title: string;
  body: string;
  evidence_ref?: string | null;
}

export interface AlertFilter {
  priority: 'all' | 'P0' | 'P1' | 'P2' | 'P3';
  query: string;
}

export const PRIORITY_LABEL: Record<string, string> = {
  P0: '紧急',
  P1: '重要',
  P2: '通知',
  P3: '仅记录',
};

export function priorityTone(event: AlertEvent): Level {
  if (!event.delivered && event.human_priority === 'P3') return 'missing';
  if (event.human_priority === 'P0') return 'bad';
  if (event.human_priority === 'P1') return 'warn';
  return 'ok';
}

export function filterAlerts(events: AlertEvent[], filter: AlertFilter): AlertEvent[] {
  const query = filter.query.trim().toLowerCase();
  return events.filter((e) => {
    if (filter.priority !== 'all' && e.human_priority !== filter.priority) return false;
    if (!query) return true;
    return [e.title, e.body, e.event_type, e.state].some((v) => String(v ?? '').toLowerCase().includes(query));
  });
}
