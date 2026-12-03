import {
  ActionBar,
  Anchor,
  Box,
  Button,
  Checkbox,
  EmptyState,
  Group,
  Highlight,
  Loader,
  MultiSelect,
  Select,
  Skeleton,
  Table,
  Text,
  Title,
  Toggle,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { IconFilterOff, IconInbox, IconSortDescending } from '@tabler/icons-react';
import { useMutation } from '@tanstack/react-query';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router';
import { api } from '../api/client';
import { refreshTicketData, useFacets, useMeta, useTicketList } from '../api/queries';
import { PRIORITIES, STATUSES, type Sort, type Status, type TicketRow, type View } from '../api/types';
import { ExportButton } from '../components/ExportButton';
import { TicketPanel } from '../components/TicketPanel';
import { AssigneeLabel, PriorityBadge, RelativeTime, StatusBadge } from '../components/TicketBits';
import { useTicketFilters, useUrlFilters } from '../hooks/useTicketFilters';
import { capitalize, formatNumber, STATUS_COLOR, ticketCount } from '../lib/format';

const VIEW_TITLE: Record<View, string> = {
  all: 'All tickets',
  mine: 'My tickets',
  unassigned: 'Unassigned',
  urgent: 'Urgent',
};

export function TicketsPage() {
  const { ticketId } = useParams();
  const { search } = useLocation();
  const navigate = useNavigate();
  const openId = ticketId ? Number(ticketId) : null;

  return (
    <Box className="split">
      <Box className="split-main">
        <TicketList openId={openId} />
      </Box>
      {openId !== null && (
        <TicketPanel key={openId} id={openId} onClose={() => navigate({ pathname: '/tickets', search })} />
      )}
    </Box>
  );
}

function TicketList({ openId }: { openId: number | null }) {
  const filters = useUrlFilters();
  const [, setFilters] = useTicketFilters();
  const list = useTicketList(filters);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const scroller = useRef<HTMLDivElement>(null);
  const sentinel = useRef<HTMLDivElement>(null);
  const { search } = useLocation();

  const rows = useMemo(() => list.data?.pages.flatMap((p) => p.items) ?? [], [list.data]);
  const total = list.data?.pages[0]?.total;

  // A new filter set starts from the top with nothing selected.
  const filterKey = JSON.stringify(filters);
  useEffect(() => {
    setSelected(new Set());
    scroller.current?.scrollTo({ top: 0 });
  }, [filterKey]);

  // Infinite scroll: load the next 50 rows when the end of the table comes into view.
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = list;
  useEffect(() => {
    const node = sentinel.current;
    if (!node || !hasNextPage) return;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry?.isIntersecting && !isFetchingNextPage) void fetchNextPage();
      },
      { root: scroller.current, rootMargin: '600px 0px' },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage, rows.length]);

  const toggleRow = (id: number, checked: boolean) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (checked) next.add(id);
      else next.delete(id);
      return next;
    });
  const allChecked = rows.length > 0 && rows.every((r) => selected.has(r.id));
  const someChecked = !allChecked && rows.some((r) => selected.has(r.id));

  const ticketLink = (id: number) => ({ pathname: `/tickets/${id}`, search });
  const clearFilters = () => setFilters({ q: '', status: [], priority: [], assignee: [] });

  return (
    <Box className="list-layout">
      <FilterBar total={total} fetching={list.isPlaceholderData} />

      <Box ref={scroller} className="list-scroller">
        {list.isPending ? (
          <TableSkeleton />
        ) : rows.length === 0 ? (
          <EmptyState
            mt={64}
            icon={<IconInbox size={28} />}
            withIndicatorBackground
            title="No tickets match these filters"
            description="Try another search, or clear the filters to see every ticket in this view."
          >
            <EmptyState.Actions>
              <Button variant="light" leftSection={<IconFilterOff size={16} />} onClick={clearFilters}>
                Clear filters
              </Button>
            </EmptyState.Actions>
          </EmptyState>
        ) : (
          <Table stickyHeader highlightOnHover layout="fixed" className="ticket-table" style={{ opacity: list.isPlaceholderData ? 0.6 : 1 }}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th w={40}>
                  <Checkbox
                    size="xs"
                    aria-label="Select all loaded tickets"
                    checked={allChecked}
                    indeterminate={someChecked}
                    onChange={(e) => setSelected(e.currentTarget.checked ? new Set(rows.map((r) => r.id)) : new Set())}
                  />
                </Table.Th>
                <Table.Th w={76}>ID</Table.Th>
                <Table.Th>Subject</Table.Th>
                <Table.Th w={170} className="col-customer">
                  Customer
                </Table.Th>
                <Table.Th w={104}>Status</Table.Th>
                <Table.Th w={108} className="col-priority">Priority</Table.Th>
                <Table.Th w={170} className="col-assignee">Assignee</Table.Th>
                <Table.Th w={110} className="col-updated">Updated</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((t) => (
                <TicketTableRow
                  key={t.id}
                  ticket={t}
                  q={filters.q}
                  open={t.id === openId}
                  checked={selected.has(t.id)}
                  onCheck={toggleRow}
                  to={ticketLink(t.id)}
                />
              ))}
            </Table.Tbody>
          </Table>
        )}
        <div ref={sentinel} />
        {isFetchingNextPage && (
          <Group justify="center" p="md">
            <Loader size="sm" />
            <Text size="sm" c="dimmed">
              Loading more tickets…
            </Text>
          </Group>
        )}
        {!hasNextPage && rows.length > 50 && (
          <Text ta="center" size="xs" c="dimmed" p="md">
            End of the list
          </Text>
        )}
      </Box>

      <BulkBar selected={selected} onDone={() => setSelected(new Set())} />
    </Box>
  );
}

interface RowProps {
  ticket: TicketRow;
  q: string;
  open: boolean;
  checked: boolean;
  onCheck: (id: number, checked: boolean) => void;
  to: { pathname: string; search: string };
}

function TicketTableRow({ ticket: t, q, open, checked, onCheck, to }: RowProps) {
  const term = q.trim();
  return (
    <Table.Tr data-open={open || undefined} bg={checked ? 'var(--mantine-primary-color-light)' : undefined}>
      <Table.Td>
        <Checkbox
          size="xs"
          aria-label={`Select ticket #${t.id}`}
          checked={checked}
          onChange={(e) => onCheck(t.id, e.currentTarget.checked)}
        />
      </Table.Td>
      <Table.Td>
        <Text size="sm" c="dimmed" ff="monospace">
          #{t.id}
        </Text>
      </Table.Td>
      <Table.Td className="col-subject">
        <Anchor
          component={Link}
          to={to}
          size="sm"
          fw={500}
          c="var(--mantine-color-text)"
          className="subject-link"
          title={t.subject}
        >
          <Highlight component="span" highlight={term} size="sm" inherit>
            {t.subject}
          </Highlight>
        </Anchor>
      </Table.Td>
      <Table.Td className="col-customer">
        <Highlight highlight={term} size="sm" truncate>
          {t.customer_name}
        </Highlight>
      </Table.Td>
      <Table.Td>
        <StatusBadge status={t.status} />
      </Table.Td>
      <Table.Td className="col-priority">
        <PriorityBadge priority={t.priority} />
      </Table.Td>
      <Table.Td className="col-assignee">
        <AssigneeLabel name={t.assignee_name} />
      </Table.Td>
      <Table.Td className="col-updated">
        <RelativeTime iso={t.updated_at} />
      </Table.Td>
    </Table.Tr>
  );
}

function FilterBar({ total, fetching }: { total: number | undefined; fetching: boolean }) {
  const [filters, setFilters] = useTicketFilters();
  const applied = useUrlFilters(); // the controls may run ahead of the URL for a moment
  const facets = useFacets(applied).data;
  const meta = useMeta().data;

  const assigneeOptions = [
    { value: 'unassigned', label: 'Unassigned' },
    ...(meta?.users ?? []).map((u) => ({ value: String(u.id), label: u.display_name })),
  ];
  const toggleStatus = (s: Status) =>
    setFilters({ status: filters.status.includes(s) ? filters.status.filter((x) => x !== s) : [...filters.status, s] });

  return (
    <Box className="list-toolbar">
      <Group justify="space-between" wrap="nowrap" gap="sm" mb={12}>
        <Group gap="sm" align="baseline" wrap="wrap" miw={0} style={{ flex: 1 }}>
          <Title order={1} size="h3">
            {VIEW_TITLE[applied.view]}
          </Title>
          <Group gap={6} wrap="nowrap">
            {total !== undefined && (
              <Text size="sm" c="dimmed" fw={500}>
                {ticketCount(total)}
              </Text>
            )}
            {fetching && <Loader size={12} />}
          </Group>
        </Group>
        <ExportButton filters={applied} />
      </Group>
      <Box className="filter-bar">
        <Group gap={6} role="group" aria-label="Status" wrap="wrap">
          {STATUSES.map((s) => {
            const count = facets?.status[s];
            const label = count === undefined ? capitalize(s) : `${capitalize(s)} ${formatNumber(count)}`;
            return (
              <Toggle
                key={s}
                size="sm"
                autoWidth
                radius="xl"
                variant="light"
                color={STATUS_COLOR[s]}
                active={filters.status.includes(s)}
                onActiveChange={() => toggleStatus(s)}
                aria-label={label}
                className="status-toggle"
              >
                <span className={`status-dot status-dot-${s}`} aria-hidden />
                {capitalize(s)}
                <Text span size="xs" c="dimmed" ml={6} fw={600}>
                  {count === undefined ? '…' : formatNumber(count)}
                </Text>
              </Toggle>
            );
          })}
        </Group>
        <MultiSelect
          aria-label="Priority"
          placeholder={filters.priority.length ? undefined : 'Priority'}
          data={PRIORITIES.map((p) => ({ value: p, label: capitalize(p) }))}
          value={filters.priority}
          onChange={(v) => setFilters({ priority: v as typeof filters.priority })}
          clearable
          size="sm"
          className="filter-select"
        />
        <MultiSelect
          aria-label="Assignee"
          placeholder={filters.assignee.length ? undefined : 'Assignee'}
          data={assigneeOptions}
          value={filters.assignee}
          onChange={(v) => setFilters({ assignee: v })}
          clearable
          size="sm"
          className="filter-select"
        />
        <Select
          aria-label="Sort"
          leftSection={<IconSortDescending size={16} />}
          data={[
            { value: 'newest', label: 'Newest' },
            { value: 'oldest', label: 'Oldest' },
            { value: 'priority', label: 'Priority' },
          ]}
          value={filters.sort}
          onChange={(v) => setFilters({ sort: (v ?? 'newest') as Sort })}
          allowDeselect={false}
          size="sm"
          className="sort-select"
        />
      </Box>
    </Box>
  );
}

function BulkBar({ selected, onDone }: { selected: Set<number>; onDone: () => void }) {
  const [value, setValue] = useState<string | null>(null);
  const bulk = useMutation({
    mutationFn: async (status: Status) => {
      const ids = [...selected];
      await api.bulkStatus(ids, status);
      await refreshTicketData(); // the list shows the new state before we say it's done
      return ids.length;
    },
    onSuccess: (n) => {
      notifications.show({ color: 'green', message: `${ticketCount(n)} updated` });
      onDone();
    },
    onError: (e) => notifications.show({ color: 'red', title: 'Could not update tickets', message: e.message }),
    onSettled: () => setValue(null),
  });

  return (
    <ActionBar opened={selected.size > 0} onClose={onDone} aria-label="Bulk actions">
      <Text size="sm" fw={600} px="xs">
        {formatNumber(selected.size)} selected
      </Text>
      <ActionBar.Divider />
      <Select
        aria-label="Set status"
        placeholder="Set status…"
        data={STATUSES.map((s) => ({ value: s, label: capitalize(s) }))}
        value={value}
        onChange={(v) => {
          setValue(v);
          if (v) bulk.mutate(v as Status);
        }}
        disabled={bulk.isPending}
        size="sm"
        w={160}
        comboboxProps={{ withinPortal: true, zIndex: 400 }}
      />
      {bulk.isPending && <Loader size="xs" />}
      <ActionBar.CloseButton aria-label="Clear selection" />
    </ActionBar>
  );
}

function TableSkeleton() {
  return (
    <Box p="md">
      {Array.from({ length: 12 }, (_, i) => (
        <Skeleton key={i} h={28} mb={12} radius="sm" />
      ))}
    </Box>
  );
}
