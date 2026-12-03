import {
  ActionIcon,
  Button,
  Group,
  Input,
  Modal,
  Select,
  SimpleGrid,
  Stack,
  Text,
  Textarea,
  TextInput,
} from '@mantine/core';
import { Dropzone } from '@mantine/dropzone';
import { useForm } from '@mantine/form';
import { notifications } from '@mantine/notifications';
import { IconFile, IconUpload, IconX } from '@tabler/icons-react';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { api, ApiError } from '../api/client';
import { refreshTicketData, useMeta } from '../api/queries';
import { PRIORITIES } from '../api/types';
import { capitalize, formatBytes } from '../lib/format';
import { emailError, FILE_TOO_LARGE, MAX_FILE_BYTES, subjectError } from '../lib/validation';

interface Values {
  subject: string;
  description: string;
  customer: string | null;
  contact_email: string;
  priority: string;
}

const INITIAL: Values = { subject: '', description: '', customer: null, contact_email: '', priority: 'normal' };

export function NewTicketModal({ opened, onClose }: { opened: boolean; onClose: () => void }) {
  const meta = useMeta().data;
  const navigate = useNavigate();
  const location = useLocation();
  const [files, setFiles] = useState<File[]>([]);
  const form = useForm<Values>({
    mode: 'controlled',
    initialValues: INITIAL,
    validate: {
      subject: subjectError,
      contact_email: emailError,
      customer: (v) => (v ? null : 'Choose a customer'),
    },
  });
  const tooLarge = files.some((f) => f.size > MAX_FILE_BYTES);

  const close = () => {
    form.reset();
    setFiles([]);
    onClose();
  };

  const create = useMutation({
    mutationFn: (values: Values) => {
      const body = new FormData();
      body.set('subject', values.subject.trim());
      body.set('description', values.description);
      body.set('customer_id', values.customer ?? '');
      body.set('contact_email', values.contact_email.trim());
      body.set('priority', values.priority);
      files.forEach((f) => body.append('files', f));
      return api.createTicket(body);
    },
    onSuccess: ({ id }) => {
      close();
      void refreshTicketData();
      const onBoard = location.pathname.startsWith('/board');
      navigate({
        pathname: `${onBoard ? '/board' : '/tickets'}/${id}`,
        search: onBoard || location.pathname.startsWith('/tickets') ? location.search : '',
      });
      notifications.show({ color: 'green', message: 'Ticket created' });
    },
    onError: (e) => {
      if (e instanceof ApiError && e.status === 422 && typeof e.detail === 'object' && e.detail) {
        const detail = e.detail as Record<string, string>;
        form.setErrors({ subject: detail.subject, contact_email: detail.contact_email, customer: detail.customer_id });
      } else {
        notifications.show({ color: 'red', title: 'Ticket not created', message: e.message });
      }
    },
  });

  const customers = meta?.customers ?? [];
  const subjectLength = form.values.subject.trim().length;

  return (
    <Modal
      opened={opened}
      onClose={close}
      title="New ticket"
      size="lg"
      radius="md"
      closeButtonProps={{ 'aria-label': 'Close dialog' }}
    >
      <form
        onSubmit={form.onSubmit((values) => {
          if (!tooLarge) create.mutate(values);
        })}
        noValidate
      >
        <Stack gap="sm">
          <TextInput
            label="Subject"
            placeholder="Short summary of the problem"
            data-autofocus
            rightSection={
              <Text size="xs" c={subjectLength > 120 ? 'red' : 'dimmed'}>
                {subjectLength}/120
              </Text>
            }
            rightSectionWidth={64}
            {...form.getInputProps('subject')}
          />
          <Textarea
            label="Description"
            placeholder="What happened, who is affected, what was tried"
            autosize
            minRows={3}
            maxRows={8}
            {...form.getInputProps('description')}
          />
          <SimpleGrid cols={{ base: 1, xs: 2 }} spacing="sm">
            <Select
              label="Customer"
              placeholder="Type to search"
              searchable
              nothingFoundMessage="No customer matches"
              data={customers.map((c) => ({ value: String(c.id), label: c.name }))}
              {...form.getInputProps('customer')}
              onChange={(value) => {
                form.setFieldValue('customer', value);
                const customer = customers.find((c) => String(c.id) === value);
                if (customer) form.setFieldValue('contact_email', customer.email);
              }}
            />
            <TextInput
              label="Contact email"
              type="email"
              placeholder="name@company.com"
              {...form.getInputProps('contact_email')}
            />
          </SimpleGrid>
          <Select
            label="Priority"
            data={PRIORITIES.map((p) => ({ value: p, label: capitalize(p) }))}
            allowDeselect={false}
            w={{ base: '100%', xs: 'calc(50% - var(--mantine-spacing-sm) / 2)' }}
            {...form.getInputProps('priority')}
          />
          <Input.Wrapper label="Attachments" error={tooLarge ? FILE_TOO_LARGE : undefined}>
            <Dropzone
              onDrop={(dropped) => setFiles((prev) => [...prev, ...dropped])}
              multiple
              radius="md"
              p="md"
              mt={4}
            >
              <Group justify="center" gap="sm" mih={56} style={{ pointerEvents: 'none' }}>
                <Dropzone.Accept>
                  <IconUpload size={28} color="var(--mantine-color-blue-6)" />
                </Dropzone.Accept>
                <Dropzone.Idle>
                  <IconUpload size={28} color="var(--mantine-color-dimmed)" />
                </Dropzone.Idle>
                <div>
                  <Text size="sm" fw={500}>
                    Drop files here or click to browse
                  </Text>
                  <Text size="xs" c="dimmed">
                    Several files allowed, up to 5 MB each
                  </Text>
                </div>
              </Group>
            </Dropzone>
          </Input.Wrapper>
          {files.length > 0 && (
            <Stack gap={4}>
              {files.map((f, i) => (
                <Group key={`${f.name}-${i}`} gap={8} wrap="nowrap">
                  <IconFile size={16} color="var(--mantine-color-dimmed)" />
                  <Text size="sm" truncate style={{ flex: 1 }} c={f.size > MAX_FILE_BYTES ? 'red' : undefined}>
                    {f.name}
                  </Text>
                  <Text size="xs" c={f.size > MAX_FILE_BYTES ? 'red' : 'dimmed'}>
                    {formatBytes(f.size)}
                  </Text>
                  <ActionIcon
                    variant="subtle"
                    color="gray"
                    size="sm"
                    aria-label={`Remove ${f.name}`}
                    onClick={() => setFiles((prev) => prev.filter((_, j) => j !== i))}
                  >
                    <IconX size={14} />
                  </ActionIcon>
                </Group>
              ))}
            </Stack>
          )}
          <Group justify="flex-end" mt="sm">
            <Button variant="default" onClick={close}>
              Cancel
            </Button>
            <Button type="submit" loading={create.isPending}>
              Create ticket
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}
