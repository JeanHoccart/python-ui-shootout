import type { MantineColor } from '@mantine/core';
import type { Priority, Status } from '../api/types';

const numberFormat = new Intl.NumberFormat('en-US');
export const formatNumber = (n: number) => numberFormat.format(n);

export const capitalize = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export const ticketCount = (n: number) => `${formatNumber(n)} ${n === 1 ? 'ticket' : 'tickets'}`;

/** Colour carries meaning, the same everywhere (SPEC section 12). */
export const STATUS_COLOR: Record<Status, MantineColor> = {
  open: 'blue',
  pending: 'yellow',
  resolved: 'green',
  closed: 'gray',
};

export const PRIORITY_COLOR: Record<Priority, MantineColor> = {
  urgent: 'red',
  high: 'orange',
  normal: 'gray',
  low: 'gray',
};

const DAY = 86_400_000;
const shortDate = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
const longDate = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' });

/** SPEC section 2: just now · 5 min ago · 3 h ago · yesterday · Oct 3 · Oct 3, 2025 (all in UTC). */
export function relativeTime(iso: string, now: number = Date.now()): string {
  const at = Date.parse(iso);
  const diff = Math.max(0, now - at);
  if (diff < 60_000) return 'just now';
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)} min ago`;
  if (diff < DAY) return `${Math.floor(diff / 3_600_000)} h ago`;
  const today = Math.floor(now / DAY);
  if (Math.floor(at / DAY) === today - 1) return 'yesterday';
  return new Date(at).getUTCFullYear() === new Date(now).getUTCFullYear()
    ? shortDate.format(at)
    : longDate.format(at);
}

/** The exact timestamp shown on hover. */
export const exactTime = (iso: string) => iso.replace('T', ' ').replace('Z', ' UTC');

export function formatBytes(n: number) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}
