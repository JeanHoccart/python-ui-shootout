import { createBrowserRouter, redirect } from 'react-router';
import { setUnauthorizedHandler } from './api/client';
import { dashboardQuery, dashboardRange, meQuery, queryClient } from './api/queries';
import { AppLayout } from './components/AppLayout';
import { RouteError } from './components/RouteError';
import { LoginPage } from './pages/LoginPage';
import { TicketsPage } from './pages/TicketsPage';

async function requireUser() {
  try {
    await queryClient.ensureQueryData(meQuery);
    return null;
  } catch {
    throw redirect('/login');
  }
}

export const router = createBrowserRouter([
  { path: '/login', element: <LoginPage /> },
  {
    path: '/',
    loader: requireUser,
    element: <AppLayout />,
    errorElement: <RouteError />,
    children: [
      { index: true, loader: () => redirect('/tickets') },
      // The optional :ticketId keeps the same page mounted when the panel opens or closes.
      { path: 'tickets/:ticketId?', element: <TicketsPage /> },
      { path: 'board/:ticketId?', lazy: async () => ({ Component: (await import('./pages/BoardPage')).BoardPage }) },
      {
        path: 'dashboard',
        lazy: async () => ({ Component: (await import('./pages/DashboardPage')).DashboardPage }),
        // The page opens with its numbers (the shell shows a progress bar meanwhile); a range
        // change stays on the page and swaps the chart data in place.
        loader: async ({ request }) => {
          await queryClient.ensureQueryData(dashboardQuery(dashboardRange(new URL(request.url).searchParams)));
          return null;
        },
        shouldRevalidate: ({ currentUrl, nextUrl }) => currentUrl.pathname !== nextUrl.pathname,
      },
      { path: '*', loader: () => redirect('/tickets') },
    ],
  },
]);

setUnauthorizedHandler(() => {
  queryClient.clear();
  void router.navigate('/login');
});
