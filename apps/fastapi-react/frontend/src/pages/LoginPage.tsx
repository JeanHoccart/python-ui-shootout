import { Alert, Button, Center, Paper, PasswordInput, Stack, Text, TextInput, ThemeIcon, Title } from '@mantine/core';
import { useForm } from '@mantine/form';
import { IconAlertCircle, IconHeadset } from '@tabler/icons-react';
import { useMutation } from '@tanstack/react-query';
import { useNavigate } from 'react-router';
import { api } from '../api/client';
import { keys, queryClient } from '../api/queries';

export function LoginPage() {
  const navigate = useNavigate();
  const form = useForm({ initialValues: { username: '', password: '' } });
  const login = useMutation({
    mutationFn: ({ username, password }: { username: string; password: string }) => api.login(username, password),
    onSuccess: (user) => {
      queryClient.clear();
      queryClient.setQueryData(keys.me, user);
      void navigate('/tickets', { replace: true });
    },
  });

  return (
    <Center mih="100dvh" p="md" className="login-page">
      <Paper withBorder shadow="sm" radius="lg" p="xl" w="100%" maw={380}>
        <form onSubmit={form.onSubmit((values) => login.mutate(values))}>
          <Stack gap="md">
            <Stack gap={6} align="center" mb="xs">
              <ThemeIcon size={44} radius="md">
                <IconHeadset size={26} />
              </ThemeIcon>
              <Title order={1} size="h3">
                Helpdesk
              </Title>
              <Text size="sm" c="dimmed">
                Sign in to your support workspace
              </Text>
            </Stack>
            {login.isError && (
              <Alert color="red" variant="light" icon={<IconAlertCircle size={18} />} role="alert">
                {login.error.message === 'Invalid username or password'
                  ? 'Invalid username or password'
                  : `Could not sign in: ${login.error.message}`}
              </Alert>
            )}
            <TextInput label="Username" autoComplete="username" required data-autofocus {...form.getInputProps('username')} />
            <PasswordInput
              label="Password"
              autoComplete="current-password"
              required
              visibilityToggleButtonProps={{ 'aria-label': 'Show or hide characters' }}
              {...form.getInputProps('password')}
            />
            <Button type="submit" fullWidth loading={login.isPending} mt="xs">
              Sign in
            </Button>
          </Stack>
        </form>
      </Paper>
    </Center>
  );
}
