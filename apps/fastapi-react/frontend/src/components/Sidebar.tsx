import { AppShell, Badge, NavLink, Stack, Text } from '@mantine/core';
import {
  IconAlertTriangle,
  IconChartBar,
  IconInbox,
  IconLayoutKanban,
  IconUser,
  IconUserQuestion,
  type Icon,
} from '@tabler/icons-react';
import { Link, useLocation } from 'react-router';
import { useViewCounts } from '../api/queries';
import type { View } from '../api/types';
import { parseFilters } from '../hooks/useTicketFilters';
import { formatNumber } from '../lib/format';

const VIEWS: { view: View; label: string; icon: Icon; to: string }[] = [
  { view: 'all', label: 'All tickets', icon: IconInbox, to: '/tickets' },
  { view: 'mine', label: 'My tickets', icon: IconUser, to: '/tickets?view=mine' },
  { view: 'unassigned', label: 'Unassigned', icon: IconUserQuestion, to: '/tickets?view=unassigned' },
  { view: 'urgent', label: 'Urgent', icon: IconAlertTriangle, to: '/tickets?view=urgent' },
];

export function Sidebar() {
  const { pathname, search } = useLocation();
  const counts = useViewCounts().data;
  const onList = pathname.startsWith('/tickets');
  const currentView = parseFilters(new URLSearchParams(search)).view;

  return (
    <>
      <AppShell.Section grow p="sm">
        <Text size="xs" fw={700} c="dimmed" tt="uppercase" px="sm" pb={6} pt={4}>
          Views
        </Text>
        <Stack gap={2}>
          {VIEWS.map(({ view, label, icon: Icon, to }) => {
            const count = counts?.[view];
            const active = onList && currentView === view;
            return (
              <NavLink
                key={view}
                component={Link}
                to={to}
                label={label}
                active={active}
                aria-current={active ? 'page' : undefined}
                aria-label={count === undefined ? label : `${label} ${formatNumber(count)}`}
                leftSection={<Icon size={18} stroke={1.7} />}
                rightSection={
                  count !== undefined && (
                    <Badge size="sm" variant={active ? 'filled' : 'default'} color={view === 'urgent' ? 'red' : undefined}>
                      {formatNumber(count)}
                    </Badge>
                  )
                }
                className="nav-link"
              />
            );
          })}
        </Stack>
        <Text size="xs" fw={700} c="dimmed" tt="uppercase" px="sm" pb={6} pt="lg">
          Workspace
        </Text>
        <Stack gap={2}>
          <NavLink
            component={Link}
            to="/board"
            label="Board"
            active={pathname.startsWith('/board')}
            aria-current={pathname.startsWith('/board') ? 'page' : undefined}
            leftSection={<IconLayoutKanban size={18} stroke={1.7} />}
            className="nav-link"
          />
          <NavLink
            component={Link}
            to="/dashboard"
            label="Dashboard"
            active={pathname.startsWith('/dashboard')}
            aria-current={pathname.startsWith('/dashboard') ? 'page' : undefined}
            leftSection={<IconChartBar size={18} stroke={1.7} />}
            className="nav-link"
          />
        </Stack>
      </AppShell.Section>
    </>
  );
}
