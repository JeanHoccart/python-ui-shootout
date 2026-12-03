import {
  ActionIcon,
  Anchor,
  Avatar,
  Badge,
  Box,
  Button,
  Divider,
  EmptyState,
  Group,
  Paper,
  ScrollArea,
  Select,
  SimpleGrid,
  Skeleton,
  Stack,
  Text,
  Textarea,
  TextInput,
  Title,
  Tooltip,
  type MantineColor,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';
import {
  IconCheck,
  IconHistory,
  IconLoader2,
  IconPaperclip,
  IconSend,
  IconTicketOff,
  IconTrash,
  IconX,
} from '@tabler/icons-react';
import { useMutation } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { api, ApiError } from '../api/client';
import { keys, queryClient, refreshTicketData, useMe, useMeta, useTicket } from '../api/queries';
import {
  PRIORITIES,
  STATUSES,
  type Priority,
  type Status,
  type TicketDetail,
  type TicketPatch,
  type TimelineItem,
} from '../api/types';
import { capitalize, formatBytes, PRIORITY_COLOR, STATUS_COLOR } from '../lib/format';
import { emailError, subjectError } from '../lib/validation';
import { RelativeTime, UserAvatar } from './TicketBits';

interface Props {
  id: number;
  onClose: () => void;
}

/** The ticket beside the list (or the board): inline edits saved as you go, conversation, reply. */
export function TicketPanel({ id, onClose }: Props) {
  const ticket = useTicket(id);

  // Escape closes the panel, unless it is meant for an open dropdown, menu or dialog.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented) return;
      const target = e.target as HTMLElement | null;
      if (target?.closest('[aria-expanded="true"], [role="menu"], [role="listbox"], [aria-modal="true"]')) return;
      if (document.querySelector('[aria-modal="true"]')) return;
      onClose();
    };
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, [onClose]);

  return (
    <Box component="aside" aria-labelledby={`ticket-${id}-title`} className="ticket-panel">
      {ticket.isPending ? (
        <PanelSkeleton onClose={onClose} />
      ) : ticket.isError ? (
        <Stack p="lg" gap="md">
          <Group justify="flex-end">
            <CloseButton onClose={onClose} />
          </Group>
          <EmptyState
            icon={<IconTicketOff size={28} />}
            withIndicatorBackground
            title={ticket.error instanceof ApiError && ticket.error.status === 404 ? 'Ticket not found' : 'Could not load the ticket'}
            description="It may have been deleted. Pick another ticket from the list."
          />
        </Stack>
      ) : (
        <PanelBody ticket={ticket.data} onClose={onClose} />
      )}
    </Box>
  );
}

function CloseButton({ onClose }: { onClose: () => void }) {
  return (
    <Tooltip label="Close (Esc)">
      <ActionIcon variant="subtle" color="gray" size="lg" onClick={onClose} aria-label="Close panel">
        <IconX size={18} />
      </ActionIcon>
    </Tooltip>
  );
}

type SaveState = 'idle' | 'saving' | 'saved';

function PanelBody({ ticket, onClose }: { ticket: TicketDetail; onClose: () => void }) {
  const me = useMe();
  const [saveState, setSaveState] = useState<SaveState>('idle');
  const savedTimer = useRef<number>(undefined);

  const update = useMutation({
    mutationFn: (patch: TicketPatch) => api.updateTicket(ticket.id, patch),
    onMutate: () => setSaveState('saving'),
    onSuccess: (detail) => {
      queryClient.setQueryData(keys.ticket(ticket.id), detail);
      void refreshTicketData();
      setSaveState('saved');
      window.clearTimeout(savedTimer.current);
      savedTimer.current = window.setTimeout(() => setSaveState('idle'), 3000);
    },
    onError: (e) => {
      setSaveState('idle');
      notifications.show({ color: 'red', title: 'Not saved', message: e.message });
    },
  });
  useEffect(() => () => window.clearTimeout(savedTimer.current), []);

  const remove = useMutation({
    mutationFn: () => api.deleteTicket(ticket.id),
    onSuccess: ({ undo_token }) => {
      onClose();
      queryClient.removeQueries({ queryKey: keys.ticket(ticket.id) });
      void refreshTicketData();
      showUndo(ticket.id, undo_token);
    },
    onError: (e) => notifications.show({ color: 'red', title: 'Could not delete', message: e.message }),
  });

  return (
    <Box className="panel-inner">
      <Group className="panel-header" justify="space-between" wrap="nowrap" align="flex-start" gap="sm">
        <Box miw={0}>
          <Title order={2} size="h4" id={`ticket-${ticket.id}-title`} className="panel-title">
            <Text span inherit c="dimmed" fw={500}>
              #{ticket.id}
            </Text>{' '}
            {ticket.subject}
          </Title>
          <Text size="xs" c="dimmed" mt={4}>
            {ticket.customer_name} · {ticket.customer_company} · opened <RelativeTime iso={ticket.created_at} span size="xs" />
            {' · '}updated <RelativeTime iso={ticket.updated_at} span size="xs" />
          </Text>
        </Box>
        <Group gap={4} wrap="nowrap">
          <SaveStatus state={saveState} />
          {me.role === 'admin' && (
            <Tooltip label="Delete ticket">
              <ActionIcon
                variant="subtle"
                color="red"
                size="lg"
                aria-label="Delete ticket"
                loading={remove.isPending}
                onClick={() => remove.mutate()}
              >
                <IconTrash size={18} />
              </ActionIcon>
            </Tooltip>
          )}
          <CloseButton onClose={onClose} />
        </Group>
      </Group>

      <ScrollArea className="panel-scroll" type="auto" offsetScrollbars>
        <Stack gap="lg" p="md" pt="sm">
          <Fields ticket={ticket} save={(patch) => update.mutate(patch)} />
          <Attachments ticket={ticket} />
          <Conversation items={ticket.timeline} />
        </Stack>
      </ScrollArea>
      <ReplyBox ticketId={ticket.id} />
    </Box>
  );
}

function showUndo(id: number, token: string) {
  const nid = `deleted-${id}`;
  const undo = async () => {
    notifications.hide(nid);
    try {
      await api.restoreTicket(token);
      await refreshTicketData();
      notifications.show({ color: 'green', message: `Ticket #${id} restored` });
    } catch (e) {
      notifications.show({ color: 'red', title: 'Undo failed', message: (e as Error).message });
    }
  };
  notifications.show({
    id: nid,
    autoClose: 10_000,
    message: (
      <Group justify="space-between" wrap="nowrap" gap="md">
        <Text size="sm">Ticket #{id} deleted</Text>
        <Button size="compact-sm" variant="light" onClick={undo}>
          Undo
        </Button>
      </Group>
    ),
  });
}

function SaveStatus({ state }: { state: SaveState }) {
  return (
    <Box role="status" aria-live="polite" className="save-status">
      {state === 'saving' && (
        <Group gap={4} c="dimmed" wrap="nowrap">
          <IconLoader2 size={14} className="spin" />
          <Text size="xs">Saving…</Text>
        </Group>
      )}
      {state === 'saved' && (
        <Group gap={4} c="teal" wrap="nowrap">
          <IconCheck size={14} />
          <Text size="xs" fw={600}>
            Saved
          </Text>
        </Group>
      )}
    </Box>
  );
}

/** A text field edited in place: follows the server until the user starts typing, saved on blur or Enter. */
function useInlineField(server: string, validate: (v: string) => string | null, onSave: (v: string) => void) {
  const [value, setValue] = useState(server);
  const [error, setError] = useState<string | null>(null);
  const editing = useRef(false);
  const lastSent = useRef(server);

  useEffect(() => {
    lastSent.current = server;
    if (!editing.current) setValue(server);
  }, [server]);

  const commit = () => {
    const message = validate(value);
    setError(message);
    if (message) return;
    const clean = value.trim();
    if (clean !== lastSent.current) {
      lastSent.current = clean;
      onSave(clean);
    }
  };

  return {
    value,
    error,
    inputProps: {
      value,
      error,
      onFocus: () => {
        editing.current = true;
      },
      onChange: (e: React.ChangeEvent<HTMLInputElement>) => {
        setValue(e.currentTarget.value);
        if (error) setError(validate(e.currentTarget.value));
      },
      onBlur: () => {
        editing.current = false;
        commit();
      },
      onKeyDown: (e: React.KeyboardEvent<HTMLInputElement>) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          commit();
        }
      },
    },
  };
}

function pillStyles(color: MantineColor) {
  return {
    input: {
      backgroundColor: `var(--mantine-color-${color}-light)`,
      color: `var(--mantine-color-${color}-light-color)`,
      borderColor: 'transparent',
      fontWeight: 600,
    },
  };
}

function Fields({ ticket, save }: { ticket: TicketDetail; save: (patch: TicketPatch) => void }) {
  const meta = useMeta().data;
  const subject = useInlineField(ticket.subject, subjectError, (v) => save({ subject: v }));
  const email = useInlineField(ticket.contact_email, emailError, (v) => save({ contact_email: v }));
  const assignees = [
    { value: 'none', label: 'Unassigned' },
    ...(meta?.users ?? []).map((u) => ({ value: String(u.id), label: u.display_name })),
  ];

  return (
    <Stack gap="sm">
      <TextInput
        label="Subject"
        {...subject.inputProps}
        rightSection={
          <Text size="xs" c={subject.value.trim().length > 120 ? 'red' : 'dimmed'}>
            {subject.value.trim().length}/120
          </Text>
        }
        rightSectionWidth={64}
      />
      <Box className="panel-pills">
        <Select
          label="Status"
          data={STATUSES.map((s) => ({ value: s, label: capitalize(s) }))}
          value={ticket.status}
          onChange={(v) => v && v !== ticket.status && save({ status: v as Status })}
          allowDeselect={false}
          radius="xl"
          size="sm"
          styles={pillStyles(STATUS_COLOR[ticket.status])}
        />
        <Select
          label="Priority"
          data={PRIORITIES.map((p) => ({ value: p, label: capitalize(p) }))}
          value={ticket.priority}
          onChange={(v) => v && v !== ticket.priority && save({ priority: v as Priority })}
          allowDeselect={false}
          radius="xl"
          size="sm"
          styles={pillStyles(PRIORITY_COLOR[ticket.priority])}
        />
        <Select
          label="Assignee"
          data={assignees}
          value={ticket.assignee_id === null ? 'none' : String(ticket.assignee_id)}
          onChange={(v) => {
            const next = v === 'none' || v === null ? null : Number(v);
            if (next !== ticket.assignee_id) save({ assignee_id: next });
          }}
          allowDeselect={false}
          radius="xl"
          size="sm"
          leftSection={ticket.assignee_name ? <UserAvatar name={ticket.assignee_name} size={20} /> : undefined}
          styles={pillStyles(ticket.assignee_id === null ? 'gray' : 'indigo')}
        />
      </Box>
      <TextInput label="Contact email" type="email" {...email.inputProps} />
    </Stack>
  );
}

function Attachments({ ticket }: { ticket: TicketDetail }) {
  if (ticket.attachments.length === 0) return null;
  return (
    <Box>
      <Text size="sm" fw={600} mb={6}>
        Attachments
      </Text>
      <Stack gap={4}>
        {ticket.attachments.map((a) => (
          <Group key={a.id} gap={8} wrap="nowrap">
            <IconPaperclip size={16} color="var(--mantine-color-dimmed)" />
            <Anchor href={api.attachmentUrl(a.id)} download={a.filename} size="sm" truncate>
              {a.filename}
            </Anchor>
            <Text size="xs" c="dimmed">
              {formatBytes(a.size)}
            </Text>
          </Group>
        ))}
      </Stack>
    </Box>
  );
}

function Conversation({ items }: { items: TimelineItem[] }) {
  return (
    <Box>
      <Divider label="Conversation" labelPosition="left" mb="sm" />
      <Stack gap="sm">
        {items.map((item) =>
          item.kind === 'event' ? <EventLine key={item.id} item={item} /> : <Message key={item.id} item={item} />,
        )}
      </Stack>
    </Box>
  );
}

function Message({ item }: { item: TimelineItem }) {
  const customer = item.author_role === 'customer';
  return (
    <Group align="flex-start" gap="sm" wrap="nowrap">
      {customer ? (
        <Avatar name={item.author} radius="xl" size={32} color="gray" variant="outline" aria-hidden />
      ) : (
        <UserAvatar name={item.author} size={32} />
      )}
      <Paper withBorder radius="md" p="sm" style={{ flex: 1, minWidth: 0 }} bg={customer ? undefined : 'var(--mantine-color-default-hover)'}>
        <Group gap={8} mb={4} wrap="nowrap">
          <Text size="sm" fw={600} truncate>
            {item.author}
          </Text>
          {customer && (
            <Badge size="xs" variant="outline" color="gray">
              Customer
            </Badge>
          )}
          <RelativeTime iso={item.at} size="xs" ml="auto" style={{ flexShrink: 0 }} />
        </Group>
        <Text size="sm" style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>
          {item.body}
        </Text>
      </Paper>
    </Group>
  );
}

function EventLine({ item }: { item: TimelineItem }) {
  return (
    <Group gap={8} wrap="nowrap" pl={8} className="event-line">
      <IconHistory size={14} color="var(--mantine-color-dimmed)" style={{ flexShrink: 0 }} />
      <Text size="xs" c="dimmed" style={{ flex: 1 }}>
        <Text span inherit fw={600}>
          {item.author}
        </Text>{' '}
        changed {item.field} from{' '}
        <Text span inherit fw={600}>
          {item.old_value}
        </Text>{' '}
        to{' '}
        <Text span inherit fw={600}>
          {item.new_value}
        </Text>
      </Text>
      <RelativeTime iso={item.at} size="xs" style={{ flexShrink: 0 }} />
    </Group>
  );
}

function ReplyBox({ ticketId }: { ticketId: number }) {
  const [body, setBody] = useState('');
  const length = body.trim().length;
  const reply = useMutation({
    mutationFn: (text: string) => api.reply(ticketId, text),
    onSuccess: (item) => {
      queryClient.setQueryData<TicketDetail>(keys.ticket(ticketId), (old) =>
        old && !old.timeline.some((i) => i.id === item.id) ? { ...old, timeline: [...old.timeline, item] } : old,
      );
      setBody('');
      void refreshTicketData();
    },
    onError: (e) => notifications.show({ color: 'red', title: 'Reply not sent', message: e.message }),
  });
  const send = () => {
    if (length > 0 && length <= 2000 && !reply.isPending) reply.mutate(body.trim());
  };

  return (
    <Box className="reply-box">
      <Textarea
        label="Reply"
        placeholder="Write a reply…"
        autosize
        minRows={2}
        maxRows={8}
        value={body}
        onChange={(e) => setBody(e.currentTarget.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
            e.preventDefault();
            send();
          }
        }}
        error={length > 2000 ? 'Replies are limited to 2000 characters' : undefined}
      />
      <Group justify="space-between" mt={6}>
        <Text size="xs" c={length > 2000 ? 'red' : 'dimmed'}>
          {length}/2000 · Ctrl+Enter to send
        </Text>
        <Button
          size="xs"
          leftSection={<IconSend size={14} />}
          onClick={send}
          loading={reply.isPending}
          disabled={length === 0 || length > 2000}
        >
          Send
        </Button>
      </Group>
    </Box>
  );
}

function PanelSkeleton({ onClose }: { onClose: () => void }) {
  return (
    <Stack p="md" gap="md">
      <Group justify="space-between">
        <Skeleton h={24} w="70%" />
        <CloseButton onClose={onClose} />
      </Group>
      <Skeleton h={36} />
      <SimpleGrid cols={3} spacing="xs">
        <Skeleton h={36} radius="xl" />
        <Skeleton h={36} radius="xl" />
        <Skeleton h={36} radius="xl" />
      </SimpleGrid>
      <Skeleton h={80} />
      <Skeleton h={80} />
    </Stack>
  );
}
