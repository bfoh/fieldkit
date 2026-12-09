/**
 * FieldKit's API calls (/api/fieldkit/…), apart from UNDM's services/api.ts so UNDM updates
 * merge cleanly. Same rules: the actor header, errors as ApiError with the backend's words.
 */
import { ApiError, getActor } from '../services/api';

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const form = body instanceof FormData;
  const res = await fetch(`/api/fieldkit${path}`, {
    method,
    headers: form ? { 'X-UNDM-Actor': getActor() } : { 'Content-Type': 'application/json', 'X-UNDM-Actor': getActor() },
    body: body === undefined ? undefined : form ? body : JSON.stringify(body),
  });
  const data: unknown = await res.json().catch(() => null);
  if (!res.ok) {
    const b = (data ?? {}) as { error?: string; detail?: unknown };
    const message = b.error ?? (typeof b.detail === 'string' ? b.detail : `Request failed (${res.status})`);
    throw new ApiError(res.status, message);
  }
  return data as T;
}

export type SweepResult = 'match' | 'different' | 'not_listed' | 'read' | 'unreadable' | 'by_hand';

export interface ExpectedEntry { system: string; device: string; serial: string; model: string }

export interface SweepRow {
  key: string; device_id: string | null; system: string; device: string; role: string; model: string;
  version: string; serial: string; how: '' | 'read' | 'typed'; via: string; address: string; read_at: string;
  expected_serial: string; expected_model: string; result: SweepResult; note: string; message: string;
}

export type SweepSummary = Record<SweepResult, number> & { total: number };

export interface SweepSystem { id: string; name: string }

export interface Sweep {
  id: string; created_at: string; created_by: string; systems: SweepSystem[]; expected_name: string;
  expected_rows: number; rows: SweepRow[]; summary: SweepSummary;
}

export interface SweepListItem {
  id: string; created_at: string; created_by: string; systems: SweepSystem[]; expected_name: string; summary: SweepSummary;
}

export const fkApi = {
  readExpected: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return call<{ name: string; rows: ExpectedEntry[] }>('POST', '/sweeps/expected', form);
  },
  startSweep: (body: { project_ids: string[]; expected: ExpectedEntry[]; expected_name: string }) =>
    call<Sweep>('POST', '/sweeps', body),
  sweeps: () => call<SweepListItem[]>('GET', '/sweeps'),
  sweep: (id: string) => call<Sweep>('GET', `/sweeps/${id}`),
  typeSerial: (id: string, key: string, serial: string) =>
    call<Sweep>('PUT', `/sweeps/${id}/rows/${encodeURIComponent(key)}/serial`, { serial }),
  /** Downloads the sweep as a workbook under the name the backend gives. */
  exportSweep: async (id: string): Promise<string> => {
    const res = await fetch(`/api/fieldkit/sweeps/${id}/export.xlsx`, { headers: { 'X-UNDM-Actor': getActor() } });
    if (!res.ok) {
      const data = (await res.json().catch(() => null)) as { error?: string } | null;
      throw new ApiError(res.status, data?.error ?? `Request failed (${res.status})`);
    }
    const name = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '')?.[1] ?? 'fieldkit-serials.xlsx';
    const url = URL.createObjectURL(await res.blob());
    const a = Object.assign(document.createElement('a'), { href: url, download: name });
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
    return name;
  },
};
