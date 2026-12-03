import type {
  Board,
  Dashboard,
  Facets,
  Meta,
  Status,
  TicketDetail,
  TicketFilters,
  TicketPage,
  TicketPatch,
  TimelineItem,
  User,
  ViewCounts,
} from './types';

export class ApiError extends Error {
  readonly status: number;
  readonly detail: unknown;

  constructor(status: number, detail: unknown) {
    super(typeof detail === 'string' ? detail : `Request failed (${status})`);
    this.status = status;
    this.detail = detail;
  }
}

let onUnauthorized: () => void = () => {};

/** Called on any 401 from the API, e.g. after the session cookie expired. */
export function setUnauthorizedHandler(handler: () => void) {
  onUnauthorized = handler;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (typeof init.body === 'string') headers.set('Content-Type', 'application/json');
  const res = await fetch(path, { ...init, headers, credentials: 'same-origin' });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    if (res.status === 401 && path !== '/api/login') onUnauthorized();
    throw new ApiError(res.status, (body as { detail?: unknown }).detail ?? res.statusText);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const json = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body) });

/** Filters as API query parameters (lists as repeated keys, defaults omitted). */
export function filterParams(f: Partial<TicketFilters>, extra: Record<string, string | number> = {}) {
  const params = new URLSearchParams();
  if (f.view && f.view !== 'all') params.set('view', f.view);
  if (f.q?.trim()) params.set('q', f.q.trim());
  f.status?.forEach((s) => params.append('status', s));
  f.priority?.forEach((p) => params.append('priority', p));
  f.assignee?.forEach((a) => params.append('assignee', a));
  if (f.sort && f.sort !== 'newest') params.set('sort', f.sort);
  for (const [k, v] of Object.entries(extra)) params.set(k, String(v));
  return params;
}

export const api = {
  me: () => request<User>('/api/me'),
  login: (username: string, password: string) => request<User>('/api/login', json('POST', { username, password })),
  logout: () => request<void>('/api/logout', { method: 'POST' }),
  meta: () => request<Meta>('/api/meta'),
  views: () => request<ViewCounts>('/api/views'),

  tickets: (f: TicketFilters, offset: number, signal?: AbortSignal) =>
    request<TicketPage>(`/api/tickets?${filterParams(f, { offset, limit: 50 })}`, { signal }),
  facets: (f: Omit<TicketFilters, 'status' | 'sort'>, signal?: AbortSignal) =>
    request<Facets>(`/api/tickets/facets?${filterParams(f)}`, { signal }),
  ticket: (id: number, signal?: AbortSignal) => request<TicketDetail>(`/api/tickets/${id}`, { signal }),
  updateTicket: (id: number, patch: TicketPatch) => request<TicketDetail>(`/api/tickets/${id}`, json('PATCH', patch)),
  bulkStatus: (ids: number[], status: Status) =>
    request<{ updated: number }>('/api/tickets/bulk-status', json('POST', { ids, status })),
  reply: (id: number, body: string) => request<TimelineItem>(`/api/tickets/${id}/comments`, json('POST', { body })),
  createTicket: (form: FormData) => request<{ id: number }>('/api/tickets', { method: 'POST', body: form }),
  deleteTicket: (id: number) => request<{ undo_token: string }>(`/api/tickets/${id}`, { method: 'DELETE' }),
  restoreTicket: (token: string) =>
    request<{ id: number }>(`/api/trash/${encodeURIComponent(token)}/restore`, { method: 'POST' }),

  board: (q: string, signal?: AbortSignal) =>
    request<Board>(`/api/board?${new URLSearchParams(q.trim() ? { q: q.trim() } : {})}`, { signal }),
  dashboard: (days: number, signal?: AbortSignal) => request<Dashboard>(`/api/dashboard?days=${days}`, { signal }),

  attachmentUrl: (id: number) => `/api/attachments/${id}`,
  exportUrl: (f: TicketFilters) => `/api/export.csv?${filterParams(f)}`,
};
