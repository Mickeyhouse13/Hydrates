/** The run an import will be saved to, shown in the import dialog before anything is saved, so a file is never
 *  filed under the wrong run by mistake. */
import { Alert, Badge, Group, Text } from '@mantine/core';
import type { PortalRow } from '../../types/portal';
import { fmtTs } from '../portal/format';

export function ImportTarget({ runKey, run, what }: { runKey: string; run: PortalRow | null; what: string }) {
  return (
    <Alert color="blue" variant="light" title={`This ${what} will be saved to:`} data-testid="import-target" data-run={runKey}>
      <Group gap="xs" wrap="wrap">
        <Text size="sm" fw={600} data-testid="import-target-title">{run?.title || '(untitled run)'}</Text>
        <Badge variant="outline" size="sm" data-testid="import-target-id">{run?.run_id ?? runKey}</Badge>
        {run?.status && <Badge variant="light" color="gray" size="sm">{run.status}</Badge>}
        {run?.date_utc && <Text size="xs" c="dimmed">{fmtTs(run.date_utc)}</Text>}
      </Group>
      <Text size="xs" c="dimmed" mt={4}>Wrong run? Close this dialog and choose another run first.</Text>
    </Alert>
  );
}
