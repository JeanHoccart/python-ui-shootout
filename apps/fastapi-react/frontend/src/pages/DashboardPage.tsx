import '@mantine/charts/styles.css';

import { AreaChart, BarChart } from '@mantine/charts';
import { Badge, Box, Group, Paper, SimpleGrid, Skeleton, Table, Text, ThemeIcon, Title, Toggle } from '@mantine/core';
import {
  IconAlertTriangle,
  IconCircleCheck,
  IconInbox,
  IconPlus,
  IconTrendingDown,
  IconTrendingUp,
  type Icon,
} from '@tabler/icons-react';
import { useSearchParams } from 'react-router';
import { DASHBOARD_RANGES, dashboardRange, useDashboard } from '../api/queries';
import { STATUSES, type Tile } from '../api/types';
import { UserAvatar } from '../components/TicketBits';
import { capitalize, formatNumber, STATUS_COLOR } from '../lib/format';

const dayLabel = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });

export function DashboardPage() {
  const [params, setParams] = useSearchParams();
  const days = dashboardRange(params);
  const { data, isPending } = useDashboard(days);

  return (
    <Box className="page-scroller" p="md">
      <Title order={1} size="h3" mb="md">
        Dashboard
      </Title>

      <SimpleGrid cols={{ base: 1, xs: 2, lg: 4 }} spacing="md" mb="md">
        <StatTile title="Open tickets" icon={IconInbox} color="blue" tile={data?.open_tickets} caption="Open or pending" />
        <StatTile title="Urgent open" icon={IconAlertTriangle} color="red" tile={data?.urgent_open} caption="Need attention first" />
        <StatTile title="Created today" icon={IconPlus} color="violet" tile={data?.created_today} caption="vs same time yesterday" />
        <StatTile
          title="Resolved this week"
          icon={IconCircleCheck}
          color="green"
          tile={data?.resolved_week}
          caption="vs previous week"
        />
      </SimpleGrid>

      <SimpleGrid cols={{ base: 1, md: 2 }} spacing="md" mb="md">
        <Paper withBorder radius="md" p="md">
          <Text fw={600} mb="md">
            Tickets by status
          </Text>
          {data ? (
            <BarChart
              h={260}
              data={STATUSES.map((s) => ({ status: capitalize(s), Tickets: data.by_status[s], color: `${STATUS_COLOR[s]}.6` }))}
              dataKey="status"
              series={[{ name: 'Tickets', color: 'blue.6' }]}
              valueFormatter={formatNumber}
              gridAxis="y"
              maxBarWidth={56}
              tooltipAnimationDuration={150}
            />
          ) : (
            <Skeleton h={260} />
          )}
        </Paper>

        <Paper withBorder radius="md" p="md">
          <Group justify="space-between" mb="md" wrap="wrap" gap="xs">
            <Text fw={600}>Tickets created per day (last {days} days)</Text>
            <Group gap={4} role="group" aria-label="Range">
              {DASHBOARD_RANGES.map((r) => (
                <Toggle
                  key={r}
                  size="sm"
                  autoWidth
                  variant="light"
                  active={r === days}
                  onActiveChange={() => setParams(r === 30 ? {} : { range: String(r) }, { replace: true })}
                >
                  {r} days
                </Toggle>
              ))}
            </Group>
          </Group>
          {data ? (
            <AreaChart
              h={260}
              data={data.per_day.map((d) => ({ date: dayLabel.format(Date.parse(d.date)), Created: d.count }))}
              dataKey="date"
              series={[{ name: 'Created', color: 'blue.6' }]}
              curveType="monotone"
              withDots={days <= 7}
              gridAxis="y"
              tickLine="none"
              tooltipAnimationDuration={150}
              opacity={isPending ? 0.5 : 1}
            />
          ) : (
            <Skeleton h={260} />
          )}
        </Paper>
      </SimpleGrid>

      <Paper withBorder radius="md" p="md">
        <Text fw={600} mb="xs">
          Top customers
        </Text>
        <Text size="sm" c="dimmed" mb="sm">
          Most open or pending tickets
        </Text>
        {data ? (
          <Table.ScrollContainer minWidth={420}>
            <Table verticalSpacing="sm">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Customer</Table.Th>
                  <Table.Th>Company</Table.Th>
                  <Table.Th ta="right">Open tickets</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.top_customers.map((c) => (
                  <Table.Tr key={c.id}>
                    <Table.Td>
                      <Group gap="sm" wrap="nowrap">
                        <UserAvatar name={c.name} size={28} />
                        <Text size="sm" fw={500}>
                          {c.name}
                        </Text>
                      </Group>
                    </Table.Td>
                    <Table.Td>
                      <Text size="sm" c="dimmed">
                        {c.company}
                      </Text>
                    </Table.Td>
                    <Table.Td ta="right" fw={600}>
                      {formatNumber(c.count)}
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        ) : (
          <Skeleton h={220} />
        )}
      </Paper>
    </Box>
  );
}

interface StatTileProps {
  title: string;
  icon: Icon;
  color: string;
  tile: Tile | undefined;
  caption: string;
}

function StatTile({ title, icon: Icon, color, tile, caption }: StatTileProps) {
  return (
    <Paper withBorder radius="md" p="md">
      <Group justify="space-between" align="flex-start" wrap="nowrap">
        <Text size="sm" c="dimmed" fw={500}>
          {title}
        </Text>
        <ThemeIcon variant="light" color={color} radius="md" size={34}>
          <Icon size={20} />
        </ThemeIcon>
      </Group>
      {tile ? (
        <Text fz={30} fw={700} lh={1.1} mt={4}>
          {formatNumber(tile.value)}
        </Text>
      ) : (
        <Skeleton h={33} w={90} mt={4} />
      )}
      <Group gap={6} mt={8}>
        {tile?.trend != null && <TrendBadge trend={tile.trend} />}
        <Text size="xs" c="dimmed">
          {caption}
        </Text>
      </Group>
    </Paper>
  );
}

function TrendBadge({ trend }: { trend: number }) {
  const up = trend >= 0;
  const text = `${up ? '+' : '−'}${Math.abs(trend).toLocaleString('en-US', { maximumFractionDigits: 1 })}%`;
  return (
    <Badge
      size="sm"
      variant="light"
      color={up ? 'teal' : 'red'}
      leftSection={up ? <IconTrendingUp size={12} /> : <IconTrendingDown size={12} />}
    >
      {text}
    </Badge>
  );
}
