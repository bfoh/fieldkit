import { screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import type { Sweep, SweepRow } from '../src/fieldkit/api';
import { mockApi, renderAt } from './render';

const row = (over: Partial<SweepRow>): SweepRow => ({
  key: 'd:1', device_id: '1', system: 'Sys A', device: 'sw-1', role: '', model: '6300M', version: '10.1',
  serial: 'SIM-1', how: 'read', via: 'bench', address: '10.255.1.1', read_at: '', expected_serial: 'SIM-1',
  expected_model: '', result: 'match', note: '', message: '', ...over,
});

const sweep: Sweep = {
  id: 's1', created_at: '2026-12-09T14:00:00+00:00', created_by: 'tech', expected_name: 'batch.csv', expected_rows: 3,
  systems: [{ id: 'p1', name: 'Sys A' }],
  rows: [
    row({}),
    row({ key: 'd:2', device_id: '2', device: 'sw-2', serial: 'SIM-9', expected_serial: 'SIM-2', result: 'different',
      note: 'Swapped? the expected serial was found on Sys A / sw-3.' }),
    row({ key: 'e:2', device_id: null, device: 'server-1', serial: '', how: '', expected_serial: 'CZ1', result: 'by_hand',
      note: 'Not a device of the swept systems (a server?): check it by hand and type its serial.' }),
  ],
  summary: { match: 1, different: 1, by_hand: 1, not_listed: 0, read: 0, unreadable: 0, total: 3 },
};

describe('FieldKit serial-number sweep (F-002)', () => {
  it('is in the sidebar and shows a sweep: results in words, swaps named, a server to type', async () => {
    mockApi({ '/projects': [{ id: 'p1', name: 'Sys A' }], '/fieldkit/sweeps/s1': sweep, '/fieldkit/sweeps': [] });
    renderAt('/fieldkit/sweep/s1');
    expect(await screen.findByRole('link', { name: 'Serial-number sweep' })).toBeInTheDocument();
    const table = await screen.findByRole('table', { name: /Serial numbers of the sweep of/ });
    expect(within(table).getByText('Different')).toBeInTheDocument();
    expect(within(table).getByText(/expected serial was found on Sys A \/ sw-3/)).toBeInTheDocument();
    expect(within(table).getByRole('link', { name: 'sw-1' })).toBeInTheDocument();
    // Read rows cannot be overtyped; the server can be typed.
    expect(within(table).queryByRole('button', { name: 'Type the serial number of sw-1' })).toBeNull();
    expect(within(table).getByRole('button', { name: 'Type the serial number of server-1' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Download as Excel' })).toBeInTheDocument();
    expect(screen.getByText('Matches: 1')).toBeInTheDocument();
  });

  it('typing a serial sends it for that row', async () => {
    const { default: userEvent } = await import('@testing-library/user-event');
    const typed: Sweep = { ...sweep, rows: sweep.rows.map((r) => (r.key === 'e:2' ? { ...r, serial: 'CZ1', how: 'typed', result: 'match', note: '' } : r)) };
    const calls = mockApi({ '/projects': [], '/fieldkit/sweeps/s1': sweep, '/fieldkit/sweeps': [],
      '/fieldkit/sweeps/s1/rows/e%3A2/serial': typed });
    renderAt('/fieldkit/sweep/s1');
    await userEvent.click(await screen.findByRole('button', { name: 'Type the serial number of server-1' }));
    await userEvent.type(screen.getByLabelText('Serial number'), 'CZ1');
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    const sent = calls.find((c) => c.url.includes('/rows/'));
    expect(sent?.init?.method).toBe('PUT');
    expect(JSON.parse(String(sent?.init?.body))).toEqual({ serial: 'CZ1' });
    expect(await screen.findByText('typed by hand')).toBeInTheDocument();
  });

  it('a new sweep needs a system first and says so', async () => {
    mockApi({ '/projects': [{ id: 'p1', name: 'Sys A' }], '/fieldkit/sweeps': [] });
    renderAt('/fieldkit/sweep');
    const start = await screen.findByRole('button', { name: 'Start the sweep' });
    expect(start).toBeDisabled();
    expect(screen.getByText('Choose at least one system.')).toBeInTheDocument();
  });
});
