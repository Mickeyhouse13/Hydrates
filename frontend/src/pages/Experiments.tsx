/** Experiments page — create, manage, browse experiments. */
import { useEffect, useState, useCallback } from 'react';
import {
  Stack, Title, Card, Button, TextInput, Textarea,
  Table, Badge, Group, Text, ActionIcon, Modal,
} from '@mantine/core';
import { IconTrash, IconDownload, IconPlayerPlay, IconPlayerStop, IconCamera, IconWaveSine } from '@tabler/icons-react';
import { useSearchParams } from 'react-router-dom';
import { get, post, del } from '../utils/api';
import type { Experiment } from '../types';

export function Experiments() {
  const [params] = useSearchParams();
  const highlight = params.get('highlight');
  const [experiments, setExperiments] = useState<Experiment[]>([]);
  const [name, setName] = useState('');
  const [operator, setOperator] = useState('');
  const [notes, setNotes] = useState('');
  const [creating, setCreating] = useState(false);
  const [showCreate, setShowCreate] = useState(false);
  const [captureMessage, setCaptureMessage] = useState('');
  const [captureError, setCaptureError] = useState(false);

  const fetchExperiments = useCallback(async () => {
    try {
      const result = await get<{ experiments: Experiment[] }>('/api/experiments');
      setExperiments(result.experiments);
    } catch { /* ignore */ }
  }, []);

  useEffect(() => {
    fetchExperiments();
  }, [fetchExperiments]);

  const create = async () => {
    setCreating(true);
    try {
      await post('/api/experiments', { title: name, operator: operator || undefined, notes: notes || undefined });
      setName('');
      setOperator('');
      setNotes('');
      setShowCreate(false);
      fetchExperiments();
    } catch { /* ignore */ }
    setCreating(false);
  };

  const start = async (id: string) => {
    await post(`/api/experiments/${id}/start`, {});
    fetchExperiments();
  };

  const stop = async (id: string) => {
    await post(`/api/experiments/${id}/stop`, {});
    fetchExperiments();
  };

  const remove = async (id: string) => {
    if (!confirm('Delete this experiment and its data?')) return;
    await del(`/api/experiments/${id}`);
    fetchExperiments();
  };

  const capture = async (eid: string, type: 'raman' | 'image') => {
    setCaptureMessage('');
    try {
      const result = await post<{ evidence: { file: string } }>(
        `/api/experiments/${eid}/capture/${type}`,
      );
      setCaptureError(false);
      setCaptureMessage(`Saved ${type} snapshot: ${result.evidence.file} (operator-requested, not hardware-synchronized)`);
    } catch {
      setCaptureError(true);
      setCaptureMessage(`Could not save ${type} snapshot. Verify the source connection and recording status.`);
    }
  };

  return (
    <Stack gap="md">
      <Group justify="space-between">
        <Title order={3}>Experiments</Title>
        <Button onClick={() => setShowCreate(true)}>New Experiment</Button>
      </Group>
      {captureMessage && (
        <Text size="sm" c={captureError ? 'red' : 'green'} role="status">
          {captureMessage}
        </Text>
      )}

      <Modal opened={showCreate} onClose={() => setShowCreate(false)} title="Create Experiment">
        <Stack gap="sm">
          <TextInput label="Name" required value={name} onChange={(e) => setName(e.target.value)} />
          <TextInput label="Operator" value={operator} onChange={(e) => setOperator(e.target.value)} />
          <Textarea label="Notes" value={notes} onChange={(e) => setNotes(e.target.value)} />
          <Button onClick={create} loading={creating} disabled={!name}>Create</Button>
        </Stack>
      </Modal>

      <Card withBorder p={0}>
        <Table striped highlightOnHover>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Name</Table.Th>
              <Table.Th>Status</Table.Th>
              <Table.Th>Operator</Table.Th>
              <Table.Th>Created</Table.Th>
              <Table.Th>Actions</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {experiments.map((exp) => (
              <Table.Tr key={exp.id} data-testid={`experiment-row-${exp.id}`} aria-current={highlight === exp.id ? 'true' : undefined}
                style={highlight === exp.id ? { background: 'var(--mantine-color-blue-0)', outline: '2px solid var(--mantine-color-blue-5)' } : undefined}>
                <Table.Td>
                  <Text size="sm" fw={500}>{exp.title}</Text>
                  {typeof exp.conditions?.run_id === 'string' && (
                    <Badge size="xs" variant="outline" data-testid="linked-run-id">Run {String(exp.conditions.run_id)}</Badge>
                  )}
                </Table.Td>
                <Table.Td>
                  <Badge
                    color={exp.status === 'recording' || exp.status === 'running' ? 'green' : exp.status === 'stopped' ? 'gray' : 'blue'}
                    size="sm"
                  >
                    {exp.status}
                  </Badge>
                </Table.Td>
                <Table.Td>
                  <Text size="sm">{exp.operator ?? '—'}</Text>
                </Table.Td>
                <Table.Td>
                  <Text size="xs" c="dimmed">{exp.created_utc}</Text>
                </Table.Td>
                <Table.Td>
                  <Group gap={4}>
                    {exp.status === 'created' && (
                      <ActionIcon color="green" variant="light" onClick={() => start(exp.id)} title="Start recording">
                        <IconPlayerPlay size={16} />
                      </ActionIcon>
                    )}
                    {(exp.status === 'recording' || exp.status === 'running') && (
                      <>
                        <ActionIcon color="blue" variant="light" onClick={() => capture(exp.id, 'image')} title="Save microscope snapshot">
                          <IconCamera size={16} />
                        </ActionIcon>
                        <ActionIcon color="grape" variant="light" onClick={() => capture(exp.id, 'raman')} title="Save Raman snapshot">
                          <IconWaveSine size={16} />
                        </ActionIcon>
                      </>
                    )}
                    {(exp.status === 'recording' || exp.status === 'running') && (
                      <ActionIcon color="orange" variant="light" onClick={() => stop(exp.id)} title="Stop recording">
                        <IconPlayerStop size={16} />
                      </ActionIcon>
                    )}
                    {exp.status !== 'running' && exp.status !== 'recording' && (
                      <ActionIcon
                        component="a"
                        href={`/api/experiments/${exp.id}/export/archive`}
                        variant="light"
                        color="indigo"
                        title="Download complete evidence ZIP"
                      >
                        <IconDownload size={16} />
                      </ActionIcon>
                    )}
                    <ActionIcon
                      component="a"
                      href={`/api/experiments/${exp.id}/export/json`}
                      variant="light"
                      title="Export JSON"
                    >
                      <IconDownload size={16} />
                    </ActionIcon>
                    <ActionIcon color="red" variant="light" onClick={() => remove(exp.id)} title="Delete">
                      <IconTrash size={16} />
                    </ActionIcon>
                  </Group>
                </Table.Td>
              </Table.Tr>
            ))}
            {experiments.length === 0 && (
              <Table.Tr>
                <Table.Td colSpan={5}>
                  <Text ta="center" c="dimmed" py="md">No experiments yet</Text>
                </Table.Td>
              </Table.Tr>
            )}
          </Table.Tbody>
        </Table>
      </Card>
    </Stack>
  );
}
