import type { Action, AgentMode, ChatReply, History } from '@/types/agent';
import type { Appointment, AppointmentRequest, DaySlots } from '@/types/appointment';
import type { ApiMode, Health, Property, PropertyPage } from '@/types/property';
import type { Language } from '@/i18n';

/** A failure with a code that the interface knows how to translate. */
export class ApiError extends Error {
  readonly code: string;

  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

export function codeOf(error: unknown): string {
  return error instanceof ApiError ? error.code : 'internal';
}

type Query = Record<string, string | number | string[] | undefined>;

interface Options {
  query?: Query;
  body?: unknown;
  signal?: AbortSignal;
}

const SLOWEST_ANSWER_MS = 90_000;

async function request<T>(method: string, path: string, options: Options = {}): Promise<T> {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(options.query ?? {})) {
    for (const item of Array.isArray(value) ? value : [value]) {
      if (item !== undefined && item !== '') query.append(key, String(item));
    }
  }
  let response: Response;
  try {
    response = await fetch(`/api${path}?${query}`, {
      method,
      headers: options.body ? { 'Content-Type': 'application/json' } : undefined,
      body: options.body ? JSON.stringify(options.body) : undefined,
      signal: options.signal ?? AbortSignal.timeout(SLOWEST_ANSWER_MS),
    });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new ApiError('network', 'The server did not answer.');
  }
  const answer = await response.json().catch(() => null);
  if (!answer) throw new ApiError('network', response.statusText);
  if (!answer.success) throw new ApiError(answer.code ?? 'internal', answer.error ?? '');
  return answer.data;
}

const id = encodeURIComponent;

export const api = {
  health: (signal?: AbortSignal) => request<Health>('GET', '/health', { signal }),

  search: (mode: ApiMode, query: Query, signal?: AbortSignal) =>
    request<PropertyPage>('GET', '/properties/search', { query: { ...query, mode }, signal }),
  property: (mode: ApiMode, propertyId: string, signal?: AbortSignal) =>
    request<Property>('GET', `/properties/${id(propertyId)}`, { query: { mode }, signal }),

  slots: (mode: ApiMode, propertyId: string, date: string, signal?: AbortSignal) =>
    request<DaySlots>('GET', '/appointments/available-slots', {
      query: { mode, propertyId, date },
      signal,
    }),
  requestVisit: (mode: ApiMode, body: AppointmentRequest) =>
    request<Appointment>('POST', '/appointments', { query: { mode }, body }),
  visit: (visitId: string, signal?: AbortSignal) =>
    request<Appointment>('GET', `/appointments/${id(visitId)}`, { signal }),
  cancelVisit: (visitId: string) => request<Appointment>('DELETE', `/appointments/${id(visitId)}`),

  startChat: (
    mode: ApiMode,
    body: { agentMode: AgentMode; propertyId?: string; language: Language },
  ) => request<ChatReply>('POST', '/agent/session/start', { query: { mode }, body }),
  sendMessage: (body: { sessionId: string; message: string; action?: Action }) =>
    request<ChatReply>('POST', '/agent/chat', { body }),
  history: (sessionId: string) =>
    request<History>('GET', `/agent/session/${id(sessionId)}/history`),
  endChat: (sessionId: string) =>
    request<null>('POST', '/agent/session/end', { body: { sessionId } }),
};
