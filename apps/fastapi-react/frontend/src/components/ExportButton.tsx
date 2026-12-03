import { Button, Group, Progress, Text } from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { IconDownload } from '@tabler/icons-react';
import { useState } from 'react';
import { api } from '../api/client';
import type { TicketFilters } from '../api/types';
import { ticketCount } from '../lib/format';

/**
 * Streams /api/export.csv, showing progress from the rows received so far
 * (the server announces the row count in X-Total-Count), then saves the file.
 */
export function ExportButton({ filters }: { filters: TicketFilters }) {
  const [progress, setProgress] = useState<number | null>(null);

  const run = async () => {
    setProgress(0);
    try {
      const res = await fetch(api.exportUrl(filters), { credentials: 'same-origin' });
      if (!res.ok || !res.body) throw new Error(`Export failed (${res.status})`);
      const total = Number(res.headers.get('X-Total-Count') ?? 0);
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      const parts: string[] = [];
      let lines = 0;
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        const text = decoder.decode(value, { stream: true });
        parts.push(text);
        lines += text.split('\n').length - 1;
        setProgress(total ? Math.min(99, Math.round(((lines - 1) / total) * 100)) : 50);
      }
      parts.push(decoder.decode());
      setProgress(100);
      const url = URL.createObjectURL(new Blob(parts, { type: 'text/csv;charset=utf-8' }));
      const link = Object.assign(document.createElement('a'), { href: url, download: 'tickets.csv' });
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
      notifications.show({ color: 'green', message: `Exported ${ticketCount(total)}` });
    } catch (e) {
      notifications.show({ color: 'red', title: 'Export failed', message: (e as Error).message });
    } finally {
      setProgress(null);
    }
  };

  if (progress !== null) {
    return (
      <Group gap="xs" wrap="nowrap" w={170} style={{ flexShrink: 0 }}>
        <Progress value={progress} size="md" radius="xl" style={{ flex: 1 }} aria-label="Export progress" animated />
        <Text size="xs" c="dimmed" w={92} ta="right">
          Exporting… {progress}%
        </Text>
      </Group>
    );
  }
  return (
    <Button variant="default" leftSection={<IconDownload size={16} />} onClick={run} style={{ flexShrink: 0 }}>
      Export CSV
    </Button>
  );
}
