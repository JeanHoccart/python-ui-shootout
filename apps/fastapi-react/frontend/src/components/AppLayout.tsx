import { AppShell, Progress } from '@mantine/core';
import { useDisclosure } from '@mantine/hooks';
import { useEffect } from 'react';
import { Outlet, useLocation, useNavigation } from 'react-router';
import { useLiveUpdates } from '../hooks/useLiveUpdates';
import { NewTicketModal } from './NewTicketModal';
import { Sidebar } from './Sidebar';
import { TopBar } from './TopBar';

export function AppLayout() {
  const [navOpened, nav] = useDisclosure(false);
  const [newOpened, newTicket] = useDisclosure(false);
  const location = useLocation();
  const navigating = useNavigation().state === 'loading';
  useLiveUpdates();

  // On narrow screens the sidebar is an overlay: close it once a view is picked.
  useEffect(() => nav.close(), [location.pathname, location.search]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <AppShell
      header={{ height: 56 }}
      navbar={{ width: 232, breakpoint: 'sm', collapsed: { mobile: !navOpened } }}
      padding={0}
    >
      <AppShell.Header>
        <TopBar navOpened={navOpened} onToggleNav={nav.toggle} onNewTicket={newTicket.open} />
      </AppShell.Header>
      <AppShell.Navbar aria-label="Views">
        <Sidebar />
      </AppShell.Navbar>
      <AppShell.Main className="app-main">
        {navigating && (
          <Progress value={100} animated size={3} radius={0} className="route-progress" aria-label="Loading page" />
        )}
        <Outlet />
      </AppShell.Main>
      <NewTicketModal opened={newOpened} onClose={newTicket.close} />
    </AppShell>
  );
}
