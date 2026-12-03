import { useEffect, useSyncExternalStore } from 'react';
import { refreshTicketData } from '../api/queries';

/**
 * Subscribes to the server's SSE stream. Every `change` event (debounced) refetches the ticket
 * queries on screen; TanStack Query keeps the rest of the UI state (scroll, drafts) untouched.
 */
export function useLiveUpdates() {
  useEffect(() => {
    const source = new EventSource('/api/events');
    let timer: number | undefined;
    let connectedOnce = false;
    const refresh = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => void refreshTicketData(), 80);
    };
    source.addEventListener('change', refresh);
    source.addEventListener('ready', () => {
      if (connectedOnce) refresh(); // we may have missed changes while reconnecting
      connectedOnce = true;
    });
    return () => {
      window.clearTimeout(timer);
      source.close();
    };
  }, []);
}

// One shared clock so relative times ("5 min ago") stay current without a timer per row.
let now = Date.now();
const listeners = new Set<() => void>();
setInterval(() => {
  now = Date.now();
  listeners.forEach((l) => l());
}, 30_000);

export const useNow = () =>
  useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => now,
  );
