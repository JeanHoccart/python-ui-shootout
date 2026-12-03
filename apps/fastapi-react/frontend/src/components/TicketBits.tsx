import { Avatar, Badge, Group, Text, type BadgeProps, type TextProps } from '@mantine/core';
import { IconArrowDown, IconArrowUp, IconEqual, IconFlame } from '@tabler/icons-react';
import type { Priority, Status } from '../api/types';
import { useNow } from '../hooks/useLiveUpdates';
import { capitalize, exactTime, PRIORITY_COLOR, relativeTime, STATUS_COLOR } from '../lib/format';

export function StatusBadge({ status, ...props }: { status: Status } & BadgeProps) {
  return (
    <Badge color={STATUS_COLOR[status]} variant="light" {...props}>
      {capitalize(status)}
    </Badge>
  );
}

const PRIORITY_ICON = { urgent: IconFlame, high: IconArrowUp, normal: IconEqual, low: IconArrowDown };

export function PriorityBadge({ priority, ...props }: { priority: Priority } & BadgeProps) {
  const Icon = PRIORITY_ICON[priority];
  return (
    <Badge
      color={PRIORITY_COLOR[priority]}
      variant={priority === 'urgent' || priority === 'high' ? 'light' : 'default'}
      leftSection={<Icon size={12} stroke={2.2} aria-hidden />}
      {...props}
    >
      {capitalize(priority)}
    </Badge>
  );
}

export function UserAvatar({ name, size = 24 }: { name: string; size?: number }) {
  return <Avatar name={name} color="initials" size={size} radius="xl" aria-hidden />;
}

export function AssigneeLabel({ name }: { name: string | null }) {
  if (!name) {
    return (
      <Text size="sm" c="dimmed" fs="italic">
        Unassigned
      </Text>
    );
  }
  return (
    <Group gap={8} wrap="nowrap">
      <UserAvatar name={name} />
      <Text size="sm" truncate>
        {name}
      </Text>
    </Group>
  );
}

type RelativeTimeProps = { iso: string; span?: boolean; style?: React.CSSProperties } & TextProps;

export function RelativeTime({ iso, ...props }: RelativeTimeProps) {
  const now = useNow();
  return (
    <Text component="time" dateTime={iso} title={exactTime(iso)} size="sm" c="dimmed" {...props}>
      {relativeTime(iso, now)}
    </Text>
  );
}
