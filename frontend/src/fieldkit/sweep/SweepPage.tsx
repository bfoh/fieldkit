import { Anchor, Button, Card, FileInput, Group, Modal, MultiSelect, Stack, Table, Text, TextInput, Title } from '@mantine/core';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { IconFileSpreadsheet } from '@tabler/icons-react';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';

import { Tag, type Tone } from '../../components/Badges';
import { DataTable } from '../../components/DataTable';
import { Notice } from '../../components/Notice';
import { PageHeader } from '../../components/Page';
import { ReasonButton } from '../../components/ReasonButton';
import { useProjects } from '../../hooks/queries';
import { paths } from '../../paths';
import { fmtDate } from '../../services/format';
import { showError, showSuccess } from '../../services/notify';
import { type ExpectedEntry, fkApi, type Sweep, type SweepResult, type SweepRow } from '../api';
import { fkPaths } from '../paths';

/** Each result in words, with a tone that does not depend on seeing colours (D-119). */
const RESULT: Record<SweepResult, { label: string; tone: Tone }> = {
  different: { label: 'Different', tone: 'danger' },
  unreadable: { label: 'Not read', tone: 'warning' },
  by_hand: { label: 'Check by hand', tone: 'info' },
  not_listed: { label: 'Not in the list', tone: 'warning' },
  match: { label: 'Matches', tone: 'success' },
  read: { label: 'Read', tone: 'neutral' },
};
const ORDER = Object.keys(RESULT) as SweepResult[];

const keys = { sweeps: ['fieldkit', 'sweeps'] as const, sweep: (id: string) => ['fieldkit', 'sweep', id] as const };

/** The counts of a sweep, in the order a person should look at them. */
function Counts({ summary }: { summary: Sweep['summary'] }) {
  return (
    <Group gap={6} wrap="wrap">
      {ORDER.filter((r) => summary[r] > 0).map((r) => (
        <Tag key={r} tone={RESULT[r].tone}>{RESULT[r].label}: {summary[r]}</Tag>
      ))}
    </Group>
  );
}

/** A serial read off a label, a portal or a console, typed by a person; empty takes it back. */
function TypeSerial({ sweep, row, onClose }: { sweep: Sweep; row: SweepRow; onClose: () => void }) {
  const qc = useQueryClient();
  const [value, setValue] = useState(row.how === 'typed' ? row.serial : '');
  const save = useMutation({
    mutationFn: (serial: string) => fkApi.typeSerial(sweep.id, row.key, serial),
    onSuccess: (s) => { qc.setQueryData(keys.sweep(s.id), s); void qc.invalidateQueries({ queryKey: keys.sweeps }); onClose(); },
    onError: (e: Error) => showError(e.message),
  });
  return (
    <Modal opened onClose={onClose} title={`Serial number of ${row.device}`}>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(value); }}>
        <Stack>
          <Text size="sm">
            Type it as it is written on its label, in its portal or on its console. It is marked as typed by hand
            {row.expected_serial ? `; the list expects ${row.expected_serial}` : ''}.
          </Text>
          <TextInput label="Serial number" value={value} onChange={(e) => setValue(e.currentTarget.value)} maxLength={120} data-autofocus />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>Cancel</Button>
            {row.how === 'typed' && <Button variant="default" onClick={() => save.mutate('')} loading={save.isPending}>Remove typed serial</Button>}
            <Button type="submit" loading={save.isPending}>Save</Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

function Result({ sweep }: { sweep: Sweep }) {
  const [typing, setTyping] = useState<SweepRow | null>(null);
  const when = fmtDate(sweep.created_at);
  return (
    <Card mb="md">
      <Stack gap="sm">
        <Title order={2}>Sweep of {when}</Title>
        <Text size="sm" c="dimmed">
          {sweep.systems.map((s) => s.name).join(', ')} · by {sweep.created_by} ·{' '}
          {sweep.expected_name ? `compared with ${sweep.expected_name} (${sweep.expected_rows} entries)` : 'no expected list'}
        </Text>
        <Counts summary={sweep.summary} />
        <DataTable label={`Serial numbers of the sweep of ${when}`} rowCount={sweep.rows.length} minWidth={1000}
          empty="The chosen systems have no devices.">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>System</Table.Th><Table.Th>Device</Table.Th><Table.Th>Model</Table.Th>
              <Table.Th>Serial number</Table.Th><Table.Th>Expected</Table.Th><Table.Th>Result</Table.Th>
              <Table.Th>Note</Table.Th><Table.Th><span className="undm-visually-hidden">Type</span></Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {sweep.rows.map((r) => (
              <Table.Tr key={r.key}>
                <Table.Td>{r.system || '—'}</Table.Td>
                <Table.Td>
                  {r.device_id ? <Anchor component={Link} to={paths.device(r.device_id)} size="sm">{r.device}</Anchor> : r.device}
                </Table.Td>
                <Table.Td>{r.model || '—'}</Table.Td>
                <Table.Td>
                  <Text size="sm" ff="monospace">{r.serial || '—'}</Text>
                  {r.how === 'typed' && <Text size="xs" c="dimmed">typed by hand</Text>}
                </Table.Td>
                <Table.Td><Text size="sm" ff="monospace">{r.expected_serial || '—'}</Text></Table.Td>
                <Table.Td><Tag tone={RESULT[r.result].tone}>{RESULT[r.result].label}</Tag></Table.Td>
                <Table.Td><Text size="sm">{r.note || r.message || ''}</Text></Table.Td>
                <Table.Td>
                  {(r.how !== 'read') && (
                    <Button size="xs" variant="default" onClick={() => setTyping(r)}
                      aria-label={`Type the serial number of ${r.device}`}>
                      {r.how === 'typed' ? 'Change' : 'Type serial'}
                    </Button>
                  )}
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </DataTable>
      </Stack>
      {typing && <TypeSerial sweep={sweep} row={typing} onClose={() => setTyping(null)} />}
    </Card>
  );
}

function NewSweep() {
  const projects = useProjects();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [chosen, setChosen] = useState<string[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [list, setList] = useState<{ name: string; rows: ExpectedEntry[] } | null>(null);
  const read = useMutation({
    mutationFn: fkApi.readExpected,
    onSuccess: setList,
    onError: (e: Error) => { setList(null); showError(e.message, 'The list could not be read'); },
  });
  const start = useMutation({
    mutationFn: () => fkApi.startSweep({ project_ids: chosen, expected: list?.rows ?? [], expected_name: list?.name ?? '' }),
    onSuccess: (s) => {
      qc.setQueryData(keys.sweep(s.id), s);
      void qc.invalidateQueries({ queryKey: keys.sweeps });
      void qc.invalidateQueries({ queryKey: ['devices'] });
      showSuccess(`${s.summary.total} rows: ${s.summary.match} match, ${s.summary.different} different.`);
      void navigate(fkPaths.sweepRun(s.id));
    },
    onError: (e: Error) => showError(e.message, 'The sweep did not run'),
  });
  const choose = (f: File | null) => {
    setFile(f);
    setList(null);
    if (f) read.mutate(f);
  };
  const reason = !chosen.length ? 'Choose at least one system.' : read.isPending ? 'The list is still being read.' : null;
  return (
    <Card mb="md">
      <Stack gap="sm">
        <Title order={2}>New sweep</Title>
        <MultiSelect label="Systems" placeholder={chosen.length ? '' : 'One system or a whole batch'} searchable clearable
          data={(projects.data ?? []).map((p) => ({ value: p.id, label: p.name }))} value={chosen} onChange={setChosen}
          maw={640} />
        <FileInput label="Expected list (optional)" placeholder="A CSV or Excel file" accept=".csv,.txt,.xlsx,.xlsm"
          clearable value={file} onChange={choose} maw={640} leftSection={<IconFileSpreadsheet size={16} />}
          description="Columns named Device and Serial, optionally System and Model (German names work too)." />
        {list && (
          <Notice kind="settled" compact title={`${list.rows.length} entries read from ${list.name}`}>
            {list.rows.slice(0, 3).map((r) => `${r.system ? `${r.system} / ` : ''}${r.device}: ${r.serial || '—'}`).join(' · ')}
            {list.rows.length > 3 ? ' · …' : ''}
          </Notice>
        )}
        <Text size="sm" c="dimmed">
          Each device is read as by Read information on its device page, up to 8 at a time: nothing on it is changed.
          Devices reached only over their console cable, staged by hand, or not in FieldKit (servers) are left for you to type.
        </Text>
        <div>
          <ReasonButton onClick={() => start.mutate()} loading={start.isPending} disabled={!!reason} reason={reason}>
            Start the sweep
          </ReasonButton>
        </div>
      </Stack>
    </Card>
  );
}

function Earlier({ current }: { current?: string }) {
  const sweeps = useQuery({ queryKey: keys.sweeps, queryFn: fkApi.sweeps });
  const rows = (sweeps.data ?? []).filter((s) => s.id !== current);
  return (
    <Card>
      <Title order={2} mb="sm">Earlier sweeps</Title>
      <DataTable label="Earlier sweeps" loading={sweeps.isLoading} error={sweeps.error} rowCount={rows.length} minWidth={700}
        empty="No earlier sweeps.">
        <Table.Thead>
          <Table.Tr><Table.Th>When</Table.Th><Table.Th>Systems</Table.Th><Table.Th>Expected list</Table.Th><Table.Th>Results</Table.Th></Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map((s) => (
            <Table.Tr key={s.id}>
              <Table.Td><Anchor component={Link} to={fkPaths.sweepRun(s.id)} size="sm">{fmtDate(s.created_at)}</Anchor></Table.Td>
              <Table.Td>{s.systems.map((x) => x.name).join(', ')}</Table.Td>
              <Table.Td>{s.expected_name || '—'}</Table.Td>
              <Table.Td><Counts summary={s.summary} /></Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </DataTable>
    </Card>
  );
}

/**
 * FieldKit → Serial-number sweep (F-002): the serial number, model and version of every device
 * of one system or a batch in one pass, against the expected list, with anything that cannot
 * be read left for a person to type, and the whole as an Excel file.
 */
export function SweepPage() {
  const { sweepId } = useParams();
  const sweep = useQuery({ queryKey: keys.sweep(sweepId ?? ''), queryFn: () => fkApi.sweep(sweepId ?? ''), enabled: !!sweepId });
  const download = useMutation({
    mutationFn: (id: string) => fkApi.exportSweep(id),
    onSuccess: (name) => showSuccess(`Saved as ${name} in your downloads.`),
    onError: (e: Error) => showError(e.message),
  });
  return (
    <>
      <PageHeader title="Serial-number sweep"
        description="Reads the serial number, model and version of every device of the systems you choose and compares them with the expected list. Nothing on the devices is changed."
        secondary={sweep.data && (
          <Button variant="default" leftSection={<IconFileSpreadsheet size={16} />} loading={download.isPending}
            onClick={() => download.mutate(sweep.data.id)}>Download as Excel</Button>
        )} />
      <NewSweep />
      {sweepId && sweep.error && <Notice kind="error" title="Could not load this sweep" mb="md">{sweep.error.message}</Notice>}
      {sweep.data && <Result sweep={sweep.data} />}
      <Earlier current={sweepId} />
    </>
  );
}
