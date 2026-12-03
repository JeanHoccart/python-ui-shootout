import { Button, Center, EmptyState } from '@mantine/core';
import { IconAlertTriangle } from '@tabler/icons-react';
import { useRouteError } from 'react-router';

export function RouteError() {
  const error = useRouteError() as Error | undefined;
  return (
    <Center mih="100dvh">
      <EmptyState
        icon={<IconAlertTriangle size={28} />}
        variant="light"
        color="red"
        title="Something went wrong"
        description={error?.message ?? 'An unexpected error occurred.'}
      >
        <EmptyState.Actions>
          <Button onClick={() => window.location.reload()}>Reload</Button>
        </EmptyState.Actions>
      </EmptyState>
    </Center>
  );
}
