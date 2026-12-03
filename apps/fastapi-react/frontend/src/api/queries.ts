import {
  keepPreviousData,
  QueryClient,
  queryOptions,
  useInfiniteQuery,
  useQuery,
  useSuspenseQuery,
} from '@tanstack/react-query';
import { api } from './client';
import type { TicketFilters } from './types';

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 30_000, retry: (count, error) => count < 2 && !(error as { status?: number }).status },
  },
});

/** Every key that shows ticket data; live updates and mutations refresh these. */
export const keys = {
  me: ['me'] as const,
  meta: ['meta'] as const,
  views: ['views'] as const,
  tickets: ['tickets'] as const,
  list: (f: TicketFilters) => ['tickets', 'list', f] as const,
  facets: (f: Omit<TicketFilters, 'status' | 'sort'>) => ['tickets', 'facets', f] as const,
  ticket: (id: number) => ['ticket', id] as const,
  board: (q: string) => ['board', q] as const,
  dashboard: (days: number) => ['dashboard', days] as const,
};

const LIVE_ROOTS = new Set(['views', 'tickets', 'ticket', 'board', 'dashboard']);

/** Refetch whatever is on screen that may show tickets (the rest is marked stale). */
export function refreshTicketData() {
  return queryClient.invalidateQueries({ predicate: (q) => LIVE_ROOTS.has(q.queryKey[0] as string) });
}

export const meQuery = queryOptions({ queryKey: keys.me, queryFn: api.me, staleTime: Infinity, retry: false });
export const metaQuery = queryOptions({ queryKey: keys.meta, queryFn: api.meta, staleTime: Infinity });

export const useMe = () => useSuspenseQuery(meQuery).data;
export const useMeta = () => useQuery(metaQuery);
export const useViewCounts = () => useQuery({ queryKey: keys.views, queryFn: api.views });

export function useTicketList(f: TicketFilters) {
  return useInfiniteQuery({
    queryKey: keys.list(f),
    queryFn: ({ pageParam, signal }) => api.tickets(f, pageParam, signal),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((n, p) => n + p.items.length, 0);
      return loaded < last.total ? loaded : undefined;
    },
    placeholderData: keepPreviousData,
  });
}

export function useFacets(f: TicketFilters) {
  const { status: _s, sort: _o, ...rest } = f;
  return useQuery({
    queryKey: keys.facets(rest),
    queryFn: ({ signal }) => api.facets(rest, signal),
    placeholderData: keepPreviousData,
  });
}

export const useTicket = (id: number) =>
  useQuery({ queryKey: keys.ticket(id), queryFn: ({ signal }) => api.ticket(id, signal), retry: false });

export const useBoard = (q: string) =>
  useQuery({ queryKey: keys.board(q), queryFn: ({ signal }) => api.board(q, signal), placeholderData: keepPreviousData });

export const DASHBOARD_RANGES = [7, 30, 90] as const;
export type DashboardRange = (typeof DASHBOARD_RANGES)[number];

/** The `range` URL parameter of the dashboard (30 days unless 7 or 90 is asked for). */
export function dashboardRange(params: URLSearchParams): DashboardRange {
  const requested = Number(params.get('range'));
  return (DASHBOARD_RANGES as readonly number[]).includes(requested) ? (requested as DashboardRange) : 30;
}

export const dashboardQuery = (days: number) =>
  queryOptions({ queryKey: keys.dashboard(days), queryFn: ({ signal }) => api.dashboard(days, signal) });

export const useDashboard = (days: number) => useQuery({ ...dashboardQuery(days), placeholderData: keepPreviousData });
