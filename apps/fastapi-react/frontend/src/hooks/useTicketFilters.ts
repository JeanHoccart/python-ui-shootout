import { useCallback, useMemo, useOptimistic, useRef, useTransition } from 'react';
import { useNavigate, useSearchParams } from 'react-router';
import { PRIORITIES, STATUSES, type Priority, type Sort, type Status, type TicketFilters, type View } from '../api/types';

const VIEWS: View[] = ['all', 'mine', 'unassigned', 'urgent'];
const SORTS: Sort[] = ['newest', 'oldest', 'priority'];

const list = <T extends string>(value: string | null, allowed?: readonly T[]): T[] =>
  (value ?? '')
    .split(',')
    .filter(Boolean)
    .filter((v): v is T => !allowed || (allowed as readonly string[]).includes(v));

export function parseFilters(params: URLSearchParams): TicketFilters {
  const view = params.get('view') as View | null;
  const sort = params.get('sort') as Sort | null;
  return {
    view: view && VIEWS.includes(view) ? view : 'all',
    q: params.get('q') ?? '',
    status: list<Status>(params.get('status'), STATUSES),
    priority: list<Priority>(params.get('priority'), PRIORITIES),
    assignee: list<string>(params.get('assignee')),
    sort: sort && SORTS.includes(sort) ? sort : 'newest',
  };
}

/** The browser URL form of the filters: readable, defaults omitted, lists comma-separated. */
export function filtersToSearch(f: Partial<TicketFilters>): URLSearchParams {
  const params = new URLSearchParams();
  if (f.view && f.view !== 'all') params.set('view', f.view);
  if (f.q) params.set('q', f.q);
  if (f.status?.length) params.set('status', f.status.join(','));
  if (f.priority?.length) params.set('priority', f.priority.join(','));
  if (f.assignee?.length) params.set('assignee', f.assignee.join(','));
  if (f.sort && f.sort !== 'newest') params.set('sort', f.sort);
  return params;
}

/**
 * View, search, filters and sort live in the URL, so Back and shared links restore them.
 *
 * The router commits a navigation asynchronously, so the controls show the requested filters
 * optimistically until the URL catches up: two quick clicks build on each other instead of the
 * second one starting again from the old URL.
 */
/** The filters of the current URL: what the list, its counts and the export show. */
export function useUrlFilters() {
  const [params] = useSearchParams();
  return useMemo(() => parseFilters(params), [params]);
}

export function useTicketFilters() {
  const navigate = useNavigate();
  const committed = useUrlFilters();
  const [filters, setOptimistic] = useOptimistic(committed);
  const [, startTransition] = useTransition();
  const latest = useRef(filters);
  latest.current = filters;

  const setFilters = useCallback(
    (patch: Partial<TicketFilters>) => {
      const next = { ...latest.current, ...patch };
      latest.current = next;
      startTransition(async () => {
        setOptimistic(next);
        await navigate({ search: filtersToSearch(next).toString() });
      });
    },
    [navigate, setOptimistic],
  );
  return [filters, setFilters] as const;
}
