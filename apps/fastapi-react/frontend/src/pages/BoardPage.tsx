import {
  DndContext,
  DragOverlay,
  PointerSensor,
  pointerWithin,
  rectIntersection,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type CollisionDetection,
  type DragEndEvent,
} from '@dnd-kit/core';
import { ActionIcon, Anchor, Avatar, Badge, Box, Group, Menu, Paper, Skeleton, Stack, Text, Title } from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { IconArrowsExchange, IconGripVertical } from '@tabler/icons-react';
import { useMutation } from '@tanstack/react-query';
import { memo, useCallback, useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router';
import { api } from '../api/client';
import { keys, queryClient, refreshTicketData, useBoard } from '../api/queries';
import { STATUSES, type Board, type Status, type TicketRow } from '../api/types';
import { PriorityBadge, UserAvatar } from '../components/TicketBits';
import { TicketPanel } from '../components/TicketPanel';
import { filtersToSearch } from '../hooks/useTicketFilters';
import { capitalize, formatNumber } from '../lib/format';

// Prefer the column under the pointer; fall back to overlap (e.g. when dropped between columns).
const collision: CollisionDetection = (args) => {
  const hits = pointerWithin(args);
  return hits.length > 0 ? hits : rectIntersection(args);
};

/** The board column under a viewport point, if any (the drag overlay may be on top). */
function columnAt(x: number, y: number): Status | undefined {
  for (const element of document.elementsFromPoint(x, y)) {
    const column = element.closest<HTMLElement>('[data-column]');
    if (column) return column.dataset.column as Status;
  }
  return undefined;
}

/** Optimistically move a card to the top of another column. */
function moveCard(board: Board, id: number, to: Status): Board {
  let card: TicketRow | undefined;
  const columns = board.columns.map((c) => {
    const found = c.tickets.find((t) => t.id === id);
    if (!found) return c;
    card = found;
    return { ...c, total: c.total - 1, tickets: c.tickets.filter((t) => t.id !== id) };
  });
  if (!card) return board;
  const moved: TicketRow = { ...card, status: to, updated_at: new Date().toISOString().replace(/\.\d+Z$/, 'Z') };
  return {
    columns: columns.map((c) =>
      c.status === to ? { ...c, total: c.total + 1, tickets: [moved, ...c.tickets].slice(0, 20) } : c,
    ),
  };
}

export function BoardPage() {
  const { ticketId } = useParams();
  const { search } = useLocation();
  const navigate = useNavigate();
  const q = new URLSearchParams(search).get('q') ?? '';
  const board = useBoard(q);
  const [dragged, setDragged] = useState<TicketRow | null>(null);
  // No activation distance: dragging starts from the grip handle only, so links stay clickable.
  const sensors = useSensors(useSensor(PointerSensor));
  const openId = ticketId ? Number(ticketId) : null;

  const move = useMutation({
    mutationFn: ({ id, status }: { id: number; status: Status }) => api.updateTicket(id, { status }),
    onMutate: async ({ id, status }) => {
      await queryClient.cancelQueries({ queryKey: keys.board(q) });
      const previous = queryClient.getQueryData<Board>(keys.board(q));
      if (previous) queryClient.setQueryData(keys.board(q), moveCard(previous, id, status));
      return { previous };
    },
    onSuccess: (detail) => queryClient.setQueryData(keys.ticket(detail.id), detail),
    onError: (e, _vars, context) => {
      if (context?.previous) queryClient.setQueryData(keys.board(q), context.previous);
      notifications.show({ color: 'red', title: 'Could not move the ticket', message: e.message });
    },
    onSettled: () => refreshTicketData(),
  });

  const { mutate } = move;
  const onMove = useCallback((id: number, status: Status) => mutate({ id, status }), [mutate]);

  // A card lands in the column under the pointer when it is released. dnd-kit's `over` comes
  // from the last render after a pointer move, and a quick flick on a busy main thread can be
  // released before that render (then `over` is still the starting column), so the release point
  // decides and `over` is the fallback.
  const releasedAt = useRef<{ x: number; y: number } | null>(null);
  useEffect(() => {
    const onUp = (e: PointerEvent) => (releasedAt.current = { x: e.clientX, y: e.clientY });
    window.addEventListener('pointerup', onUp, true);
    return () => window.removeEventListener('pointerup', onUp, true);
  }, []);

  const onDragEnd = ({ active, over }: DragEndEvent) => {
    setDragged(null);
    const point = releasedAt.current;
    const to = (point ? columnAt(point.x, point.y) : undefined) ?? (over?.id as Status | undefined);
    const from = (active.data.current as { ticket: TicketRow } | undefined)?.ticket.status;
    if (to && from && to !== from) move.mutate({ id: Number(active.id), status: to });
  };

  return (
    <Box className="split">
      <Box className="split-main board-scroller">
        <Group justify="space-between" mb="md" px="md" pt="md">
          <Title order={1} size="h3">
            Board
          </Title>
          <Text size="sm" c="dimmed" visibleFrom="sm">
            Drag a card by its handle, or use its Move menu
          </Text>
        </Group>
        <DndContext
          sensors={sensors}
          collisionDetection={collision}
          onDragStart={({ active }) => {
            releasedAt.current = null;
            setDragged((active.data.current as { ticket: TicketRow }).ticket);
          }}
          onDragCancel={() => setDragged(null)}
          onDragEnd={onDragEnd}
        >
          <Box className="board-columns">
            {board.isPending
              ? STATUSES.map((s) => <Skeleton key={s} h={480} radius="md" />)
              : board.data?.columns.map((column) => (
                  <BoardColumnView
                    key={column.status}
                    status={column.status}
                    total={column.total}
                    tickets={column.tickets}
                    q={q}
                    search={search}
                    onMove={onMove}
                  />
                ))}
          </Box>
          <DragOverlay dropAnimation={null}>
            {dragged && <CardBody ticket={dragged} overlay />}
          </DragOverlay>
        </DndContext>
      </Box>
      {openId !== null && (
        <TicketPanel key={openId} id={openId} onClose={() => navigate({ pathname: '/board', search })} />
      )}
    </Box>
  );
}

interface ColumnProps {
  status: Status;
  total: number;
  tickets: TicketRow[];
  q: string;
  search: string;
  onMove: (id: number, status: Status) => void;
}

// Memoised so that starting a drag (which re-renders the board) only touches the dragged card.
const BoardColumnView = memo(function BoardColumnView({ status, total, tickets, q, search, onMove }: ColumnProps) {
  const { setNodeRef, isOver } = useDroppable({ id: status });
  const more = total - tickets.length;
  return (
    <Paper
      component="section"
      ref={setNodeRef}
      aria-labelledby={`column-${status}`}
      data-column={status}
      className="board-column"
      data-over={isOver || undefined}
      radius="md"
      withBorder
    >
      <Group justify="space-between" px="sm" py={10} className={`board-column-header status-${status}`}>
        <Group gap={8}>
          <span className={`status-dot status-dot-${status}`} aria-hidden />
          <Title order={2} size="h6" id={`column-${status}`}>
            {capitalize(status)}
          </Title>
        </Group>
        <Badge variant="default" size="md">
          {formatNumber(total)}
        </Badge>
      </Group>
      <Stack gap={8} p={8}>
        {tickets.map((t) => (
          <BoardCard key={t.id} ticket={t} search={search} onMove={onMove} />
        ))}
        {tickets.length === 0 && (
          <Text size="sm" c="dimmed" ta="center" py="lg">
            No {status} tickets{q ? ' match this search' : ''}. Drop a card here.
          </Text>
        )}
        {more > 0 && (
          <Anchor
            component={Link}
            to={`/tickets?${filtersToSearch({ status: [status], q })}`}
            size="sm"
            ta="center"
            py={4}
          >
            +{formatNumber(more)} more
          </Anchor>
        )}
      </Stack>
    </Paper>
  );
});

function BoardCard({ ticket, search, onMove }: { ticket: TicketRow; search: string; onMove: ColumnProps['onMove'] }) {
  const { setNodeRef, setActivatorNodeRef, listeners, isDragging } = useDraggable({
    id: ticket.id,
    data: { ticket },
  });
  return (
    <Box ref={setNodeRef} style={{ opacity: isDragging ? 0.35 : 1 }}>
      <DraggableCard
        ticket={ticket}
        search={search}
        onMove={onMove}
        handleRef={setActivatorNodeRef}
        listeners={listeners}
      />
    </Box>
  );
}

interface DraggableCardProps {
  ticket: TicketRow;
  search: string;
  onMove: ColumnProps['onMove'];
  handleRef: (node: HTMLElement | null) => void;
  listeners: ReturnType<typeof useDraggable>['listeners'];
}

// dnd-kit re-renders every draggable when a drag starts; the card content itself stays put.
const DraggableCard = memo(function DraggableCard({ ticket, search, onMove, handleRef, listeners }: DraggableCardProps) {
  return (
    <CardBody
      ticket={ticket}
      to={{ pathname: `/board/${ticket.id}`, search }}
      handle={
        <Group gap={2} ref={handleRef} {...listeners} className="drag-handle" wrap="nowrap">
          <IconGripVertical size={14} aria-hidden />
          <Text size="xs" c="dimmed" ff="monospace">
            #{ticket.id}
          </Text>
        </Group>
      }
      menu={
        <Menu position="bottom-end" withinPortal>
          <Menu.Target>
            <ActionIcon variant="subtle" color="gray" size="sm" aria-label={`Move ticket #${ticket.id}`}>
              <IconArrowsExchange size={14} />
            </ActionIcon>
          </Menu.Target>
          <Menu.Dropdown>
            <Menu.Label>Move to</Menu.Label>
            {STATUSES.filter((s) => s !== ticket.status).map((s) => (
              <Menu.Item key={s} leftSection={<span className={`status-dot status-dot-${s}`} />} onClick={() => onMove(ticket.id, s)}>
                {capitalize(s)}
              </Menu.Item>
            ))}
          </Menu.Dropdown>
        </Menu>
      }
    />
  );
});

interface CardBodyProps {
  ticket: TicketRow;
  to?: { pathname: string; search: string };
  handle?: React.ReactNode;
  menu?: React.ReactNode;
  overlay?: boolean;
}

function CardBody({ ticket, to, handle, menu, overlay }: CardBodyProps) {
  return (
    <Paper withBorder radius="md" p="sm" shadow={overlay ? 'lg' : 'xs'} className="board-card" data-overlay={overlay || undefined}>
      <Group justify="space-between" wrap="nowrap" mb={4}>
        {handle ?? (
          <Group gap={2} wrap="nowrap" className="drag-handle">
            <IconGripVertical size={14} aria-hidden />
            <Text size="xs" c="dimmed" ff="monospace">
              #{ticket.id}
            </Text>
          </Group>
        )}
        {menu}
      </Group>
      {to ? (
        <Anchor component={Link} to={to} size="sm" fw={500} c="var(--mantine-color-text)" lineClamp={2} className="subject-link">
          {ticket.subject}
        </Anchor>
      ) : (
        <Text size="sm" fw={500} lineClamp={2}>
          {ticket.subject}
        </Text>
      )}
      <Group justify="space-between" wrap="nowrap" mt={8} gap="xs">
        <Text size="xs" c="dimmed" truncate>
          {ticket.customer_name}
        </Text>
        <Group gap={6} wrap="nowrap">
          <PriorityBadge priority={ticket.priority} size="sm" />
          {ticket.assignee_name ? (
            <span title={ticket.assignee_name}>
              <UserAvatar name={ticket.assignee_name} size={22} />
            </span>
          ) : (
            <span title="Unassigned">
              <Avatar size={22} radius="xl" aria-hidden />
            </span>
          )}
        </Group>
      </Group>
    </Paper>
  );
}
