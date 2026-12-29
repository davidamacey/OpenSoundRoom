import type { JobStatus } from './api/types';

export const STATUS: Record<JobStatus, { label: string; chip: string }> = {
  queued: { label: 'Waiting', chip: 'chip' },
  running: { label: 'Running', chip: 'chip chip-accent' },
  cancelling: { label: 'Cancelling', chip: 'chip chip-warn' },
  succeeded: { label: 'Done', chip: 'chip chip-success' },
  failed: { label: 'Failed', chip: 'chip chip-danger' },
  cancelled: { label: 'Cancelled', chip: 'chip chip-warn' }
};

export function isEnded(status: JobStatus): boolean {
  return status === 'succeeded' || status === 'failed' || status === 'cancelled';
}
