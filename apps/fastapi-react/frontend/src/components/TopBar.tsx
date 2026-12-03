import {
  ActionIcon,
  Avatar,
  Burger,
  Button,
  Group,
  Kbd,
  Menu,
  Text,
  TextInput,
  ThemeIcon,
  Tooltip,
  UnstyledButton,
  useComputedColorScheme,
  useMantineColorScheme,
} from '@mantine/core';
import { useDebouncedCallback, useHotkeys, useMediaQuery, useOs } from '@mantine/hooks';
import { IconHeadset, IconLogout, IconMoon, IconPlus, IconSearch, IconSun } from '@tabler/icons-react';
import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { api } from '../api/client';
import { queryClient, useMe } from '../api/queries';

interface TopBarProps {
  navOpened: boolean;
  onToggleNav: () => void;
  onNewTicket: () => void;
}

export function TopBar({ navOpened, onToggleNav, onNewTicket }: TopBarProps) {
  return (
    <Group h="100%" px="md" gap="sm" wrap="nowrap">
      <Burger opened={navOpened} onClick={onToggleNav} hiddenFrom="sm" size="sm" aria-label="Menu" />
      <Group gap={8} w={{ sm: 200 }} wrap="nowrap" visibleFrom="sm">
        <ThemeIcon size={30} radius="md" variant="filled">
          <IconHeadset size={18} />
        </ThemeIcon>
        <Text fw={700} size="lg">
          Helpdesk
        </Text>
      </Group>
      <SearchBox />
      <Group gap="xs" ml="auto" wrap="nowrap">
        <Button leftSection={<IconPlus size={16} />} onClick={onNewTicket} visibleFrom="xs">
          New ticket
        </Button>
        <ActionIcon size="lg" onClick={onNewTicket} hiddenFrom="xs" aria-label="New ticket">
          <IconPlus size={18} />
        </ActionIcon>
        <ThemeToggle />
        <UserMenu />
      </Group>
    </Group>
  );
}

/** Search as you type: the debounced value goes into the URL of the list (or the board). */
function SearchBox() {
  const location = useLocation();
  const navigate = useNavigate();
  const params = new URLSearchParams(location.search);
  const urlQ = params.get('q') ?? '';
  const [value, setValue] = useState(urlQ);
  const pushed = useRef(urlQ);
  const input = useRef<HTMLInputElement>(null);
  const os = useOs();
  const wide = useMediaQuery('(min-width: 48em)');

  // Follow the URL when it changes from elsewhere (Back, Clear filters, a view link).
  useEffect(() => {
    if (urlQ !== pushed.current) {
      pushed.current = urlQ;
      setValue(urlQ);
    }
  }, [urlQ]);

  const apply = useDebouncedCallback((q: string) => {
    const next = new URLSearchParams(window.location.search);
    if (q.trim()) next.set('q', q);
    else next.delete('q');
    pushed.current = next.get('q') ?? '';
    const path = window.location.pathname;
    const pathname = path.startsWith('/tickets') || path.startsWith('/board') ? path : '/tickets';
    navigate({ pathname, search: next.toString() });
  }, 250);

  useHotkeys([['mod+K', () => input.current?.select()]], []);

  return (
    <TextInput
      ref={input}
      value={value}
      onChange={(e) => {
        setValue(e.currentTarget.value);
        apply(e.currentTarget.value);
      }}
      aria-label="Search"
      placeholder={wide ? 'Search subject or customer' : 'Search'}
      leftSection={<IconSearch size={16} />}
      rightSection={
        <Kbd size="xs" visibleFrom="sm">
          {os === 'macos' ? '⌘K' : 'Ctrl K'}
        </Kbd>
      }
      rightSectionWidth={64}
      type="search"
      style={{ flex: 1, maxWidth: 520, minWidth: 0 }}
    />
  );
}

function ThemeToggle() {
  const { setColorScheme } = useMantineColorScheme();
  const computed = useComputedColorScheme('light');
  const next = computed === 'dark' ? 'light' : 'dark';
  return (
    <Tooltip label={`Switch to ${next} theme`}>
      <ActionIcon
        variant="default"
        size="lg"
        aria-label={`Color theme: switch to ${next}`}
        onClick={() => setColorScheme(next)}
      >
        {computed === 'dark' ? <IconSun size={18} /> : <IconMoon size={18} />}
      </ActionIcon>
    </Tooltip>
  );
}

function UserMenu() {
  const me = useMe();
  const navigate = useNavigate();
  const signOut = async () => {
    await api.logout();
    queryClient.clear();
    await navigate('/login');
  };
  return (
    <Menu position="bottom-end" width={220} shadow="md">
      <Menu.Target>
        <UnstyledButton aria-label={me.display_name} className="user-button">
          <Group gap={8} wrap="nowrap">
            <Avatar name={me.display_name} color="initials" radius="xl" size={32} />
            <Text size="sm" fw={500} visibleFrom="md">
              {me.display_name}
            </Text>
          </Group>
        </UnstyledButton>
      </Menu.Target>
      <Menu.Dropdown>
        <Menu.Label>
          Signed in as {me.username} · {me.role}
        </Menu.Label>
        <Menu.Item leftSection={<IconLogout size={16} />} onClick={signOut}>
          Sign out
        </Menu.Item>
      </Menu.Dropdown>
    </Menu>
  );
}
