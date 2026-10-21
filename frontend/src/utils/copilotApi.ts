import { apiFetch } from './api';
import type { components } from '../generated/openapi';

/** Mirrors src/sigforge/application/copilot/session.py (datetimes are ISO strings). */
export interface Turn {
  role: 'user' | 'assistant' | 'tool' | 'note';
  content: string;
  tool: string | null;
  args: Record<string, unknown> | null;
  status: string | null;
  at: string;
}

export interface PendingConfirmation {
  confirmation_id: string;
  tool: string;
  args: Record<string, unknown>;
  description: string;
  expires_at: string;
}

export type CopilotStatus = 'running' | 'awaiting_confirmation' | 'completed' | 'failed';

export interface CopilotSession {
  session_id: string;
  created_at: string;
  skill: string | null;
  status: CopilotStatus;
  turns: Turn[];
  pending: PendingConfirmation | null;
  failure: string | null;
}

export interface CopilotSkill {
  name: string;
  description: string;
}

export type ApiResult<T> = { ok: true; data: T } | { ok: false; status: number; detail: string };

type StartBody = components['schemas']['StartSessionBody'];
type ConfirmBody = components['schemas']['ConfirmBody'];

const SESSION_KEY = 'sigforge.copilot.lastSessionId';

function detailOf(body: unknown, fallback: string): string {
  const d = (body as { detail?: unknown } | null)?.detail;
  if (typeof d === 'string') return d;
  if (d !== undefined && d !== null) {
    try {
      return JSON.stringify(d);
    } catch {
      return fallback;
    }
  }
  return fallback;
}

/** Turn a pending backend response into an ApiResult; literal route paths stay at the call sites. */
async function settle<T>(pending: Promise<Response>): Promise<ApiResult<T>> {
  let res: Response;
  try {
    res = await pending;
  } catch (e) {
    return { ok: false, status: 0, detail: e instanceof Error ? e.message : 'NETWORK_ERROR' };
  }
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    body = null;
  }
  if (res.ok) return { ok: true, data: body as T };
  return { ok: false, status: res.status, detail: detailOf(body, res.statusText || `HTTP_${res.status}`) };
}

const JSON_HEADERS = { 'Content-Type': 'application/json' };

export function listSkills(): Promise<ApiResult<{ skills: CopilotSkill[] }>> {
  return settle(apiFetch('/api/copilot/skills'));
}

export function startSession(message: string, skill: string | null): Promise<ApiResult<CopilotSession>> {
  const body: StartBody = { message, skill };
  return settle(apiFetch('/api/copilot/sessions', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(body) }));
}

export function getSession(id: string): Promise<ApiResult<CopilotSession>> {
  return settle(apiFetch(`/api/copilot/sessions/${encodeURIComponent(id)}`));
}

export function confirm(
  id: string,
  confirmationId: string,
  approve: boolean,
  operator: string,
): Promise<ApiResult<CopilotSession>> {
  const body: ConfirmBody = { confirmation_id: confirmationId, approve, operator };
  return settle(
    apiFetch(`/api/copilot/sessions/${encodeURIComponent(id)}/confirm`, {
      method: 'POST',
      headers: JSON_HEADERS,
      body: JSON.stringify(body),
    }),
  );
}

export function lastSessionId(): string | null {
  try {
    return localStorage.getItem(SESSION_KEY);
  } catch {
    return null;
  }
}

export function rememberSessionId(id: string): void {
  try {
    localStorage.setItem(SESSION_KEY, id);
  } catch {
    // storage unavailable: restore-on-reload is a convenience only
  }
}
